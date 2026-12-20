import { reactive } from 'vue'
import { EsafeClient, toBase64, fromBase64, encodeCashDrawerPulse } from '@esafe/printer-manager'
import { printJournal, workstationId } from './journal.js'
import { validateReceiptLayout } from '../receiptLayout.js'
import { beginOperation, withOperation } from '../processing.js'

const DISCOVERY = { action: 'printers.list', resources: ['printers'] }
const TERMINAL = new Set(['completed', 'failed', 'cancelled'])
const REFRESH_ERRORS = new Set(['PERMISSION_DENIED', 'UNAUTHORIZED', 'AUTH_REQUIRED', 'PAIRING_DENIED'])
const MAX_PAYLOAD = 10 * 1024 * 1024
const PRINTER_CACHE_MS = 30000
const PROGRESS = ['prepared', 'queued', 'preparing', 'submitting', 'submitted', 'completed']
export function recoveryMessage(error) {
  const code = error?.code || ''
  if (REFRESH_ERRORS.has(code)) return 'Approval is missing or was revoked. Connect and approve this website again in Esafe Printer Manager.'
  if (code === 'PROTOCOL_MISMATCH' || /PROTOCOL_MISMATCH|compatible protocol/i.test(error?.message || '')) return 'The manager and SDK protocols differ. Install a compatible Esafe Printer Manager release.'
  return error?.message || 'Could not connect. Start Esafe Printer Manager, install its certificate in native Settings, allow browser local-network access, and approve this website.'
}

export function createEsafeService({ client = new EsafeClient(), journal = printJournal, device = workstationId,
  onBindingSaved = async () => {}, lock = (key, action) => {
    if (!navigator.locks) throw new Error('Silent printing requires Web Locks. Use current Chrome or Edge.')
    return navigator.locks.request(key, action)
  }, authorize = async () => {}, report = async () => {}, canReport = () => true, reportIntervalMs = 1000,
  now = () => Date.now(), wait = (ms) => new Promise((r) => setTimeout(r, ms)) } = {}) {
  const state = reactive({ connection: 'disconnected', error: '', printers: [], printGrants: [], bindingRevision: 0, defaultPrinter: null, capabilities: {}, jobs: [], documents: [], port: null, busy: false })
  let connecting, reconnecting = false, stopped = false, pairing = false, initialized = false
  const off = []
  const busyKeys = new Map()
  const reports = new Map(), reported = new Map(), capabilityTimes = new Map()
  let printerScanAt = null, scanning
  let maintenance
  const pendingReports = new Map()
  const reportSignatures = new Map()
  let lastReportAt = -Infinity, reportBackoffUntil = 0
  const reportSignature = record => JSON.stringify([record.state, record.agentJobId, record.certainty, record.error])
  function invalidatePrinters() { printerScanAt = null; capabilityTimes.clear() }
  const bindingKey = (profile) => `binding:${profile}`
  async function binding(profile) {
    const value = await journal.setting(bindingKey(profile))
    if (value?.workstation && value.workstation !== await device()) throw new Error('These printer assignments belong to another device. Approve printers for this device in Printing.')
    return value || { profile, receipt: '', labels: '', document: '', report: '' }
  }
  async function rememberDocument(value) {
    await lock('esafepos-print-documents', async () => {
      const rows = await journal.setting('document-fallbacks') || []
      state.documents = [value, ...rows.filter((r) => r.key !== value.key)].slice(0, 30)
      await journal.saveSetting('document-fallbacks', JSON.parse(JSON.stringify(state.documents)))
    })
  }
  async function scopes(extra) {
    const current = await device()
    const bindings = (await journal.settings()).filter((v) => v?.profile && (!v.workstation || v.workstation === current))
    if (extra) bindings.push(extra)
    const ids = [...new Set(bindings.flatMap((b) => ['receipt', 'labels', 'document', 'report'].map((role) => b[role]).filter(Boolean)))].sort()
    return [DISCOVERY, ...(ids.length ? [{ action: 'print', resources: ids }] : [])]
  }
  async function connect({ explicit = false } = {}) {
    if (connecting) return connecting
    const repair = explicit && state.connection === 'approval-required'
    if (client.isConnected && client.isPaired && !repair) {
      if (!explicit && printerScanAt !== null && now() - printerScanAt < PRINTER_CACHE_MS) return state.printers
      try { return await refreshPrinters() }
      catch (error) { if (!explicit || !REFRESH_ERRORS.has(error.code)) throw error }
    }
    if (!explicit && !await journal.setting('approved')) { state.connection = 'approval-required'; return }
    stopped = false
    connecting = (async () => {
      state.connection = 'connecting'; state.error = ''
      try {
        invalidatePrinters()
        if (client.isConnected) client.disconnect()
        const result = await client.connect({ timeoutMs: 1800 })
        state.port = result.port
        if (!result.paired || repair) {
          await journal.saveSetting('approved', false)
          state.connection = 'approval-required'
          if (!explicit) return
          pairing = true; state.connection = 'approving'
          await client.pair(await scopes(), { timeoutMs: 120000 })
        }
        await journal.saveSetting('approved', true)
        state.connection = 'connected'
        try { await refreshPrinters() }
        catch (error) {
          if (!explicit || !REFRESH_ERRORS.has(error.code)) throw error
          pairing = true; state.connection = 'approving'
          await client.pair(await scopes(), { timeoutMs: 120000 })
          state.connection = 'connected'; await refreshPrinters()
        }
        refreshJobs().catch((error) => { state.error = recoveryMessage(error) })
      } catch (error) {
        state.error = recoveryMessage(error); state.connection = REFRESH_ERRORS.has(error.code) ? 'approval-required' : 'disconnected'
        if (REFRESH_ERRORS.has(error.code)) await journal.saveSetting('approved', false)
        throw error
      } finally { pairing = false; connecting = null }
    })()
    return connecting
  }
  async function refreshPrinters() {
    if (scanning) return scanning
    if (!client.isConnected || !client.isPaired) throw new Error('Connect and approve this website before choosing printers.')
    scanning = scanPrinters().finally(() => { scanning = null })
    return scanning
  }
  async function scanPrinters() {
    try {
      const [printers, defaultPrinter] = await Promise.all([client.printers.list(), client.printers.getDefault()])
      state.printers = printers; state.defaultPrinter = defaultPrinter; state.error = ''
      printerScanAt = now(); capabilityTimes.clear()
      if (state.connection !== 'approval-required') state.connection = 'connected'
      return printers
    } catch (error) {
      invalidatePrinters()
      state.error = recoveryMessage(error)
      if (REFRESH_ERRORS.has(error.code)) { state.connection = 'approval-required'; await journal.saveSetting('approved', false) }
      throw error
    }
  }
  async function capabilities(id, { cached = false } = {}) {
    if (!id) return null
    if (cached && capabilityTimes.has(id) && now() - capabilityTimes.get(id) < PRINTER_CACHE_MS) return state.capabilities[id]
    const info = await client.printers.capabilities(id)
    state.capabilities[id] = info
    capabilityTimes.set(id, now())
    return info
  }
  async function saveBinding(profile, selected, guard) {
    await guard() // Settings/POS Profile write checked by the server, before pairing.
    const value = { profile, workstation: await device(), ...Object.fromEntries(['receipt', 'labels', 'document', 'report'].map((role) => [role, String(selected[role] || '')])), options: {} }
    if (selected.receiptLayout) value.receiptLayout = Object.fromEntries([58,80].filter((roll) => selected.receiptLayout[roll]).map((roll) => [roll, validateReceiptLayout(selected.receiptLayout[roll], roll)]))
    for (const role of ['receipt', 'document', 'report']) {
      const chosen = selected.options?.[role] || {}, validated = {}
      if (chosen.orientation && !['portrait', 'landscape'].includes(chosen.orientation)) throw new Error('Choose portrait or landscape orientation.')
      if (chosen.duplex && !['none', 'long-edge', 'short-edge'].includes(chosen.duplex)) throw new Error('Choose a supported duplex setting.')
      if (chosen.color !== undefined && typeof chosen.color !== 'boolean') throw new Error('Choose color or monochrome output.')
      for (const key of ['orientation', 'duplex', 'color']) if (chosen[key] !== undefined) validated[key] = chosen[key]
      value.options[role] = validated
    }
    await refreshPrinters()
    const ids = ['receipt', 'labels', 'document', 'report'].map((role) => value[role]).filter(Boolean)
    if (ids.some((id) => !state.printers.some((p) => p.id === id))) throw new Error('A selected printer is missing. Refresh and choose it again.')
    pairing = true; state.busy = true; state.connection = 'approving'
    try {
      // pair() REPLACES scopes. Include every assignment in every outlet.
      const existing = (await journal.settings()).filter((b) => b?.profile && b.profile !== profile && (!b.workstation || b.workstation === value.workstation))
      const all = [...existing, value]
      const selectedIds = [...new Set(all.flatMap((b) => ['receipt', 'labels', 'document', 'report'].map((r) => b[r]).filter(Boolean)))].sort()
      await client.pair([DISCOVERY, ...(selectedIds.length ? [{ action: 'print', resources: selectedIds }] : [])], { timeoutMs: 120000 })
      const stored = await journal.setting(bindingKey(profile))
      const previous = stored && (!stored.workstation || stored.workstation === value.workstation) ? stored : {}
      value.drawer = previous.drawer
      if (!value.receiptLayout && previous.receipt === value.receipt) value.receiptLayout = previous.receiptLayout
      await journal.saveSetting(bindingKey(profile), value)
      await journal.saveSetting('print-grants', selectedIds)
      state.printGrants = selectedIds; state.bindingRevision++
      await journal.saveSetting('approved', true)
      state.connection = 'connected'; state.error = ''
      await onBindingSaved(profile, value)
      return value
    } catch (error) {
      state.error = recoveryMessage(error); state.connection = REFRESH_ERRORS.has(error.code) ? 'approval-required' : 'disconnected'
      if (REFRESH_ERRORS.has(error.code)) await journal.saveSetting('approved', false)
      throw error
    }
    finally { pairing = false; state.busy = false }
  }
  async function applyRemoteBinding(profile, selected, guard = () => {}) {
    // Remote administration changes assignments, never native approval scopes.
    await connect()
    await refreshPrinters()
    const value = { ...await binding(profile) }, roles = ['receipt', 'labels', 'document', 'report']
    for (const role of roles) {
      if (selected[role] === undefined) continue
      const id = selected[role]
      if (typeof id !== 'string' || (id && (!state.printers.some(p => p.id === id) || !state.printGrants.includes(id)))) throw new Error('Approve the selected printer on this terminal first.')
      value[role] = id
    }
    for (const id of [...new Set(roles.map(role => value[role]).filter(Boolean))]) {
      // A preview checks current native print permission without paper or pulses.
      await client.preview({ printerId: id, format: 'html', data: '<!doctype html><p>Printer assignment permission check</p>' })
    }
    if (selected.options) {
      value.options = { ...value.options }
      for (const [role, options] of Object.entries(selected.options)) {
        if (!['receipt', 'document', 'report'].includes(role) || !options || typeof options !== 'object' || Array.isArray(options)) throw new Error('Invalid remote printer options.')
        for (const [key, option] of Object.entries(options)) {
          if (key === 'orientation' ? !['portrait', 'landscape'].includes(option) : key === 'duplex' ? !['none', 'long-edge', 'short-edge'].includes(option) : key === 'color' ? typeof option !== 'boolean' : true) throw new Error('Invalid remote printer option.')
        }
        value.options[role] = { ...value.options[role], ...options }
      }
    }
    const previous = await binding(profile)
    if (previous.receipt !== value.receipt) {
      delete value.receiptLayout
      if (value.drawer) value.drawer = { ...value.drawer, enabled: false, automatic: false }
    }
    await guard()
    await journal.saveSetting(bindingKey(profile), value)
    state.bindingRevision++
    return value
  }
  function queueReport(record, { force = false } = {}) {
    const signature = reportSignature(record)
    if (reports.has(record.intentId) && reportSignatures.get(record.intentId) === signature) return reports.get(record.intentId)
    pendingReports.set(record.intentId, record)
    const task = (reports.get(record.intentId) || Promise.resolve()).catch(() => {}).then(() => lock('esafepos-print-report', async () => {
      const live = await journal.get(record.key) || record
      // Coalesce status bursts to the latest durable state. Acknowledgements
      // survive reloads and are shared by tabs through the browser journal.
      if (reportSignature(live) !== signature) return
      if (live.reportedSignature !== signature && reported.get(record.intentId) !== signature) {
        if (!canReport(live) || (!force && now() < Math.max(live.reportRetryAt || 0, reportBackoffUntil))) {
          throw new Error('Print status upload is deferred; the local job is retained.')
        }
        // One writer across this origin's tabs; pace backlog uploads without
        // holding any print/pulse state lock while the server responds.
        const previous = await journal.setting('last-report-at')
        const delay = Math.min(reportIntervalMs, Math.max(0, reportIntervalMs - (now() - Math.max(Number(previous) || 0, lastReportAt))))
        if (delay) await wait(delay)
        lastReportAt = now()
        await journal.saveSetting('last-report-at', lastReportAt)
        try { await report(live); reportBackoffUntil = 0 }
        catch (error) {
          reportBackoffUntil = now() + 30000
          await lock(`esafepos-print-state:${record.key}`, async () => {
            const current = await journal.get(record.key)
            if (current) await journal.put({ ...current, reportPending: true, reportRetryAt: reportBackoffUntil })
          })
          throw error
        }
      }
      await lock(`esafepos-print-state:${record.key}`, async () => {
        const current = await journal.get(record.key)
        if (current && reportSignature(current) === signature) {
          await journal.put({ ...current, reportPending: false, reportedSignature: signature, reportRetryAt: 0 })
        }
      })
      reported.delete(record.intentId); reported.set(record.intentId, signature)
      if (reported.size > 1000) reported.delete(reported.keys().next().value)
    }))
    reports.set(record.intentId, task)
    reportSignatures.set(record.intentId, signature)
    const clear = () => {
      if (reports.get(record.intentId) === task) { reports.delete(record.intentId); reportSignatures.delete(record.intentId) }
    }
    task.then(() => {
      if (pendingReports.get(record.intentId) === record) pendingReports.delete(record.intentId)
      clear()
    }, clear)
    return task
  }
  async function observe(record, job) {
    return lock(`esafepos-print-state:${record.key}`, async () => {
      const current = await journal.get(record.key) || record
      // Late queued responses/events must not erase a confirmed submission.
      const stale = current.agentJobId && (TERMINAL.has(current.state) || (PROGRESS.indexOf(current.state) >= 0 && PROGRESS.indexOf(job.state) >= 0 && PROGRESS.indexOf(current.state) > PROGRESS.indexOf(job.state)))
      const updated = stale ? current : { ...current, state: job.state, agentJobId: job.id, certainty: job.certainty, error: job.error || '', reportPending: true, updatedAt: now() }
      // A known native job is recovered/reprinted by ID. Retain bytes only until acceptance
      // is resolved; keep the metadata tombstone to prevent another original dispatch.
      if (job.id || TERMINAL.has(job.state)) delete updated.request
      await journal.put(updated)
      state.jobs = [updated, ...state.jobs.filter((row) => row.key !== updated.key)].sort((a, b) => b.createdAt - a.createdAt).slice(0, 100)
      queueReport(updated)
      return updated
    })
  }
  async function refreshJobs() {
    const local = await journal.list()
    for (const record of local.filter(row => row.reportPending && canReport(row)).sort((a, b) => b.updatedAt - a.updatedAt).slice(0, 10)) queueReport(record)
    state.jobs = local.sort((a, b) => b.createdAt - a.createdAt).slice(0, 100)
    if (!client.isConnected || !client.isPaired) return state.jobs
    const jobs = await client.jobs.list()
    for (const record of local) {
      if (record.state === 'prepared' || TERMINAL.has(record.state)) continue
      const matches = jobs.filter((j) => record.agentJobId ? j.id === record.agentJobId : !record.nativeReprint && j.title === record.title && j.printerId === record.printerId && j.format === record.format)
      if (record.agentJobId || matches.length === 1) {
        try {
          const job = await client.jobs.get(record.agentJobId || matches[0].id)
          if (!job?.id) throw new Error('The native manager no longer returned this job.')
          await observe(record, job)
        } catch (error) {
          await journal.put({ ...record, state: 'unknown', error: `Could not refresh the native job. Check the manager before another copy. ${recoveryMessage(error)}` })
        }
      }
      else if (record.state === 'submitting') await journal.put({ ...record, state: 'unknown', error: 'Acceptance was not confirmed. Refresh status or explicitly retry the identical intent.' })
    }
    state.jobs = (await journal.list()).sort((a, b) => b.createdAt - a.createdAt).slice(0, 100)
    return state.jobs
  }
  async function dispatch({ key, profile, role, format, data, options = {}, title, reference, user, reprintOf = '', automatic = false, drawer, beforeAuthorize, localAuthorization = false, localKey = '', saleKey = '' }) {
    if (busyKeys.has(key)) return busyKeys.get(key)
    const finishProgress = beginOperation(role === 'drawer' ? 'Opening cash drawer…' : 'Sending print job…')
    const pending = Promise.resolve().then(() => lock(`esafepos-print:${key}`, async () => {
      const existing = await journal.get(key)
      if (existing) {
        if (existing.workstation !== await device()) throw new Error('This print intent belongs to another device. Reprint the document from History on this device.')
        return existing
      }
      if (!client.isConnected || !client.isPaired) await connect()
      if (!client.isConnected || !client.isPaired) throw new Error('Approve this website in Esafe Printer Manager first.')
      const selected = await binding(profile), printerId = selected[role === 'drawer' ? 'receipt' : role]
      if (role === 'drawer' && (format !== 'raw' || options.copies !== 1 || !state.printGrants.includes(printerId))) throw new Error('Drawer pulses require one raw copy and the saved printer grant.')
      if (!printerId) throw new Error(`Choose a ${role} printer in Printing → Printers.`)
      if (printerScanAt === null || now() - printerScanAt >= PRINTER_CACHE_MS) await refreshPrinters()
      if (!state.printers.some((p) => p.id === printerId)) throw new Error('The assigned printer is missing or renamed. Choose a printer again; no other queue was selected.')
      if (!state.printGrants.includes(printerId)) throw new Error('Approve the saved printer assignments on this device in Printing → Printers.')
      const limits = await capabilities(printerId, { cached: true })
      options = { ...(format === 'raw' ? {} : selected.options?.[role] || {}), ...options }
      if (format !== 'raw' && (options.color === true && !limits?.color || options.duplex && options.duplex !== 'none' && !limits?.duplex)) throw new Error('The selected printer does not support these color/duplex options.')
      const copies = options.copies ?? 1
      if (!Number.isInteger(copies) || copies < 1 || copies > Math.min(limits?.maxCopies || 999, 999)) throw new Error('The requested copy count is not supported by this printer.')
      const bytes = typeof data === 'string' ? new TextEncoder().encode(data) : data instanceof Blob ? new Uint8Array(await data.arrayBuffer()) : new Uint8Array(data)
      if (role === 'drawer') {
        const pulse = encodeCashDrawerPulse(drawer)
        if (bytes.length !== pulse.length || bytes.some((byte, i) => byte !== pulse[i])) throw new Error('Drawer intents must contain only the validated five-byte pulse.')
      }
      if (bytes.length > MAX_PAYLOAD) throw new Error('Split the print job: this POS allows at most 10 MiB per intent.')
      const records = await journal.list()
      if (records.filter((r) => r.request).length >= 1000) throw new Error('Resolve outstanding print intents before adding more documents.')
      const resident = records.reduce((n, r) => n + (r.request?.dataBase64?.length || 0), 0)
      if (resident + bytes.length * 4 / 3 > 64 * 1024 * 1024) throw new Error('Resolve outstanding print jobs before adding more documents.')
      const intentId = crypto.randomUUID(), jobTitle = `${String(title || reference?.name || 'POS print').slice(0, 190)} [POS:${intentId}]`
      const request = { printerId, format, options: format === 'raw' ? { copies } : options, title: jobTitle, idempotencyKey: intentId, dataBase64: toBase64(bytes) }
      const digest = toBase64(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(request)))))
      const record = { key, intentId, title: jobTitle, profile, role, printerId, format, reference, user, reprintOf, automatic, drawer, localAuthorization, localKey, saleKey, workstation: await device(), payloadHash: digest, request, state: 'prepared', createdAt: now(), updatedAt: now() }
      await journal.put(record) // Durable request and key BEFORE calling the bridge.
      try { if (beforeAuthorize) await beforeAuthorize(); await authorize(record) }
      catch (error) { await journal.put({ ...record, state: 'failed', error: error.message }); await refreshJobs().catch(() => {}); throw error }
      return submit(record)
    })).finally(() => { busyKeys.delete(key); finishProgress() })
    busyKeys.set(key, pending)
    return pending
  }
  async function submit(record) {
    if (!record.request) throw new Error('The original payload is no longer retained. Create an authorized reprint.')
    const sending = { ...record, state: 'submitting', updatedAt: now() }
    await journal.put(sending)
    try {
      const { dataBase64, ...request } = record.request
      const job = await client.print({ ...request, data: fromBase64(dataBase64) })
      const updated = await observe(sending, job)
      return updated
    } catch (error) {
      // No alternate output, no implicit retry: the native queue may have accepted.
      const rejected = REFRESH_ERRORS.has(error.code) || ['PRINTER_NOT_FOUND', 'UNSUPPORTED_OPTION', 'PAYLOAD_LIMIT', 'IDEMPOTENCY_CONFLICT', 'INVALID_PARAMS'].includes(error.code)
      invalidatePrinters()
      const updated = { ...sending, state: rejected ? 'failed' : 'unknown', error: recoveryMessage(error), reportPending: true, updatedAt: now() }
      await journal.put(updated)
      if (REFRESH_ERRORS.has(error.code)) { state.connection = 'approval-required'; await journal.saveSetting('approved', false) }
      queueReport(updated)
      await refreshJobs().catch(() => {})
      return await journal.get(updated.key)
    }
  }
  async function retry(key) {
    return withOperation('Sending print job…', () => retryStored(key))
  }
  async function retryStored(key) {
    return lock(`esafepos-print:${key}`, async () => {
      await connect(); await refreshJobs()
      const record = await journal.get(key)
      if (!record || !['prepared', 'unknown', 'failed'].includes(record.state) || record.agentJobId) throw new Error('Inspect the existing job. Reprinting an accepted job needs a new authorized intent.')
      if (record.workstation !== await device()) throw new Error('This print intent belongs to another device. Reprint the document from History on this device.')
      await authorize(record)
      return submit(record) // Exactly the stored bytes, options and idempotency key.
    })
  }
  async function cancel(key) {
    const record = await journal.get(key)
    if (!record?.agentJobId) throw new Error('No accepted native job is known. Refresh its status first.')
    if (record.workstation !== await device()) throw new Error('This print job belongs to another device.')
    return observe(record, await client.jobs.cancel(record.agentJobId))
  }
  async function reprint(key) {
    const busyKey = `reprint:${key}`
    if (busyKeys.has(busyKey)) return busyKeys.get(busyKey)
    const pending = withOperation('Preparing another print copy…', () => createReprint(key)).finally(() => busyKeys.delete(busyKey))
    busyKeys.set(busyKey, pending)
    return pending
  }
  async function createReprint(key) {
    const original = await journal.get(key)
    if (original?.role === 'drawer') throw new Error('Drawer pulses cannot be reprinted. Use an explicit new opening.')
    if (!original?.agentJobId) throw new Error('Refresh the original job before requesting another copy.')
    if (original.workstation !== await device()) throw new Error('This print job belongs to another device. Reprint the document from History on this device.')
    await connect()
    const id = crypto.randomUUID()
    const record = { ...original, key: id, intentId: id, reference: { ...original.reference, reprint: 1 },
      reprintOf: original.intentId, nativeReprint: true, automatic: false, state: 'prepared', agentJobId: null, error: '', createdAt: now(), updatedAt: now() }
    delete record.request
    await journal.put(record)
    try { await authorize(record) }
    catch (error) { await journal.put({ ...record, state: 'failed', error: error.message }); await refreshJobs().catch(() => {}); throw error }
    await journal.put({ ...record, state: 'submitting' })
    try { return await observe(record, await client.jobs.reprint(original.agentJobId, id)) }
    catch (error) { const unknown = { ...record, state: 'unknown', error: recoveryMessage(error) }; await journal.put(unknown); throw error }
    finally { await refreshJobs().catch(() => {}) }
  }
  async function preview(profile, role, format, data, options = {}) {
    const selected = await binding(profile)
    if (!selected[role]) throw new Error('Select and approve a printer before previewing.')
    return client.preview({ printerId: selected[role], format, data, options })
  }
  async function resume() {
    if (!initialized) {
      initialized = true
      // A bounded reconnect burst is followed by low-frequency recovery. Wake,
      // focus and network restoration also recover without replaying print jobs.
      if (typeof window !== 'undefined') {
        const recover = () => {
          if (stopped || pairing || connecting) return
          for (const record of [...pendingReports.values()].filter(canReport).slice(0, 10)) queueReport(record)
          if (!client.isConnected && state.connection !== 'approval-required') reconnect().catch(() => {})
        }
        maintenance = setInterval(recover, 30000)
        const visible = () => { if (!document.hidden) recover() }
        window.addEventListener('focus', recover)
        window.addEventListener('online', recover)
        // Internet loss must not stop a localhost native-manager connection.
        window.addEventListener('offline', recover)
        document.addEventListener('visibilitychange', visible)
        off.push(() => {
          clearInterval(maintenance)
          window.removeEventListener('focus', recover)
          window.removeEventListener('online', recover)
          window.removeEventListener('offline', recover)
          document.removeEventListener('visibilitychange', visible)
        })
      }
      off.push(client.on('job.changed', (job) => { (async () => {
        const rows = await journal.list()
        const found = rows.find((r) => r.agentJobId === job.id) || rows.find((r) => !r.agentJobId && !r.nativeReprint && r.title === job.title && r.printerId === job.printerId)
        if (found) await observe(found, job)
        state.jobs = (await journal.list()).sort((a, b) => b.createdAt - a.createdAt).slice(0, 100)
      })().catch((e) => { state.error = recoveryMessage(e) }) }), client.on('resync', () => { refreshJobs().catch((e) => { state.error = recoveryMessage(e) }) }), client.on('connection.closed', () => {
        invalidatePrinters()
        state.connection = 'disconnected'
        if (!pairing && !connecting && !stopped) reconnect().catch(() => {})
      }))
    }
    state.jobs = (await journal.list()).sort((a, b) => b.createdAt - a.createdAt).slice(0, 100)
    state.documents = await journal.setting('document-fallbacks') || []
    state.printGrants = await journal.setting('print-grants') || []
    if (await journal.setting('approved')) await connect().catch((e) => { state.error = recoveryMessage(e) })
  }
  async function reconnect() {
    if (reconnecting || stopped || !await journal.setting('approved')) return
    reconnecting = true
    try { for (const delay of [1000, 2500, 5000]) { await wait(delay); if (stopped) break; try { await connect(); break } catch { if (state.connection === 'approval-required') break } } }
    finally { reconnecting = false }
  }
  function disconnect() { stopped = true; invalidatePrinters(); client.disconnect(); state.connection = 'disconnected' }
  function dispose() { disconnect(); off.splice(0).forEach((f) => f()); initialized = false }
  async function saveDrawer(profile, config, save) {
    return lock('esafepos-drawer-settings', async () => {
      const value = await binding(profile)
      if (!value.receipt || !state.printGrants.includes(value.receipt)) throw new Error('Approve and save the receipt printer first.')
      // Safe permission probe: preview never creates a spooler job or sends a pulse.
      try { await client.preview({ printerId: value.receipt, format: 'html', data: '<!doctype html><p>Cash drawer permission check</p>' }) }
      catch (error) {
        if (REFRESH_ERRORS.has(error.code)) {
          state.printGrants = state.printGrants.filter((id) => id !== value.receipt)
          await journal.saveSetting('print-grants', [...state.printGrants])
        }
        throw error
      }
      value.drawer = await save({ ...config, printerId: value.receipt }, await device())
      await journal.saveSetting(bindingKey(profile), value); state.bindingRevision++
      await onBindingSaved(profile, value)
      return value.drawer
    })
  }
  async function saveReceiptLayout(profile, roll, layout, guard) {
    const validated = validateReceiptLayout(layout, roll)
    await guard()
    return lock('esafepos-receipt-layout', async () => {
      const value = await binding(profile)
      if (!value.receipt) throw new Error('Save a receipt printer before adjusting its paper layout.')
      value.receiptLayout = { ...value.receiptLayout, [roll]: validated }
      await journal.saveSetting(bindingKey(profile), value); state.bindingRevision++
      await onBindingSaved(profile, value)
      return validated
    })
  }
  async function waitSubmitted(record, timeoutMs = 20000, { audit = true } = {}) {
    record = await journal.get(record?.key) || record
    if (record?.workstation && record.workstation !== await device()) throw new Error('This print confirmation belongs to another device.')
    const drawer = record?.role === 'drawer'
    const unavailable = drawer ? 'Cash drawer opening is not confirmed; receipt printing is paused.' : 'Receipt submission is not confirmed; the drawer was not opened.'
    if (!record?.agentJobId || ['failed', 'cancelled', 'unknown'].includes(record.state)) throw new Error(unavailable)
    async function confirmed(value) {
      // Record the confirmed job before continuing the payment output sequence.
      // Retry only the audit update, never the print or drawer pulse.
      // Legacy receipt-first pulses need the server receipt link updated before
      // authorization. Drawer-first output has no such link and need not wait.
      if (audit) { try { await queueReport(value, { force: true }) } catch { await queueReport(value, { force: true }) } }
      else queueReport(value)
      return value
    }
    if (['submitted', 'completed'].includes(record.state)) return confirmed(record)
    return new Promise((resolve, reject) => {
      let done = false, polling = false, pollTimer
      const stops = [], finish = (error, job) => {
        if (done) return; done = true; clearTimeout(timer); clearTimeout(pollTimer); stops.forEach((off) => off())
        if (error) reject(error)
        else observe(record, job).then(confirmed).then(resolve, reject)
      }
      const check = (job) => {
        if (job?.id !== record.agentJobId) return
        if (['submitted', 'completed'].includes(job.state)) finish(null, job)
        else if (['failed', 'cancelled', 'unknown'].includes(job.state)) finish(new Error(drawer ? unavailable : 'Receipt failed or is uncertain; the drawer was not opened.'))
      }
      const poll = async () => {
        if (done || polling) return
        clearTimeout(pollTimer)
        polling = true
        try { check(await client.jobs.get(record.agentJobId)) }
        catch { /* A missed status read can recover on the next poll/event. */ }
        finally { polling = false; if (!done) pollTimer = setTimeout(poll, 500) }
      }
      const timer = setTimeout(() => finish(new Error(drawer ? unavailable : 'Receipt submission was not confirmed in time. The drawer was not opened.')), timeoutMs)
      stops.push(client.on('job.changed', check), client.on('connection.closed', () => finish(new Error(drawer ? unavailable : 'Connection lost; automatic drawer opening was stopped.'))), client.on('resync', poll))
      poll()
    })
  }
  return { state, binding, saveBinding, applyRemoteBinding, saveReceiptLayout, saveDrawer, waitSubmitted, rememberDocument, connect, refreshPrinters, capabilities, refreshJobs, dispatch, retry, reprint, cancel, preview, resume, disconnect, dispose }
}

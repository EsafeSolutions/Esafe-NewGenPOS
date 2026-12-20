import { call } from './api'
import { printJournal } from './printing/journal.js'
import { deviceToken } from './deviceSettings'

export const remoteActions = ['restart_pos', 'lock_pos', 'sync_sales', 'reconnect_printer', 'refresh_printers', 'configure_printers']
export function terminalIdle(session, cart, manager, doc = document) {
  if (!session.loaded || session.error || session.syncing || cart.submitting || cart.lines.length || cart.exchange) return false
  if (manager.state.busy || manager.state.jobs.some(job => ['prepared', 'queued', 'preparing', 'submitting', 'submitted', 'printing', 'unknown'].includes(job.state))) return false
  if (doc.querySelector('[data-b2b-dirty="true"], .modal-backdrop, .pay-overlay, dialog[open]')) return false
  const field = doc.activeElement
  return !(field?.matches('input, textarea, select') && field.value)
}

export function createRemoteCommandRunner({ session, cart, manager, journal = printJournal, send = call,
  token = deviceToken, reload = () => location.reload(), doc = document, locks = navigator.locks, now = () => Date.now() }) {
  const rpc = (method, args) => send('esafepos.api.terminal_management.' + method,
    { device_token: token(), pos_profile: session.posProfile, ...args }, { timeout: 2500, progress: false })
  async function finish(record) {
    if (record.profile !== session.posProfile || !record.status) return
    if (!record.acknowledged) {
      await rpc('acknowledge_command', { command_id: record.id, claim_id: record.claim_id, status: record.status, result: record.result })
      record.acknowledged = true
      await journal.saveSetting('remote-command:' + record.id, { remoteCommand: record })
    }
    if (record.restart && !record.reloaded && terminalIdle(session, cart, manager, doc) && !session.locked) {
      record.reloaded = true
      await journal.saveSetting('remote-command:' + record.id, { remoteCommand: record })
      reload()
      return true
    }
  }
  async function recoverResults() {
    // Recover acknowledgements only. Never repeat remote effects after a crash.
    const records = (await journal.settings()).map(row => row?.remoteCommand).filter(row => row?.status && row.profile === session.posProfile && (!row.acknowledged || (row.restart && !row.reloaded))).slice(0, 2)
    for (const record of records) {
      try { if (await finish(record)) return true }
      catch { /* Old acknowledgement failures must not block unrelated commands. */ }
    }
    return false
  }
  async function run(offered) {
    if (!locks || !cart || !offered || !remoteActions.includes(offered.action) || offered.profile !== session.posProfile || offered.expires_at * 1000 <= now()) return
    if (!terminalIdle(session, cart, manager, doc) || (offered.action === 'restart_pos' && (session.locked || session.queuedCount))) return
    await locks.request('esafepos-remote-command:' + offered.id, async () => {
      if (await journal.setting('remote-command:' + offered.id)) return
      // Recheck after waiting for another tab and again after the server claim.
      if (!terminalIdle(session, cart, manager, doc)) return
      const response = await rpc('claim_command', { command_id: offered.id })
      const command = response?.command
      if (!command || command.id !== offered.id || command.action !== offered.action || command.profile !== session.posProfile || command.expires_at * 1000 <= now()) return
      const record = { id: command.id, claim_id: command.claim_id, profile: command.profile, attempted: true }
      await journal.saveSetting('remote-command:' + record.id, { remoteCommand: record })
      try {
        if (!terminalIdle(session, cart, manager, doc)) throw new Error('Terminal became busy. No remote action executed.')
        if (command.action === 'restart_pos') {
          if (session.locked || session.queuedCount) throw new Error('Resolve pending sales and unlock the till before restarting.')
          record.restart = true
          record.result = 'POS reload requested; inspect the next terminal report to confirm restart.'
        } else if (command.action === 'lock_pos') {
          if (!session.settings.enable_till_lock) throw new Error('Enable till locking and configure cashier PIN access first.')
          session.lockTill(); record.result = 'POS locked; normal authenticated unlock is required.'
        } else if (command.action === 'sync_sales') {
          await session.flushQueue(); record.result = `Sync finished; ${session.queuedCount} sales remain, ${session.refusedCount} need attention.`
        } else if (command.action === 'configure_printers') {
          await manager.applyRemoteBinding(command.profile, command.configuration, () => {
            if (!terminalIdle(session, cart, manager, doc)) throw new Error('Terminal became busy. Printer assignments were not changed.')
          })
          record.result = 'Approved printer assignments applied. A changed receipt printer requires local drawer/calibration setup.'
        } else {
          await manager.connect()
          if (manager.state.connection !== 'connected') throw new Error('Native printer approval or a running local manager is required.')
          if (command.action === 'refresh_printers') await manager.refreshPrinters()
          record.result = 'Local Print Manager connected; printer discovery refreshed when requested.'
        }
        record.status = 'completed'
      } catch (error) { record.status = 'failed'; record.result = String(error.message || error).slice(0, 500) }
      await journal.saveSetting('remote-command:' + record.id, { remoteCommand: record })
      await finish(record)
    })
  }
  return { run, recoverResults }
}

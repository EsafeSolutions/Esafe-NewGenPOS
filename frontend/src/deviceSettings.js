import { reactive } from 'vue'
import { call, OfflineError } from './api'
import { kvGet, kvSet } from './offline'
import { workstationId, setWorkstationId } from './workstation'
import { printJournal } from './printing/journal.js'
import { normalizePresentation, presentationKey, storePresentation } from './displayContent'

const IDENTITY = 'esafepos-device-identity'
const validId = value => /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(value || '')
const api = (method, args, options = {}) => call('esafepos.api.device_settings.' + method, args, { timeout: 4000, ...options })
export const deviceSettingsState = reactive({ ready: false, deviceId: '', printWorkstation: '', label: '', error: '', pending: false, hasRecoveryCode: false })
let token, initializing
export function deviceToken() { return deviceSettingsState.ready ? token || '' : '' }
const serial = (action) => navigator.locks ? navigator.locks.request('esafepos-device-settings', action) : action()
function cookie() {
  return document.cookie.split('; ').find(row => row.startsWith(IDENTITY + '='))?.slice(IDENTITY.length + 1)
}
async function remember(value) {
  token = value
  document.cookie = `${IDENTITY}=${value}; Path=/; Max-Age=31536000; SameSite=Lax${location.protocol === 'https:' ? '; Secure' : ''}`
  try { localStorage.setItem(IDENTITY, value) } catch { /* cookie/IndexedDB fallback */ }
  await kvSet(IDENTITY, value).catch(() => {})
}
async function applyIdentity(data) {
  if (!data?.device_id || !/^[A-Za-z0-9-]{16,80}$/.test(data.workstation || '') || !validId(data.print_workstation)) {
    throw new Error('The server did not return a valid device identity. Keep this device’s current printer setup and try syncing again.')
  }
  const previous = await printJournal.setting('workstation')
  let changed = Boolean(previous && previous !== data.print_workstation)
  for (const value of await printJournal.settings()) {
    if (!value?.profile) continue
    const foreign = value.workstation && value.workstation !== data.print_workstation
    await printJournal.saveSetting('binding:' + value.profile, changed || foreign ? null : { ...value, workstation: data.print_workstation })
    if (foreign) changed = true
  }
  if (changed) {
    await printJournal.saveSetting('approved', false)
    await printJournal.saveSetting('print-grants', [])
  }
  setWorkstationId(data.workstation)
  await printJournal.saveSetting('workstation', data.print_workstation)
  deviceSettingsState.label = data.label
  deviceSettingsState.deviceId = data.device_id
  deviceSettingsState.printWorkstation = data.print_workstation
  deviceSettingsState.hasRecoveryCode = !!data.has_recovery_code
  deviceSettingsState.ready = true
  deviceSettingsState.error = ''
}
export async function initializeDeviceSettings() {
  if (initializing) return initializing
  initializing = serial(async () => {
    try {
      let saved
      try { saved = localStorage.getItem(IDENTITY) } catch { /* fallback */ }
      const candidates = [cookie(), saved, await kvGet(IDENTITY).catch(() => null)]
      await remember(candidates.find(validId) || crypto.randomUUID())
      // Preserve the original shift identity if only localStorage was cleared.
      const cachedShift = await kvGet('device-shift-workstation').catch(() => null) || await kvGet('shift-workstation').catch(() => null)
      const shift = cachedShift || workstationId()
      setWorkstationId(shift)
      const print = await printJournal.setting('workstation') || crypto.randomUUID()
      await applyIdentity(await api('resolve', { device_token: token, workstation: shift, print_workstation: print }, { timeout: 1500 }))
      await kvSet('device-shift-workstation', workstationId()).catch(() => {})
      return true
    } catch (error) {
      deviceSettingsState.error = error.message
      return false
    }
  }).finally(() => { initializing = null })
  return initializing
}
const pendingKey = () => 'device-pending:' + token
async function pending() { return await kvGet(pendingKey()) || {} }
function localDisplay(profile) {
  try { const raw = localStorage.getItem(presentationKey(profile)); return raw ? normalizePresentation(JSON.parse(raw)) : null } catch { return null }
}
async function flushPending() {
  const changes = await pending()
  let failure = ''
  for (const [profile, kinds] of Object.entries(changes)) {
    for (const [kind, value] of Object.entries(kinds)) {
      try { await api('save', { device_token: token, pos_profile: profile, kind, value }) }
      catch (error) {
        deviceSettingsState.pending = true; deviceSettingsState.error = error.message
        if (error instanceof OfflineError) return false
        // A previous manager's pending printer edit must not block cashier display saves.
        failure = error.message
        continue
      }
      delete kinds[kind]
      if (!Object.keys(kinds).length) delete changes[profile]
      await kvSet(pendingKey(), changes)
    }
  }
  deviceSettingsState.pending = Object.keys(changes).length > 0
  deviceSettingsState.error = failure
  return !deviceSettingsState.pending
}
export async function saveDevicePreference(profile, kind, value) {
  if (!profile) return
  if (!token) await initializeDeviceSettings()
  return serial(async () => {
    try {
      const changes = await pending()
      changes[profile] = { ...changes[profile], [kind]: JSON.parse(JSON.stringify(value)) }
      await kvSet(pendingKey(), changes)
      deviceSettingsState.pending = true
      await flushPending()
    } catch (error) { deviceSettingsState.error = error.message }
  })
}
export async function restoreDeviceSettings(profile) {
  if (!profile || !deviceSettingsState.ready) return
  return serial(async () => {
    try {
      await flushPending()
      const data = await api('load', { device_token: token, pos_profile: profile })
      if (data.device_id !== deviceSettingsState.deviceId || data.pos_profile !== profile ||
          data.print_workstation !== deviceSettingsState.printWorkstation ||
          data.print_workstation !== await printJournal.setting('workstation')) {
        throw new Error('The saved printer settings belong to another device or outlet. Sync this device again.')
      }
      const { preferences, can_save_printers } = data
      Object.assign(preferences, (await pending())[profile] || {})
      const local = { display: localDisplay(profile), printers: await printJournal.setting('binding:' + profile) }
      // Adopt existing browser settings once. Subsequent visits use the server copy.
      for (const kind of ['display', 'printers']) {
        if (!preferences[kind] && local[kind] && (kind === 'display' || can_save_printers)) {
          await api('save', { device_token: token, pos_profile: profile, kind, value: local[kind] })
          preferences[kind] = local[kind]
        }
      }
      if (preferences.display) storePresentation(profile, normalizePresentation(preferences.display))
      if (preferences.printers) await printJournal.saveSetting('binding:' + profile, { ...preferences.printers, profile, workstation: data.print_workstation })
      if (!deviceSettingsState.pending) deviceSettingsState.error = ''
      return preferences.display ? normalizePresentation(preferences.display) : local.display
    } catch (error) { deviceSettingsState.error = error.message }
  })
}
export async function createDeviceRecoveryCode(label) {
  if (!deviceSettingsState.ready && !await initializeDeviceSettings()) throw new Error(deviceSettingsState.error)
  const data = await api('recovery_code', { device_token: token, label })
  deviceSettingsState.label = data.label
  deviceSettingsState.hasRecoveryCode = true
  return data.recovery_code
}
export async function recoverDeviceSettings(code, profile) {
  // Use a fresh token so the old identity is invalidated only on server success.
  const fresh = crypto.randomUUID()
  const data = await api('recover', { device_token: fresh, code: code.trim().toLowerCase(), pos_profile: profile })
  await serial(async () => {
    await remember(fresh)
    await applyIdentity(data)
    await kvSet('device-shift-workstation', data.workstation).catch(() => {})
    // Restored preferences never restore native grants or an approval flag.
    await printJournal.saveSetting('approved', false)
    await printJournal.saveSetting('print-grants', [])
  })
  return restoreDeviceSettings(profile)
}

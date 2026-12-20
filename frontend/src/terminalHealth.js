import { call } from './api'
import { deviceSettingsState, deviceToken } from './deviceSettings'
import { createRemoteCommandRunner } from './remoteCommands'

// One bounded, metadata-only report per minute per browser device, shared by tabs.
export function startTerminalHealth(session, manager, { cart } = {}) {
  let stopped = false, running = false, last = 0
  const remote = cart ? createRemoteCommandRunner({ session, cart, manager }) : null
  const report = async () => {
    if (stopped || running || document.hidden || session.offline ||
      !session.loaded || !session.user || !session.posProfile || !deviceSettingsState.ready || !deviceToken()) return
    running = true
    try {
      const action = async () => {
        const key = 'esafepos-terminal-report:' + deviceSettingsState.deviceId
        let previous = last
        try { previous = Math.max(previous, Number(localStorage.getItem(key)) || 0) } catch {}
        if (Date.now() - previous < 60000 || stopped) return
        last = Date.now()
        try { localStorage.setItem(key, String(last)) } catch {}
        const result = await call('esafepos.api.device_settings.report_health', {
          device_token: deviceToken(), pos_profile: session.posProfile,
          health: { version: __ESAFEPOS_VERSION__, queued: session.queuedCount || 0,
            refused: session.refusedCount || 0, printer: manager.state.connection,
            remote_protocol: remote ? 1 : 0, locked: Boolean(session.locked),
            printers: manager.state.printers.slice(0, 100).map(printer => ({ id: printer.id,
              name: String(printer.name || printer.id).slice(0, 300), approved: manager.state.printGrants.includes(printer.id) })) },
        }, { timeout: 2500, progress: false })
        if (remote && !stopped) {
          if (await remote.recoverResults()) return
          for (const command of (result?.commands || []).slice(0, 1)) await remote.run(command)
        }
      }
      if (navigator.locks) await navigator.locks.request('esafepos-terminal-report', action)
      else await action()
    } catch { /* No cashier notices and no immediate retry storm. */ }
    finally { running = false }
  }
  const timer = setInterval(report, 60000)
  document.addEventListener('visibilitychange', report)
  report()
  return () => { stopped = true; clearInterval(timer); document.removeEventListener('visibilitychange', report) }
}

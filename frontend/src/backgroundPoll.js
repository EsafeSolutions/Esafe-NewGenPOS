// Best-effort badges/access hints: lifecycle events share the scheduled budget.
// Transaction authorization remains in the server endpoints.
export function backgroundPoll({ run, canRun, scope = () => '', intervalMs, now = () => Date.now() }) {
  let busy = false, lastAttempt = -Infinity, previousScope
  return async function poll(force = false) {
    if (busy || !canRun()) return
    const context = scope()
    if (force !== true && context === previousScope && now() - lastAttempt < intervalMs) return
    previousScope = context
    lastAttempt = now()
    busy = true
    try { await run() }
    catch { /* A failed background hint waits for the next scheduled attempt. */ }
    finally { busy = false }
  }
}

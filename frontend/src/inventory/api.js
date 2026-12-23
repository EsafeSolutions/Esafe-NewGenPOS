// Shared online-only client. No stock or valuation mutations enter the till queue.
export async function inventoryCall(method, args = {}, write = false, namespace = 'inventory_dashboard') {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), write ? 60000 : 30000)
  try {
    const response = await fetch(`/api/method/esafepos.api.${namespace}.${method}${write ? '' : '?' + new URLSearchParams(args)}`, {
      method: write ? 'POST' : 'GET', credentials: 'same-origin', cache: 'no-store', signal: controller.signal,
      headers: write ? { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': window.csrf_token || '' } : {},
      ...(write ? { body: JSON.stringify(args) } : {}),
    })
    if (response.status === 401 || response.redirected) throw new Error('Your session expired. Sign in again or reload this page.')
    let payload
    try { payload = await response.json() } catch { throw new Error('The server did not return an inventory response. Reload or sign in again.') }
    if (!response.ok || payload.exc) {
      let message = response.status === 403 ? 'Your account cannot perform this inventory action. Check access or reload to renew your session.' : 'The inventory request failed. Refresh and try again.'
      try {
        const messages = JSON.parse(payload._server_messages || '[]')
        const last = messages[messages.length - 1]
        const detail = typeof last === 'string' ? JSON.parse(last) : last
        if (detail?.message) {
          const text = new DOMParser().parseFromString(detail.message, 'text/html').body.textContent
          if (text) message = text
        }
      } catch { /* Keep a useful plain fallback; never render server HTML. */ }
      throw new Error(message)
    }
    if (!payload.message) throw new Error('No inventory result was returned.')
    return payload.message
  } catch (error) {
    if (error.name === 'AbortError') throw new Error(write ? 'The request timed out. If submitting, retry this same preview to safely check its result.' : 'The inventory request timed out. Try again.')
    if (!navigator.onLine) throw new Error('You are offline. Inventory reports and valuation changes need a server connection.')
    throw error
  } finally { clearTimeout(timer) }
}

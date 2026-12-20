// Copyright (c) 2026 Esafe (PVT) LTD
// SPDX-License-Identifier: AGPL-3.0-only
// "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md.
import { locale } from './i18n'
import { plainText } from './format'
import { workstationId } from './workstation'
import { requestProgressLabel, withOperation } from './processing.js'
import { reactive } from 'vue'

export const serverConnection = reactive({ reason: '', retryAt: 0 })
export function serverRetryDelay() { return Math.max(0, throttledUntil - Date.now()) }

export class ApiError extends Error {}

// Share the throttle window across all API callers in this till. A missing
// Retry-After must not produce a tight reconnect loop against an exhausted site.
let throttledUntil = 0

// The network itself failed (no connection / server unreachable), distinct
// from the server rejecting the request. Callers use this to switch the POS
// into offline mode.
export class OfflineError extends Error {
  constructor(reason = 'unreachable') {
    super(reason === 'busy' ? 'Server busy; saved work will retry later' : reason === 'slow' ? 'Server response timed out' : 'No connection to the server')
    this.reason = reason
    serverConnection.reason = reason
  }
}

// Every call gets a deadline. Without one, a connection that dies mid-request
// leaves the browser waiting a minute or more before it gives up, and all that
// time the till still shows itself as online. A deadline is what turns "the
// network went away" into offline mode quickly.
const TIMEOUT_MS = 12000
// Posting a sale, taking one back or pulling the whole catalogue legitimately
// takes longer. A sale carries an idempotency key, so the retry after a
// timeout can never post it twice.
const SLOW_CALLS = /create_valuation_correction|submit_valuation_correction|submit_sale|create_customer_invoice|create_return|sell_gift_card|close_register|get_full_catalog|buying\.(create_invoice|pay_supplier)|b2b\.(save_document|submit_document|convert_document|cancel_and_amend)|b2b_payments\./
const LONG_TIMEOUT_MS = 20000
const CATALOG_TIMEOUT_MS = 60000

function deadlineFor(method) {
  if (/get_full_catalog/.test(method)) return CATALOG_TIMEOUT_MS
  return SLOW_CALLS.test(method) ? LONG_TIMEOUT_MS : TIMEOUT_MS
}

// The page can come back from the device's own copy (a reload while the shop
// was offline), and the token baked into it may be one the server has since
// rotated. Fetch a fresh one rather than making the cashier reload.
async function refreshCsrfToken(timeout = 4000) {
  const controller = new AbortController(), timer = setTimeout(() => controller.abort(), timeout)
  try {
    const html = await fetch('/pos', { cache: 'reload', credentials: 'same-origin', signal: controller.signal }).then((r) =>
      r.text()
    )
    const found = html.match(/csrf_token\s*=\s*"([^"]+)"/)
    if (!found) return false
    window.csrf_token = found[1]
    return true
  } catch {
    throw new OfflineError(controller.signal.aborted ? 'slow' : 'unreachable')
  } finally { clearTimeout(timer) }
}

export async function call(method, args = {}, options = {}) {
  const label = options.progress === false ? null : requestProgressLabel(method)
  return label ? withOperation(label, () => request(method, args, options)) : request(method, args, options)
}

async function request(method, args = {}, options = {}) {
  if (navigator.onLine === false) throw new OfflineError('network')
  if (Date.now() < throttledUntil) throw new OfflineError('busy')
  let res
  let data = {}
  const deadline = options._deadline || Date.now() + (options.timeout || deadlineFor(method))
  if (Date.now() >= deadline) throw new OfflineError('slow')
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), Math.max(1, deadline - Date.now()))
  try {
    const transport = options.onUploadProgress ? (url, init) => uploadRequest(url, init, options.onUploadProgress) : fetch
    res = await transport(`/api/method/${method}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
        'X-Frappe-CSRF-Token': window.csrf_token || '',
        'X-ESAFEPOS-Workstation': workstationId(),
      },
      // _lang is Frappe's own request language: the server's messages (and
      // ERPNext's) come back in the language on the screen, whatever the
      // user's language in the desk. No EsafePOS method takes **kwargs, so
      // it never reaches one as an argument. A queued sale is sent in the
      // language it was made in (options.lang).
      body: JSON.stringify({ ...args, _lang: options.lang || locale.value }),
      signal: controller.signal,
    })
    try { data = (await res.json()) || {} }
    catch (error) { if (controller.signal.aborted) throw error /* non-JSON gateway page */ }
  } catch {
    // A refused connection and a request that ran out of time mean the same
    // thing to the till: the server is not reachable right now.
    throw new OfflineError(controller.signal.aborted ? 'slow' : 'unreachable')
  } finally {
    clearTimeout(timer)
  }
  if (res.status === 429) {
    const retry = res.headers.get('Retry-After')
    const seconds = retry && Number(retry)
    const delay = Number.isFinite(seconds) && seconds > 0
      ? seconds * 1000 : Date.parse(retry) - Date.now()
    throttledUntil = Date.now() + Math.max(1000, Number.isFinite(delay) ? delay : 60000)
    serverConnection.retryAt = throttledUntil
    throw new OfflineError('busy')
  }
  if (!res.ok && data && data.exc_type === 'CSRFTokenError' && !options._retried) {
    if (await refreshCsrfToken(Math.max(1, Math.min(4000, deadline - Date.now())))) {
      return request(method, args, { ...options, _retried: true, _deadline: deadline })
    }
  }
  if (!res.ok) {
    // Deployments/reverse proxies can return HTML maintenance/gateway pages.
    // Preserve real Frappe validation/permission failures as refusals.
    if (res.status >= 500 && !data.exc_type && !data._server_messages && !data.exception) {
      throw new OfflineError()
    }
    throw new ApiError(extractMessage(data) || `Request failed (${res.status})`)
  }
  if (!serverRetryDelay()) {
    serverConnection.reason = ''
    serverConnection.retryAt = 0
  }
  return data.message
}

// XHR exposes real byte progress; response/error/CSRF policy stays in request().
function uploadRequest(url, init, progress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    const abort = () => xhr.abort()
    xhr.open(init.method, url); xhr.withCredentials = true
    for (const [key, value] of Object.entries(init.headers)) xhr.setRequestHeader(key, value)
    xhr.upload.onprogress = event => { if (event.lengthComputable) progress(Math.min(100, Math.round(event.loaded / event.total * 100))) }
    xhr.upload.onload = () => progress(100)
    xhr.onload = () => resolve({ ok: xhr.status >= 200 && xhr.status < 300, status: xhr.status,
      headers: { get: key => xhr.getResponseHeader(key) }, json: async () => JSON.parse(xhr.responseText) })
    xhr.onerror = () => reject(new Error('Upload failed'))
    xhr.onabort = () => reject(new Error('Upload cancelled'))
    xhr.onloadend = () => init.signal.removeEventListener('abort', abort)
    if (init.signal.aborted) { reject(new Error('Upload cancelled')); return }
    init.signal.addEventListener('abort', abort, { once: true }); xhr.send(init.body)
  })
}

function extractMessage(data) {
  // Frappe packs user-facing errors into _server_messages (a JSON string of
  // JSON strings) or exception text.
  try {
    if (data._server_messages) {
      const messages = JSON.parse(data._server_messages)
      return messages
        .map((m) => {
          try {
            return stripHtml(JSON.parse(m).message)
          } catch {
            return stripHtml(m)
          }
        })
        .join('\n')
    }
    if (data.exception) {
      const parts = String(data.exception).split(':')
      return parts.slice(1).join(':').trim() || data.exception
    }
  } catch {
    /* fall through */
  }
  return null
}

function stripHtml(text) {
  return plainText(text) || String(text ?? '')
}

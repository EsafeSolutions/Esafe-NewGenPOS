import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import { startAppUpdates } from './src/appUpdates.js'

const source = readFileSync(new URL('./src/api.js', import.meta.url), 'utf8')
  .replace(/^import .*$/gm, '').replace(/export /g, '')
let now = 1000000, requests = 0, status = 429, retry = '120'
const context = vm.createContext({
  navigator: { onLine: true }, window: {}, AbortController, setTimeout, clearTimeout,
  Date: class extends Date { static now() { return now } },
  locale: { value: 'en' }, workstationId: () => 'till', plainText: s => s,
  fetch: async () => { requests++; return { status, ok: status === 200,
    headers: { get: () => retry }, json: async () => ({ message: 'ok' }) } },
})
vm.runInContext(source + '\n globalThis.api = { call, OfflineError, ApiError }', context)
const { call, OfflineError, ApiError } = context.api
await assert.rejects(call('sale'), OfflineError)
await assert.rejects(call('ping'), OfflineError)
assert.equal(requests, 1, 'all endpoints respect Retry-After without another request')
now += 120001; status = 200
assert.equal(await call('ping'), 'ok')
status = 429; retry = null
await assert.rejects(call('sale'), OfflineError)
now += 60000
await assert.rejects(call('ping'), OfflineError)
assert.equal(requests, 3, 'missing header backs off for five minutes')
now += 240001; status = 403
await assert.rejects(call('sale'), ApiError)
status = 429; retry = new Date(now + 180000).toUTCString()
await assert.rejects(call('sale'), OfflineError)
now += 60000
await assert.rejects(call('ping'), OfflineError)
now += 120001; status = 200
assert.equal(await call('ping'), 'ok', 'HTTP date Retry-After expires')

const browser = Object.assign(new EventTarget(), { navigator: { onLine: true },
  document: Object.assign(new EventTarget(), { hidden: false }) })
let allowed = false, reads = 0
const updater = startAppUpdates({ browser, currentRevision: '1', canCheck: () => allowed,
  canReload: () => true, readRevision: async () => { reads++; return { revision: '1' } } })
try {
  await updater.check(); assert.equal(reads, 0, 'offline till skips update requests')
  allowed = true; await updater.check(); assert.equal(reads, 1)
} finally { updater.stop() }

const worker = readFileSync(new URL('./public/sw.js', import.meta.url), 'utf8')
const postSource = worker.slice(worker.indexOf('async function post('), worker.indexOf('async function sendQueue('))
vm.runInContext(postSource + '\nglobalThis.post = post', context)
status = 429
await assert.rejects(context.post('sale', {}, '', 'en', 'till'), /temporarily unavailable/)
console.log('Compute checks passed: throttle cooldown, recovery, validation errors, offline update gating and background queue preservation.')

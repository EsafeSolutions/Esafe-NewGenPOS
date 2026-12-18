import assert from 'node:assert/strict'
import vm from 'node:vm'
import { readFile } from 'node:fs/promises'
const source = await readFile(new URL('./public/sw.js', import.meta.url), 'utf8')
let network = async () => new Response('{"message":{"name":"INV-TEST"}}')
let aborted = 0
const images = new Map()
const cache = { match: async key => images.get(String(key))?.clone(), put: async (key, value) => images.set(String(key), value),
  keys: async () => [...images.keys()], delete: async key => images.delete(String(key)) }
const sandbox = vm.createContext({ URL, Response, Headers, AbortController,
  caches: { open: async () => cache },
  setTimeout: (fn, ms) => setTimeout(fn, ms >= 8000 ? 20 : ms), clearTimeout,
  fetch: (...args) => network(...args), self: { location: { href: 'https://pos.test/sw.js?v=test', origin: 'https://pos.test' }, addEventListener() {} },
})
vm.runInContext(source + '\nglobalThis.test = { post, csrfToken, cachedImage, cachedPage }', sandbox)
const post = () => sandbox.test.post('esafepos.api.sales.submit_sale', {}, 'token', 'en', 'till')
assert.equal((await post()).data.message.name, 'INV-TEST')
network = async () => new Response('<html>Interrupted proxy response</html>', { status: 200 })
await assert.rejects(post(), /incomplete/)
network = async () => new Response('Gateway unavailable', { status: 503 })
await assert.rejects(post(), /temporarily unavailable/)
network = (url, { signal }) => new Promise((resolve, reject) => signal.addEventListener('abort', () => { aborted++; reject(new Error('Timed out')) }, { once: true }))
await assert.rejects(post(), /Timed out/)
await assert.rejects(() => sandbox.test.csrfToken(), /Timed out/)
assert.equal(aborted, 2)
for (let index = 0; index < 200; index++) images.set('old-' + index, new Response('old image'))
network = async () => new Response('saved picture', { headers: { 'Content-Type': 'image/png' } })
await sandbox.test.cachedImage('https://pos.test/files/product.png')
assert.equal(images.size, 200)
assert.equal(images.has('old-0'), false)
network = async () => { throw new Error('Offline') }
assert.equal(await (await sandbox.test.cachedImage('https://pos.test/files/product.png')).text(), 'saved picture')
assert.equal((await sandbox.test.cachedImage('https://pos.test/files/missing.png')).status, 503)
console.log('PASS worker requests release stalled uploads, bound token fetches and reject incomplete success responses')
console.log('PASS optional images survive offline access within a 200-entry cache and missing images fail independently')
let shellRequests=0
images.set('/pos',new Response('<html>cached working till</html>'))
network=async()=>{shellRequests++;throw new Error('ERP compute stopped')}
assert.match(await (await sandbox.test.cachedPage({url:'https://pos.test/pos?v=test'})).text(),/cached working till/)
assert.equal(shellRequests,0,'A prepared till reloads its cached shell without contacting a stopped ERP')
console.log('PASS cached POS shell reload requires zero ERP requests during a complete server outage')

// Local QA fixture only. Never used by the production dashboard.
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'

const root = resolve('../esafepos/public/pos')
const fixture = {
  from_date: '2026-12-07', to_date: '2026-12-07', currency: 'LKR', by: 'hour',
  totals: { total: 12480, sales: 24, returns: 1, sales_total: 12960, returns_total: -480, average_sale: 540, items_sold: 126 },
  series: [500, 900, 1400, 2100, 1700, 1900, 1600, 2380].map((total, i) => ({ key: String(i + 9).padStart(2, '0'), total })),
  payments: [{ mode_of_payment: 'Cash', amount: 6240 }, { mode_of_payment: 'Card', amount: 4992 }, { mode_of_payment: 'Bank transfer', amount: 1248 }],
}
const server = createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost')
  try {
    if (url.pathname.startsWith('/api/method/')) {
      res.setHeader('Content-Type', 'application/json')
      const referer = new URL(req.headers.referer || 'http://localhost')
      if (referer.searchParams.has('denied')) { res.writeHead(403); res.end('{}'); return }
      if (referer.searchParams.has('expired')) { res.writeHead(401); res.end('{}'); return }
      const data = url.pathname.endsWith('dashboard.bootstrap')
        ? { today: '2026-12-07', companies: ['ESAFE Retail Stores'], profiles: [{ name: 'Main register', company: 'ESAFE Retail Stores' }] }
        : { ...fixture, from_date: url.searchParams.get('from_date'), to_date: url.searchParams.get('to_date'), ...(referer.searchParams.has('empty') ? { series: [], payments: [], totals: {} } : {}) }
      res.end(JSON.stringify({ message: data })); return
    }
    if (url.pathname === '/mobile') {
      res.setHeader('Content-Type', 'text/html')
      res.end('<html><body style="margin:0;background:#edf2f3"><iframe title="Mobile dashboard preview" src="/dashboard" style="display:block;width:390px;height:1100px;border:0;margin:20px auto"></iframe></body></html>'); return
    }
    if (url.pathname === '/dashboard') {
      res.setHeader('Content-Type', 'text/html')
      res.end((await readFile('../esafepos/www/dashboard.html', 'utf8')).replaceAll('{{ dashboard_revision }}', 'fixture')); return
    }
    const name = url.pathname.replace('/assets/esafepos/pos/', '').replace(/^\//, '')
    if (!/^[\w.-]+$/.test(name)) { res.writeHead(404); res.end(); return }
    const types = { js: 'text/javascript', css: 'text/css', webmanifest: 'application/manifest+json', png: 'image/png', svg: 'image/svg+xml' }
    res.setHeader('Content-Type', types[name.split('.').pop()] || 'text/plain')
    if (name === 'dashboard-sw.js') res.setHeader('Service-Worker-Allowed', '/dashboard')
    res.end(await readFile(resolve(root, name)))
  } catch { res.writeHead(404); res.end() }
})
server.listen(0, '127.0.0.1', () => console.log(`Dashboard QA fixture: http://127.0.0.1:${server.address().port}/dashboard (also /mobile, ?empty, ?denied, ?expired)`))

// Repair only this agreed build. Stage the entire manifest before replacing
// shell entries, and never touch IndexedDB, sales queues or another revision.
export async function restoreOfflineShell(revision, browser = window) {
  if (!revision || !browser.caches) throw new Error('Offline app storage is unavailable.')
  async function download(url) {
    const controller = new AbortController(), timer = setTimeout(() => controller.abort(), 60000)
    try {
      const response = await browser.fetch(url, { cache: 'no-store', credentials: 'same-origin', signal: controller.signal })
      if (!response.ok || response.redirected) throw new Error('Offline app files could not be downloaded. Try again.')
      const mime = response.headers.get('Content-Type') || ''
      const path = url.split('?')[0]
      if ((path.endsWith('.js') && !/javascript|ecmascript/i.test(mime)) || (path.endsWith('.css') && !/text\/css/i.test(mime))) {
        throw new Error('The server returned invalid offline app files. Try again after the update finishes.')
      }
      const body = await response.arrayBuffer(), headers = new Headers(response.headers)
      headers.delete('Content-Encoding'); headers.delete('Content-Length')
      return new Response(body, { headers })
    } finally { clearTimeout(timer) }
  }
  const page = await download('/pos')
  if (!(await page.clone().text()).includes('window.esafepos_shell_revision = "' + revision + '"')) {
    throw new Error('A newer POS build is available. Review Agree and update before preparing offline files.')
  }
  const base = '/assets/esafepos/pos/'
  const files = await (await download(base + 'offline-assets.json?v=' + encodeURIComponent(revision))).json()
  if (!Array.isArray(files) || !files.includes('pos.js') || !files.includes('pos.css') ||
      files.some(name => typeof name !== 'string' || !/^[\w./-]+$/.test(name) || name.includes('..') || name.startsWith('/'))) {
    throw new Error('The offline app file list is invalid.')
  }
  const urls = files.map(name => base + name + (['pos.js', 'pos.css'].includes(name) ? '?v=' + encodeURIComponent(revision) : ''))
  const responses = await Promise.all(urls.map(download))
  const cache = await browser.caches.open('esafepos-shell-' + revision)
  await Promise.all(urls.map((url, index) => cache.put(url, responses[index])))
  await cache.put('/pos', page)
  await cache.put(base + 'offline-assets.json', new Response(JSON.stringify(files), { headers: { 'Content-Type': 'application/json' } }))
}

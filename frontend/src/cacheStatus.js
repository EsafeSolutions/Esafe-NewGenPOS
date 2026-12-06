import { kvGet, catalogCount } from './offline'

// Inspect existing entries only; never clear data, activate workers or reload.
export async function readCacheStatus({ profile, user, revision = window.esafepos_shell_revision,
  browser = window, read = kvGet, count = catalogCount } = {}) {
  const result = { core: false, shellSupported: Boolean(browser.caches && browser.navigator.serviceWorker),
    bootstrap: false, products: 0, catalogScope: false, savedAt: '', persistent: null, error: false }
  const local = await Promise.allSettled([read('bootstrap'), count(), read('catalog_snapshot')])
  if (local.some(value => value.status === 'rejected')) result.error = true
  const bootstrap = local[0].status === 'fulfilled' ? local[0].value : null
  const metadata = local[2].status === 'fulfilled' ? local[2].value : null
  result.bootstrap = Boolean(bootstrap && bootstrap.user === user && bootstrap.pos_profile === profile)
  result.products = local[1].status === 'fulfilled' ? local[1].value : 0
  result.catalogScope = Boolean(metadata && metadata.user === user && metadata.pos_profile === profile && metadata.count === result.products)
  result.savedAt = result.catalogScope ? metadata.saved_at || '' : ''
  try {
    if (result.shellSupported && revision) {
      const name = 'esafepos-shell-' + revision
      if ((await browser.caches.keys()).includes(name)) {
        const cache = await browser.caches.open(name)
        const [page, js, css] = await Promise.all([
          cache.match('/pos'), cache.match('/assets/esafepos/pos/pos.js?v=' + encodeURIComponent(revision)),
          cache.match('/assets/esafepos/pos/pos.css?v=' + encodeURIComponent(revision)),
        ])
        result.core = Boolean(page?.ok && js?.ok && css?.ok &&
          /javascript|ecmascript/i.test(js.headers.get('Content-Type') || '') &&
          /text\/css/i.test(css.headers.get('Content-Type') || '') &&
          (await page.text()).includes('window.esafepos_shell_revision = "' + revision + '"'))
      }
    }
    if (browser.navigator.storage?.persisted) result.persistent = await browser.navigator.storage.persisted()
  } catch { result.error = true }
  return result
}

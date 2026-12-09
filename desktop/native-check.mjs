// Native Windows/WebView2 smoke test. Use a debug build and isolated test data.
// The optional site probe only reads public assets; it never signs in or posts.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdir, mkdtemp, readdir, readFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
const { chromium } = await import(
  process.env.PLAYWRIGHT_MODULE ||
    '../frontend/.label-test-tools/node_modules/playwright/index.mjs'
)
const root = path.dirname(fileURLToPath(import.meta.url))
await mkdir(path.resolve(root, '../.tmp'), { recursive: true })
const data = await mkdtemp(path.resolve(root, '../.tmp/desktop-native-'))
const executable = path.resolve(
  process.env.DESKTOP_BINARY ||
    path.join(root, 'src-tauri/target/debug/esafepos-desktop.exe'),
)
const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
async function debuggingPort(folder) {
  for (const row of await readdir(folder, { withFileTypes: true }).catch(
    () => [],
  )) {
    const filename = path.join(folder, row.name)
    if (row.name === 'DevToolsActivePort')
      return Number((await readFile(filename, 'utf8')).split('\n')[0])
    if (row.isDirectory()) {
      const port = await debuggingPort(filename)
      if (port) return port
    }
  }
}
let child, browser, siteBrowser
async function connectSite(id) {
  const started = Date.now()
  while (Date.now() - started < 30000) {
    const port = await debuggingPort(path.join(data, 'sites', id))
    if (port) {
      try {
        siteBrowser = await chromium.connectOverCDP(`http://127.0.0.1:${port}`)
        const context = siteBrowser.contexts()[0]
        return context.pages()[0] || await context.waitForEvent('page')
      } catch {}
    }
    await delay(250)
  }
  throw new Error('The isolated POS WebView2 environment did not start')
}
async function start() {
  child = spawn(executable, [], {
    windowsHide: true,
    env: {
      ...process.env,
      ESAFEPOS_DESKTOP_TEST_DATA_DIR: data,
      WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: '--remote-debugging-port=0',
    },
  })
  child.on('error', (err) => console.error(err))
  child.stderr.on('data', (bytes) => process.stderr.write(bytes))
  const started = Date.now()
  let port
  while (Date.now() - started < 90000) {
    port = await debuggingPort(path.join(data, 'launcher'))
    if (port) {
      try {
        browser = await chromium.connectOverCDP(`http://127.0.0.1:${port}`)
        break
      } catch {}
    }
    if (child.exitCode !== null)
      throw new Error(`Application exited with ${child.exitCode}`)
    await delay(250)
  }
  assert(browser, 'WebView2 debugging endpoint did not start')
  let page = browser.contexts()[0].pages()[0]
  if (!page) page = await browser.contexts()[0].waitForEvent('page')
  await page.getByRole('heading', { name: 'Your POS, connected.' }).waitFor()
  return page
}
async function stop() {
  await siteBrowser?.close().catch(() => {})
  siteBrowser = null
  await browser?.close().catch(() => {})
  browser = null
  if (child && child.exitCode === null) {
    child.kill()
    await delay(1500)
  }
}
try {
  let page = await start()
  const invoke = (command, args = {}) =>
    page.evaluate(
      ([cmd, values]) => window.__TAURI_INTERNALS__.invoke(cmd, values),
      [command, args],
    )
  assert.equal((await invoke('desktop_info')).version, '0.1.0')
  await assert.rejects(
    () =>
      invoke('save_connection', {
        id: null,
        name: 'Bad',
        serverUrl: 'http://shop.example',
      }),
    /HTTPS/,
  )
  await page.getByLabel('Connection name').fill('Native verification')
  await page
    .getByLabel('ERPNext site address')
    .fill('https://desktop-check.invalid/pos')
  await page
    .getByRole('button', { name: 'Save connection', exact: true })
    .click()
  await page.getByText('Connection saved on this device.').waitFor()
  const profiles = await invoke('list_connections')
  assert.equal(profiles.length, 1)
  assert.equal(profiles[0].serverUrl, 'https://desktop-check.invalid/')
  await assert.rejects(
    () =>
      invoke('save_connection', {
        id: profiles[0].id,
        name: 'Retarget',
        serverUrl: 'https://other.invalid',
      }),
    /cannot change/,
  )
  if (process.env.DESKTOP_TEST_SITE) {
    const status = await invoke('test_connection', {
      serverUrl: process.env.DESKTOP_TEST_SITE,
    })
    assert(status.latencyMs >= 0)
    console.log(
      'Live public POS manifest verified through native Rust transport.',
    )
    const live = await invoke('save_connection', {
      id: null,
      name: 'Live connection verification',
      serverUrl: process.env.DESKTOP_TEST_SITE,
    })
    await invoke('open_pos', { id: live.id })
    const pos = await connectSite(live.id)
    await pos.waitForURL(url => url.pathname === '/login', { timeout: 60000 })
    const remoteAccess = await pos.evaluate(async () => {
      if (!window.__TAURI_INTERNALS__) return 'No native bridge'
      try {
        await window.__TAURI_INTERNALS__.invoke('list_connections')
        return 'ALLOWED'
      } catch (error) { return String(error) }
    })
    assert.notEqual(remoteAccess, 'ALLOWED', 'Remote site must not access native connections')
    const beforePopup = await invoke('plugin:window|get_all_windows')
    await pos.evaluate(() => { window.open('/pos#/display', 'native-display-verification') })
    let afterPopup = []
    for (let attempt = 0; attempt < 80; attempt++) {
      afterPopup = await invoke('plugin:window|get_all_windows')
      if (afterPopup.length > beforePopup.length) break
      await delay(250)
    }
    assert.equal(afterPopup.length, beforePopup.length + 1, 'Same-origin display/document popup should open')
    await pos.evaluate(() => { window.open('https://blocked.invalid/', 'blocked-verification') })
    await delay(500)
    assert.equal((await invoke('plugin:window|get_all_windows')).length, afterPopup.length, 'Cross-origin popup must be refused')
    console.log('Actual POS login opened in its isolated WebView2 profile; remote native access denied. No login or transaction submitted.')
    console.log('Same-origin display/document popup opened; cross-origin popup refused.')
  }
  await page.screenshot({
    path: path.resolve(root, '../.tmp/desktop-native-launcher.png'),
    fullPage: true,
  })
  await stop()
  page = await start()
  await page.getByLabel('Saved connection').selectOption(profiles[0].id)
  assert.equal(
    await page.getByLabel('Connection name').inputValue(),
    'Native verification',
  )
  console.log(
    'Native Windows checks passed: bundled UI, real IPC, SQLite save/reopen, URL policy and immutable site.',
  )
} finally {
  await stop()
}

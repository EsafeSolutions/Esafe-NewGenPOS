// Exercises the real Vue connection UI with a controlled native-command boundary.
// No live ERPNext account or business records are used.
import assert from 'node:assert/strict'
import { mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import { createServer } from 'vite'
const { chromium } = await import(
  process.env.PLAYWRIGHT_MODULE ||
    '../frontend/.label-test-tools/node_modules/playwright/index.mjs'
)
const root = path.dirname(fileURLToPath(import.meta.url))
const out = path.resolve(root, '../docs/screenshots/windows-app')
await mkdir(out, { recursive: true })
const server = await createServer({
  root,
  server: { host: '127.0.0.1', port: 1431, strictPort: true },
})
await server.listen()
const browser = await chromium.launch({
  executablePath:
    process.env.CHROME_PATH ||
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
  headless: true,
})
const page = await browser.newPage({ viewport: { width: 1440, height: 1100 } })
const errors = []
page.on('pageerror', (err) => errors.push(err.message))
await page.addInitScript(() => {
  const profiles = []
  window.fixture = { profiles, calls: [], fail: false, update: true }
  window.isTauri = true
  window.__TAURI_INTERNALS__ = {
    invoke: async (command, args) => {
      window.fixture.calls.push({ command, args })
      if (command === 'desktop_info')
        return { version: '0.1.0', updaterConfigured: true }
      if (command === 'list_connections')
        return JSON.parse(JSON.stringify(profiles))
      if (command === 'save_connection') {
        const profile = {
          id: 'fixture-shop',
          name: args.name.trim(),
          serverUrl: 'https://shop.example.com/',
        }
        profiles.splice(0, profiles.length, profile)
        return profile
      }
      if (command === 'test_connection') {
        if (window.fixture.fail)
          throw 'Site unavailable. You can still open a saved POS cache.'
        return { latencyMs: 42 }
      }
      if (command === 'open_pos') return null
      if (command === 'check_desktop_update')
        return window.fixture.update
          ? { version: '0.2.0', notes: 'Fixture release notes' }
          : null
      if (command === 'install_desktop_update')
        throw 'Close every POS, document and customer display window before updating.'
      throw new Error(`Unhandled command ${command}`)
    },
  }
})
try {
  await page.goto(`http://127.0.0.1:${server.httpServer.address().port}`, {
    waitUntil: 'networkidle',
  })
  await page.getByRole('heading', { name: 'Your POS, connected.' }).waitFor()
  assert.equal(
    await page
      .getByRole('button', { name: 'Open POS', exact: true })
      .isDisabled(),
    true,
  )
  await page.getByLabel('Connection name').fill('Main shop')
  await page
    .getByLabel('ERPNext site address')
    .fill('https://shop.example.com/pos')
  await page.getByRole('button', { name: 'Test connection' }).click()
  await page.getByText('EsafePOS assets found').waitFor()
  await page
    .getByRole('button', { name: 'Save connection', exact: true })
    .click()
  await page.getByText('Connection saved on this device.').waitFor()
  assert.equal(await page.getByLabel('ERPNext site address').isDisabled(), true)
  await page.screenshot({
    path: path.join(out, 'connection-desktop.png'),
    fullPage: true,
  })
  await page.getByRole('button', { name: 'Open POS', exact: true }).click()
  await page.getByText('Your POS window is open.', { exact: false }).waitFor()
  await page.evaluate(() => {
    window.fixture.fail = true
  })
  await page.getByRole('button', { name: 'Test connection' }).click()
  await page
    .getByRole('alert')
    .getByText('Site unavailable.', { exact: false })
    .waitFor()
  assert.equal(
    await page
      .getByRole('button', { name: 'Open POS', exact: true })
      .isEnabled(),
    true,
    'failed health probe must not block cached POS startup',
  )
  await page.getByRole('button', { name: 'Dismiss error' }).click()
  await page.getByRole('button', { name: 'How it works', exact: true }).click()
  await page
    .getByRole('heading', { name: 'How your Windows POS works' })
    .waitFor()
  await page.screenshot({
    path: path.join(out, 'architecture-desktop.png'),
    fullPage: true,
  })
  await page
    .locator('figure')
    .screenshot({ path: path.join(out, 'architecture-diagram.png') })
  await page.getByRole('button', { name: 'App updates', exact: true }).click()
  await page.getByRole('button', { name: 'Check for desktop updates' }).click()
  await page.getByRole('heading', { name: 'Version 0.2.0' }).waitFor()
  assert.equal(
    await page
      .getByRole('button', { name: 'Install and restart' })
      .isDisabled(),
    true,
  )
  await page.getByRole('checkbox').check()
  await page.getByRole('button', { name: 'Install and restart' }).click()
  await page
    .getByRole('alert')
    .getByText('Close every POS', { exact: false })
    .waitFor()
  await page.getByRole('button', { name: 'Dismiss error' }).click()
  await page.evaluate(() => {
    window.fixture.update = false
  })
  await page.getByRole('button', { name: 'Check for desktop updates' }).click()
  await page.getByText('This desktop version is up to date.').waitFor()
  await page.getByRole('button', { name: 'Connection', exact: true }).click()
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({
    path: path.join(out, 'connection-mobile.png'),
    fullPage: true,
  })
  assert.equal(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
    true,
    'mobile overflow',
  )
  await page.getByRole('button', { name: 'How it works', exact: true }).click()
  assert.equal(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
    true,
    'diagram mobile overflow',
  )
  const commands = await page.evaluate(() => window.fixture.calls)
  assert(
    commands.some(
      (call) => call.command === 'open_pos' && call.args.id === 'fixture-shop',
    ),
  )
  assert.deepEqual(errors, [])
  const preview = await browser.newPage()
  await preview.goto(`http://127.0.0.1:${server.httpServer.address().port}`)
  await preview.getByText('Browser preview.', { exact: false }).waitFor()
  assert.equal(
    await preview
      .getByRole('button', { name: 'Save connection', exact: true })
      .isDisabled(),
    true,
  )
  console.log(
    'Desktop UI checks passed: save, probe, cached-open recovery, updates, preview guard and responsive diagram.',
  )
} finally {
  await browser.close()
  await server.close()
}

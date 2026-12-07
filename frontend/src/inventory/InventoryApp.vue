<template>
  <div class="inventory-app">
    <header class="inventory-app-bar"><a href="/inventory-dashboard">ESAFE Inventory</a><button v-if="!installed" @click="install">Install app</button></header>
    <p v-if="help" class="inventory-install-help" role="status">{{ help }}</p>
    <InventoryDashboard />
    <footer><a href="/pos#/items?section=valuation">Open POS inventory module</a><a href="/dashboard">Sales dashboard</a></footer>
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import InventoryDashboard from '../components/InventoryDashboard.vue'
const help = ref('')
const installed = ref(window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true)
let prompt = null
function capture(event) { event.preventDefault(); prompt = event }
function onInstalled() { installed.value = true; prompt = null }
async function install() {
  if (prompt) {
    const event = prompt; prompt = null
    try { await event.prompt(); await event.userChoice } catch { help.value = 'Open your browser menu and choose Install app or Add to Home Screen.' }
  } else {
    help.value = /iPad|iPhone|iPod/.test(navigator.userAgent)
      ? 'In Safari, tap Share, then Add to Home Screen and Add.'
      : 'Open your browser menu and choose Install app or Add to Home Screen. A deployed site needs HTTPS and a supported browser.'
  }
}
onMounted(() => {
  window.addEventListener('beforeinstallprompt', capture)
  window.addEventListener('appinstalled', onInstalled)
  if ('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('/inventory-dashboard-sw.js', { scope: '/inventory-dashboard', updateViaCache: 'none' }).catch(() => {})
})
onUnmounted(() => { window.removeEventListener('beforeinstallprompt', capture); window.removeEventListener('appinstalled', onInstalled) })
</script>

<style>
:root { --text: #25334a; --text-muted: #68778d; --border: #dfe8eb; --card-bg: #fff; --surface-2: #f2f5f8; --brand: #13a795; --brand-dark: #087e79; --topbar-bg: #10254b; --red: #e0413f; --amber: #8a6100; font-family: Inter, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; background: #f0f2f5; color: var(--text); font-synthesis: none; }
body { margin: 0; } .inventory-app { max-width: 1600px; margin: auto; } .inventory-app-bar { min-height: 64px; padding: 12px 24px; background: var(--topbar-bg); color: #fff; display: flex; justify-content: space-between; align-items: center; gap: 16px; box-sizing: border-box; } .inventory-app-bar a { font-size: 20px; font-weight: 700; letter-spacing: -.5px; color: inherit; text-decoration: none; } .inventory-app-bar button { border: 0; border-radius: 6px; background: var(--brand-dark); color: white; font: inherit; font-weight: 600; min-height: 40px; padding: 9px 14px; cursor: pointer; } .inventory-app-bar button:hover { background: var(--brand); } .inventory-app-bar :focus-visible { outline: 3px solid #fff; outline-offset: 3px; } .inventory-install-help { margin: 16px 24px 0; padding: 14px; background: white; border: 1px solid var(--border); border-radius: 6px; line-height: 1.6; } .inventory-app footer { display: flex; gap: 16px; flex-wrap: wrap; padding: 12px 24px calc(24px + env(safe-area-inset-bottom)); font-size: 12px; } .inventory-app footer a { color: var(--brand-dark); } @media(max-width:500px) { .inventory-app-bar { padding: 12px 16px; } .inventory-app-bar a { font-size: 18px; } }
</style>

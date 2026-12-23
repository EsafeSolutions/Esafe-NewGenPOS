<template>
  <div class="inventory-app">
    <header class="inventory-app-bar">
      <button ref="menuButton" class="inventory-menu-button" aria-label="Open inventory menu" :aria-expanded="menuOpen" @click="openMenu"><Icon name="menu" :size="22" /></button>
      <a href="/inventory-dashboard">ESAFE <strong>Inventory</strong></a>
      <button v-if="!installed" class="inventory-install" @click="install"><Icon name="download" /><span>Install app</span></button>
      <span v-else class="inventory-installed"><Icon name="check" /> Installed</span>
    </header>
    <p v-if="help" class="inventory-install-help" role="status">{{ help }}<button aria-label="Dismiss install help" @click="help=''">×</button></p>
    <main ref="main" tabindex="-1">
      <InventoryItems v-if="section === 'items'" />
      <InventoryWarehouses v-else-if="section === 'warehouses'" />
      <InventoryTools v-else-if="section === 'tools'" />
      <InventoryDashboard v-else />
    </main>
    <nav class="inventory-navigation" aria-label="Inventory tools">
      <button v-for="tab in tabs" :key="tab.id" :aria-current="section === tab.id ? 'page' : undefined" @click="navigate(tab.id)"><Icon :name="tab.icon" :size="21" /><span>{{ tab.label }}</span></button>
    </nav>
    <dialog ref="menu" class="inventory-menu" aria-labelledby="inventory-menu-title" @close="menuOpen=false">
      <header><div><h2 id="inventory-menu-title">Inventory</h2><p>{{ storeHost }}</p></div><button aria-label="Close inventory menu" @click="menu.close()"><Icon name="close" /></button></header>
      <nav aria-label="App menu"><button v-for="tab in tabs" :key="tab.id" :aria-current="section === tab.id ? 'page' : undefined" @click="navigate(tab.id)"><Icon :name="tab.icon" />{{ tab.label }}</button></nav>
      <AppThemePicker /><section><h3>On your phone</h3><p>Install this store’s Inventory app for a dedicated home screen shortcut. Current prices and stock changes need an internet connection.</p><button v-if="!installed" @click="menu.close();install()"><Icon name="download" />Install app</button><p v-else>Installed on this device.</p></section>
      <section><h3>Other workspaces</h3><a href="/dashboard">Sales dashboard</a><a href="/pos#/settings?section=apps">Settings Apps</a><a href="/pos#/items?section=inventory">POS stock tools</a><a href="/login?redirect-to=/inventory-dashboard">Sign in / renew session</a></section>
    </dialog>
  </div>
</template>

<script setup>
import { defineAsyncComponent, nextTick, onMounted, onUnmounted, ref } from 'vue'
import AppThemePicker from '../components/AppThemePicker.vue'
import Icon from '../components/Icon.vue'
const InventoryTools=defineAsyncComponent(()=>import('./InventoryTools.vue'))
import InventoryItems from './InventoryItems.vue'
import InventoryWarehouses from './InventoryWarehouses.vue'
import InventoryDashboard from '../components/InventoryDashboard.vue'
const tabs=[{id:'items',label:'Items',icon:'barcode'},{id:'warehouses',label:'Warehouses',icon:'warehouse'},{id:'valuation',label:'Valuation',icon:'chart'},{id:'tools',label:'Tools',icon:'settings'}]
const validSection=()=>tabs.some(tab=>tab.id===window.location.hash.slice(1))?window.location.hash.slice(1):'items'
const section=ref(validSection()),help=ref(''),menu=ref(null),menuOpen=ref(false),main=ref(null),menuButton=ref(null)
const storeHost=window.location.host
const media=window.matchMedia('(display-mode: standalone)')
const installed=ref(media.matches || navigator.standalone===true)
let prompt=null
function openMenu(){menuOpen.value=true;menu.value.showModal()}
async function navigate(id){section.value=id;history.replaceState(null,'','#'+id);menu.value?.close();await nextTick();main.value?.focus();window.scrollTo({top:0,behavior:'instant'})}
function hashChange(){section.value=validSection()}
function capture(event){event.preventDefault();prompt=event}
function onInstalled(){installed.value=true;prompt=null;help.value='Inventory is installed. Open it from your home screen.'}
function displayChange(){installed.value=media.matches || navigator.standalone===true}
async function install(){
  if(prompt){const event=prompt;prompt=null;try{await event.prompt();const choice=await event.userChoice;if(choice.outcome==='accepted')help.value='Installation requested. Look for Inventory on your home screen.';else help.value='You can install Inventory later from this menu.'}catch{help.value='Open your browser menu and choose Install app or Add to Home Screen.'}}
  else help.value=/iPad|iPhone|iPod/.test(navigator.userAgent)?'In Safari, tap Share, then Add to Home Screen and Add. Install from your store’s HTTPS address.':'On Android, open Chrome’s menu and tap Install app or Add to Home Screen. On desktop, use your browser’s install icon. Install from your store’s HTTPS address.'
}
onMounted(()=>{
  window.addEventListener('beforeinstallprompt',capture);window.addEventListener('appinstalled',onInstalled);window.addEventListener('hashchange',hashChange);media.addEventListener?.('change',displayChange)
  if('serviceWorker' in navigator && window.isSecureContext)navigator.serviceWorker.register('/inventory-dashboard-sw.js',{scope:'/inventory-dashboard',updateViaCache:'none'}).catch(()=>{})
})
onUnmounted(()=>{window.removeEventListener('beforeinstallprompt',capture);window.removeEventListener('appinstalled',onInstalled);window.removeEventListener('hashchange',hashChange);media.removeEventListener?.('change',displayChange)})
</script>

<style>
:root{font-family:Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:var(--page-bg);color:var(--text);font-synthesis:none}*{box-sizing:border-box}body{margin:0}.inventory-app{max-width:1600px;margin:auto;padding-bottom:96px}.inventory-app-bar{position:sticky;top:0;z-index:20;min-height:64px;padding:10px 24px;background:var(--glass-surface);color:var(--text);display:flex;align-items:center;gap:16px;box-shadow:0 2px 12px #172d2110}.inventory-app-bar>a{font-size:18px;color:inherit;text-decoration:none;flex:1;letter-spacing:-.4px}.inventory-app-bar strong{font-weight:500;opacity:.9}.inventory-app button{font:inherit;cursor:pointer}.inventory-app-bar button{min-height:44px;border:1px solid #ffffff55;background:var(--surface-2);color:var(--text);border-radius:12px;padding:10px 12px;display:flex;align-items:center;justify-content:center;gap:8px}.inventory-installed{font-size:12px;display:flex;align-items:center;gap:6px}.inventory-app :focus-visible{outline:3px solid var(--brand);outline-offset:3px}.inventory-app-bar :focus-visible{outline-color:var(--on-brand)}.inventory-app main:focus{outline:none}.inventory-navigation{position:fixed;bottom:16px;left:50%;transform:translateX(-50%);z-index:25;display:flex;gap:6px;width:min(460px,calc(100% - 24px));padding:8px;background:var(--glass-surface);backdrop-filter:blur(16px);border:1px solid var(--border);border-radius:22px;box-shadow:0 8px 32px #153d2520}.inventory-navigation button{flex:1;display:flex;gap:6px;flex-direction:column;align-items:center;justify-content:center;min-height:58px;border:0;border-radius:15px;color:var(--text-muted);background:transparent;font-size:12px;font-weight:600}.inventory-navigation button[aria-current=page]{background:var(--brand);color:var(--on-brand)}.inventory-navigation button:focus-visible{outline-offset:0}.inventory-install-help{margin:16px 24px 0;padding:16px;background:var(--card-bg);border:1px solid var(--border);border-radius:12px;line-height:1.6;display:flex;gap:16px;align-items:start}.inventory-install-help button{margin-left:auto;border:0;background:transparent;color:var(--text);font-size:24px;min-width:36px;min-height:36px}.inventory-menu{position:fixed;inset:0 0 0 auto;margin:0;width:min(380px,100vw);max-width:100vw;height:100dvh;max-height:100dvh;border:0;border-left:1px solid var(--border);padding:24px;background:var(--card-bg);color:var(--text);overflow:auto}.inventory-menu[open]{animation:inventory-menu-enter 220ms ease-out}.inventory-menu::backdrop{background:#122d2388;backdrop-filter:blur(3px)}.inventory-menu header{display:flex;justify-content:space-between;align-items:start;gap:12px}.inventory-menu h2{margin:0;font-size:24px}.inventory-menu p{color:var(--text-muted);font-size:13px;line-height:1.7;overflow-wrap:anywhere}.inventory-menu button{display:flex;align-items:center;gap:12px;min-height:48px;padding:12px;border:1px solid var(--border);border-radius:12px;background:var(--card-bg);color:var(--text);font:inherit}.inventory-menu nav{display:grid;gap:8px;margin:20px 0}.inventory-menu nav button[aria-current=page]{background:var(--surface-2);color:var(--brand-dark);border-color:var(--brand)}.inventory-menu section{padding:18px 0;border-top:1px solid var(--border)}.inventory-menu h3{font-size:14px;margin:0 0 10px}.inventory-menu a{display:block;padding:12px 0;color:var(--brand-dark);font-size:14px;min-height:44px}.inventory-menu header>button{min-width:44px;justify-content:center}@keyframes inventory-menu-enter{from{transform:translateX(100%);opacity:.5}to{transform:translateX(0);opacity:1}}@media(prefers-reduced-motion:reduce){.inventory-menu[open]{animation:none}}@media(max-width:600px){.inventory-app-bar{padding:10px 16px;gap:10px}.inventory-app-bar>a{font-size:17px}.inventory-app-bar .inventory-install{font-size:12px;padding:10px}.inventory-navigation{bottom:0;width:100%;border-radius:20px 20px 0 0;padding:8px 12px calc(8px + env(safe-area-inset-bottom))}.inventory-app{padding-bottom:calc(94px + env(safe-area-inset-bottom))}.inventory-install-help{margin:12px 16px 0}.inventory-installed{font-size:11px}}
</style>

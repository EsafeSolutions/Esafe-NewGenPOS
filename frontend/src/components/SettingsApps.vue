<template>
  <section class="settings-apps">
    <header><h2>Apps</h2><p>Open your store tools in their own workspace.</p></header>
    <div class="apps-directory">
      <article v-for="app in apps" :key="app.name" class="card app-entry">
        <div class="app-icon"><Icon :name="app.icon" :size="30" /></div><h3>{{ app.name }}</h3><p>{{ app.description }}</p>
        <a v-if="app.url" class="btn btn-outline" :href="app.url" target="_blank" rel="noopener">Open app</a>
        <button v-else class="btn btn-outline" @click="app.open">{{ app.name === 'Terminal Manager' ? 'Manage terminals' : 'Open display' }}</button>
      </article>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <section v-if="route.query.app === 'terminals'" class="app-management"><button class="btn btn-outline" @click="router.replace({path:'/settings',query:{section:'apps'}})">Back to apps</button><TerminalManagerView /></section>
    <router-link to="/settings?section=features">Customer display and dashboard availability settings</router-link>
  </section>
</template>
<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from './Icon.vue'
import TerminalManagerView from '../views/TerminalManagerView.vue'
import { openDisplayWindow } from '../customerDisplay'
const route = useRoute(), router = useRouter(), error = ref('')
const apps = [
  {name:'Dashboard',icon:'chart',description:'Sales, buying, stock and item checks. Access follows your account.',url:'/dashboard'},
  {name:'Inventory',icon:'package',description:'Find items with images, check costs and selling prices, and manage warehouse quantities and availability.',url:'/inventory-dashboard'},
  {name:'Customer Display',icon:'customer-screen',description:'Open this terminal’s customer screen with live cart and payment details.',open:async()=>{error.value='';try {await openDisplayWindow()}catch(e){error.value=e.message}}},
  {name:'Terminal Manager',icon:'terminal',description:'Manage connected terminals, outlet assignment and server health.',open:()=>router.replace({path:'/settings',query:{section:'apps',app:'terminals'}})},
]
</script>
<style scoped>
.app-icon{width:58px;height:58px;display:flex;align-items:center;justify-content:center;border:1px solid var(--border);border-radius:16px;background:var(--surface-2);color:var(--brand-dark)}.settings-apps{padding:20px;max-width:1200px}.settings-apps h2{margin:0}.settings-apps p{color:var(--text-muted);line-height:1.6}.apps-directory{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin:20px 0}.app-entry{padding:20px;display:flex;align-items:start;flex-direction:column}.app-entry>.icon{color:var(--brand-dark);width:28px;height:28px}.app-entry h3{margin:12px 0 0}.app-entry p{flex:1}.app-management{margin:24px 0}.app-entry .btn{min-height:44px}@media(max-width:620px){.apps-directory{grid-template-columns:1fr}.settings-apps{padding:12px}}
</style>

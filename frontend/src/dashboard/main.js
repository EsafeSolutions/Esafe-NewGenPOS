import '../theme'
import '../app-theme.css'
import { createApp } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import Dashboard from './Dashboard.vue'
const router = createRouter({ history: createWebHashHistory(), routes: [{ path: '/:section?/:insight?', component: { render: () => null } }] })
createApp(Dashboard).use(router).mount('#app')

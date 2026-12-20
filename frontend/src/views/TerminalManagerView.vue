<template>
  <section v-if="session.permissions.settings" class="terminal-manager">
    <header><div><h1>{{ t('Terminal Manager') }}</h1><p>{{ t('Review your tills and their last reported condition.') }}</p></div><button class="btn btn-outline" :disabled="busy || session.offline" @click="refresh">{{ t('Refresh terminals') }}</button></header>
    <div class="terminal-scope"><label>{{ t('Outlet') }}<select v-model="profile" :disabled="busy" @change="refresh"><option v-for="outlet in outlets" :key="outlet" :value="outlet">{{ outlet }}</option></select></label><span>{{ t('Reports arrive about once a minute from active tills. Older reports are not live status.') }}</span></div>
    <p v-if="session.offline" class="terminal-note" role="status">{{ t('Server connection unavailable. Remote terminal status cannot refresh. Local printing can continue.') }}</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <section class="server-health" :aria-label="t('ERP server health')">
      <h2>{{ t('ERP server health and usage') }}</h2>
      <p v-if="serverError" class="error" role="alert">{{ serverError }}</p>
      <dl v-if="server"><div><dt>{{ t('API round trip') }}</dt><dd>{{ server.roundtrip_ms }} ms</dd></div><div><dt>{{ t('Database response') }}</dt><dd>{{ server.database_ms }} ms</dd></div><div><dt>{{ t('Site database size') }}</dt><dd>{{ bytes(server.database_bytes) }}</dd></div><div><dt>{{ t('Host load (1 / 5 / 15 min)') }}</dt><dd>{{ server.load_average ? server.load_average.map(n => Number(n).toFixed(2)).join(' / ') : t('Unavailable') }}</dd></div><div><dt>{{ t('Host memory used') }}</dt><dd>{{ server.memory ? server.memory.percent + '%' : t('Unavailable') }}</dd></div><div><dt>{{ t('This worker memory') }}</dt><dd>{{ bytes(server.memory?.process_rss) }}</dd></div><div><dt>{{ t('This worker CPU time') }}</dt><dd>{{ server.process_cpu_seconds }} s</dd></div></dl>
      <p>{{ t('Host metrics may be shared with other sites. Worker CPU time is not Frappe Cloud billed compute. Cloud plan quota and remaining compute are unavailable without a hosting-provider connection.') }}</p>
      <small v-if="server">{{ t('Measured') }}: {{ new Date(server.checked_at).toLocaleString() }} · Frappe {{ server.frappe_version }}</small>
    </section>
    <div class="terminal-table"><table><thead><tr><th>{{ t('Terminal') }}</th><th>{{ t('Report') }}</th><th>{{ t('Print Manager') }}</th><th>{{ t('Sales to sync') }}</th><th>{{ t('Needs attention') }}</th><th>{{ t('Last seen / user') }}</th><th>{{ t('Version') }}</th></tr></thead><tbody>
      <tr v-for="row in rows" :key="row.device_id"><td><form @submit.prevent="rename(row)"><input v-model="row.label" :aria-label="t('Terminal name')" maxlength="100" :disabled="busy || session.offline" /><button class="btn btn-outline btn-sm" :disabled="busy || session.offline || !row.label.trim()">{{ t('Save name') }}</button></form><button class="btn btn-outline btn-sm terminal-control" @click="selectTerminal(row)">{{ t('Manage terminal') }}</button><small>{{ row.device_id }}{{ row.device_id === deviceSettingsState.deviceId ? ' · ' + t('This terminal') : '' }}</small></td><td><span class="terminal-state" :class="{stale: stale(row)}">{{ stale(row) ? t('Status outdated') : t('Recently reported') }}</span><small v-if="row.health.locked">{{ t('Till locked') }}</small></td><td>{{ row.health.printer ? t(row.health.printer) : t('Not reported') }}</td><td>{{ row.health.queued ?? '—' }}</td><td>{{ row.health.refused ?? '—' }}</td><td>{{ row.health.seen_at ? new Date(row.health.seen_at).toLocaleString() : t('No report yet') }}<small>{{ row.health.user || '—' }}</small></td><td>{{ row.health.version || '—' }}</td></tr>
    </tbody></table></div>
    <p v-if="!rows.length && !busy" class="terminal-note">{{ t('No terminals reported for this outlet yet. Open each till with the updated POS to register its status.') }}</p>
    <button v-if="nextStart !== null" class="btn btn-outline" :disabled="busy || session.offline" @click="refresh(true)">{{ t('More terminals') }}</button>
    <section v-if="selected" class="remote-panel" :aria-label="t('Remote terminal controls')">
      <header><h2>{{ selected.label }}</h2><button class="btn btn-outline" @click="selected = null">{{ t('Close controls') }}</button></header>
      <p>{{ t('Commands wait for an idle till and its next report, expire after ten minutes and never discard a basket or repeat a print job. Restart POS reloads the POS application; it does not reboot Windows.') }}</p>
      <p v-if="selected.health.remote_protocol !== 1">{{ t('Update this terminal to a version supporting remote controls first.') }}</p>
      <div class="remote-actions"><button v-for="action in actions" :key="action.key" class="btn btn-outline" :disabled="busy || session.offline || selected.health.remote_protocol !== 1" @click="prepareCommand(action.key)">{{ t(action.label) }}</button></div>
      <form class="remote-printers" @submit.prevent="prepareCommand('configure_printers')"><h3>{{ t('Remote printer assignments') }}</h3><p>{{ t('Only printers already approved on this terminal can be assigned. A changed receipt printer disables its old drawer policy and calibration until local setup is reviewed.') }}</p><div class="printer-fields"><label v-for="role in roles" :key="role">{{ t(role) }}<select v-model="configuration[role]" :aria-label="t('Printer assignment: {role}', {role})" :disabled="busy"><option value="">{{ t('Keep current assignment') }}</option><option v-for="printer in approvedPrinters" :key="printer.id" :value="printer.id">{{ printer.name || printer.id }}</option></select></label><label>{{ t('Receipt orientation') }}<select v-model="configuration.orientation"><option value="">{{ t('Keep current') }}</option><option value="portrait">{{ t('Portrait') }}</option><option value="landscape">{{ t('Landscape') }}</option></select></label><label>{{ t('Receipt duplex') }}<select v-model="configuration.duplex"><option value="">{{ t('Keep current') }}</option><option value="none">{{ t('None') }}</option><option value="long-edge">{{ t('Long edge') }}</option><option value="short-edge">{{ t('Short edge') }}</option></select></label></div><button class="btn btn-outline" :disabled="busy || session.offline || selected.health.remote_protocol !== 1 || !hasConfiguration">{{ t('Review printer changes') }}</button></form>
      <div v-if="pendingAction" class="command-review" role="group" :aria-label="t('Confirm remote action')"><strong>{{ t('Send {action} to {terminal}?', {action: actionLabel(pendingAction), terminal:selected.label}) }}</strong><p v-if="pendingAction === 'configure_printers'">{{ configurationSummary }}</p><button class="btn btn-primary" :disabled="busy || session.offline" @click="sendCommand">{{ t('Send remote command') }}</button><button class="btn btn-outline" :disabled="busy" @click="pendingAction = ''">{{ t('Cancel') }}</button></div>
      <p v-if="commandNotice" role="status">{{ commandNotice }}</p>
      <h3>{{ t('Command history') }}</h3><ol class="command-history"><li v-for="command in selected.commands || []" :key="command.id"><strong>{{ actionLabel(command.action) }}</strong> · {{ t(command.status) }}<small>{{ command.requested_by }} · {{ new Date(command.created_at).toLocaleString() }}</small><p v-if="command.result">{{ command.result }}</p><button v-if="command.status === 'queued'" class="btn btn-outline btn-sm" :disabled="busy || session.offline" @click="cancelCommand(command)">{{ t('Cancel queued command') }}</button></li></ol>
      <p>{{ t('Full desktop takeover and Windows/service restarts require a separate native management agent. New printer grants must be approved on the target machine.') }}</p>
    </section>
    <aside><h2>{{ t('This terminal') }}</h2><p>{{ t('Native manager') }}: <strong>{{ t(printManager.state.connection) }}</strong> · {{ t('Sales to sync') }}: {{ session.queuedCount }} · {{ t('Needs attention') }}: {{ session.refusedCount }}</p><router-link class="btn btn-outline" to="/printing">{{ t('Printer and drawer setup') }}</router-link><router-link class="btn btn-outline" :to="{path:'/settings',query:{section:'system'}}">{{ t('Device settings and recovery') }}</router-link><p>{{ t('Remote reports cannot prove physical paper output or drawer opening. Terminal names do not change printer approvals, permissions or pending sales.') }}</p></aside>
  </section>
  <p v-else class="terminal-note" role="alert">{{ t('Only a POS settings administrator can open Terminal Manager.') }}</p>
</template>
<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { useSessionStore } from '../stores/session'
import { call } from '../api'
import { t } from '../i18n'
import { deviceSettingsState } from '../deviceSettings'
import { printManager } from '../printing/index.js'
const session = useSessionStore(), profile = ref(session.posProfile), rows = ref([]), busy = ref(false), error = ref(''), nextStart = ref(null), now = ref(Date.now())
const outlets = computed(() => [...new Set([session.posProfile, ...(session.availableProfiles || [])].filter(Boolean))])
const stale = row => !row.health.seen_at || now.value - new Date(row.health.seen_at).getTime() > 150000
const server = ref(null), serverError = ref(''), selected = ref(null), pendingAction = ref(''), commandNotice = ref('')
const commandRequestId = ref('')
const roles = ['receipt', 'labels', 'document', 'report']
const emptyConfiguration = () => ({receipt:'',labels:'',document:'',report:'',orientation:'',duplex:''})
const configuration = ref(emptyConfiguration())
const actions = [{key:'restart_pos',label:'Restart POS'},{key:'lock_pos',label:'Lock till'},{key:'sync_sales',label:'Sync saved sales'},{key:'reconnect_printer',label:'Reconnect Print Manager'},{key:'refresh_printers',label:'Refresh remote printers'}]
const actionLabel = key => t(actions.find(action => action.key === key)?.label || 'Configure printers')
const approvedPrinters = computed(() => (selected.value?.health.printers || []).filter(printer => printer.approved))
const hasConfiguration = computed(() => Object.values(configuration.value).some(Boolean))
const configurationSummary = computed(() => Object.entries(configuration.value).filter(([,value])=>value).map(([key,value]) => `${t(key)}: ${approvedPrinters.value.find(printer=>printer.id===value)?.name || value}`).join(' · '))
const bytes = value => value == null ? t('Unavailable') : (Number(value) / 1048576).toFixed(1) + ' MB'
function selectTerminal(row) { selected.value = row; configuration.value = emptyConfiguration(); pendingAction.value = ''; commandNotice.value = '' }
function prepareCommand(action) { pendingAction.value = action; commandRequestId.value = crypto.randomUUID(); commandNotice.value = '' }
async function serverStatus() {
  const started = performance.now()
  try { const result = await call('esafepos.api.terminal_management.server_status', {pos_profile:profile.value}, {progress:false,timeout:4000}); server.value = {...result,roundtrip_ms:Math.round(performance.now()-started)}; serverError.value = '' }
  catch (e) { server.value = null; serverError.value = e.message }
}
async function refresh(more = false) {
  if (!session.permissions.settings || session.offline || busy.value) return
  busy.value = true; error.value = ''
  try {
    const [result] = await Promise.all([call('esafepos.api.device_settings.list_terminals', { pos_profile: profile.value, start: more === true ? nextStart.value : 0 }, { progress: false, timeout: 4000 }), more === true ? Promise.resolve() : serverStatus()])
    rows.value = more === true ? [...rows.value, ...result.terminals] : result.terminals
    if (selected.value) { selected.value = rows.value.find(row => row.device_id === selected.value.device_id) || null; pendingAction.value = '' }
    nextStart.value = result.next_start; now.value = Date.now()
  } catch (e) { error.value = e.message }
  finally { busy.value = false }
}
async function sendCommand() {
  if (busy.value || session.offline || !session.permissions.settings || !selected.value || !pendingAction.value) return
  const action = pendingAction.value, row = selected.value
  const payload = Object.fromEntries(roles.filter(role=>configuration.value[role]).map(role=>[role,configuration.value[role]]))
  const options = Object.fromEntries(['orientation','duplex'].filter(key=>configuration.value[key]).map(key=>[key,configuration.value[key]]))
  if (Object.keys(options).length) payload.options = {receipt:options}
  busy.value = true; error.value = ''
  try { await call('esafepos.api.terminal_management.request_command',{pos_profile:profile.value,device_id:row.device_id,action,request_id:commandRequestId.value,configuration:action==='configure_printers'?payload:null},{progress:false,timeout:4000}); commandNotice.value=t('Command queued. Refresh to review its acknowledgement.'); pendingAction.value=''; busy.value=false; await refresh() }
  catch (e) { error.value=e.message }
  finally { busy.value=false }
}
async function cancelCommand(command) {
  if (busy.value || session.offline || !session.permissions.settings) return
  busy.value=true; error.value=''
  try { await call('esafepos.api.terminal_management.cancel_command',{pos_profile:profile.value,device_id:selected.value.device_id,command_id:command.id},{progress:false}); busy.value=false; await refresh() }
  catch(e) { error.value=e.message }
  finally { busy.value=false }
}
async function rename(row) {
  if (busy.value || !session.permissions.settings || session.offline) return
  busy.value = true; error.value = ''
  try { await call('esafepos.api.device_settings.rename_terminal', { pos_profile: profile.value, device_id: row.device_id, label: row.label }, { progress: false }); if (row.device_id === deviceSettingsState.deviceId) deviceSettingsState.label = row.label.trim() }
  catch (e) { error.value = e.message }
  finally { busy.value = false }
}
const timer = setInterval(() => { now.value = Date.now() }, 30000)
onMounted(() => refresh())
onBeforeUnmount(() => clearInterval(timer))
</script>
<style scoped>
.terminal-manager{flex:1;min-width:0;width:100%;box-sizing:border-box;overflow:auto;padding:24px;max-width:1500px;margin:auto}.terminal-manager header{display:flex;align-items:center;justify-content:space-between;gap:20px}.terminal-manager h1{font-size:26px;margin:0}.terminal-manager p{color:var(--text-muted);line-height:1.6}.terminal-scope{display:flex;gap:24px;align-items:end;padding:20px 0}.terminal-scope label{display:grid;gap:8px;min-width:200px}.terminal-scope span{font-size:13px;color:var(--text-muted);max-width:540px}.terminal-manager input,.terminal-manager select{padding:9px;border:1px solid var(--border);background:var(--input-bg);color:var(--text);border-radius:var(--radius);font:inherit;max-width:100%;box-sizing:border-box}.terminal-table{overflow:auto;border:1px solid var(--border);border-radius:var(--radius);background:var(--card-bg);box-shadow:var(--shadow-sm)}table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:16px;text-align:start;border-bottom:1px solid var(--border);vertical-align:top}th{background:var(--surface-2);white-space:nowrap}td:first-child{min-width:225px}form{display:flex;gap:6px}input{width:150px}small{display:block;color:var(--text-muted);margin-top:8px;font-size:11px}.terminal-state{white-space:nowrap;color:var(--brand);font-weight:600}.terminal-state.stale{color:var(--text-muted)}aside{margin-top:24px;border-top:1px solid var(--border);padding-top:16px}aside h2{font-size:18px}aside .btn{margin:4px 10px 4px 0}.terminal-note{padding:16px;background:var(--surface-2);border-radius:var(--radius)}@media(max-width:600px){.terminal-manager{padding:16px}.terminal-manager header,.terminal-scope{align-items:stretch;flex-direction:column}.terminal-manager h1{font-size:22px}}
.server-health,.remote-panel{margin:20px 0;padding:20px;border:1px solid var(--border);border-radius:var(--radius);background:var(--card-bg)}.server-health h2,.remote-panel h2{font-size:18px;margin:0 0 12px}.server-health dl{display:flex;flex-wrap:wrap;gap:18px 28px;margin:16px 0}.server-health dt{font-size:12px;color:var(--text-muted)}.server-health dd{font-size:17px;font-weight:600;margin:6px 0 0}.server-health p,.remote-panel p{font-size:12px}.terminal-control{margin-top:9px}.remote-actions{display:flex;flex-wrap:wrap;gap:8px}.remote-printers{display:block;border-top:1px solid var(--border);padding-top:16px;margin-top:20px}.remote-panel h3{font-size:14px}.printer-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:14px 0}.printer-fields label{display:grid;gap:7px;min-width:0}.command-review{padding:16px;margin-top:16px;background:var(--surface-2);border-radius:var(--radius)}.command-review .btn{margin:10px 8px 0 0}.command-history{padding-inline-start:20px}.command-history li{padding:10px 0;border-bottom:1px solid var(--border);font-size:13px}@media(max-width:600px){.server-health,.remote-panel{padding:14px}.server-health dl{display:grid;grid-template-columns:1fr 1fr;gap:16px}.server-health dd{font-size:14px;overflow-wrap:anywhere}.printer-fields{grid-template-columns:1fr}.remote-panel header{gap:12px}}
</style>

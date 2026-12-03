<template>
  <div class="tasks-page">
    <header class="tasks-heading"><div><h1>{{ t('Tasks & reminders') }}</h1><p class="muted">{{ t('Manage customer follow-ups, employee work, and cheque dates.') }}</p></div><button class="btn btn-primary" :disabled="session.offline || !tasks.data" @click="create">{{ t('Add task') }}</button></header>
    <p v-if="tasks.error" role="alert" class="card tasks-notice">{{ tasks.error }} <button class="btn" @click="refresh">{{ t('Retry') }}</button></p>
    <p v-if="session.offline" role="status">{{ t('Offline. Reconnect to refresh or change tasks. Displayed reminders may be out of date.') }}</p>
    <div class="tasks-toolbar">
      <label>{{ t('Show') }}<select v-model="filter" :aria-label="t('Show')"><option value="active">{{ t('Active tasks') }}</option><option value="today">{{ t('Due today / overdue') }}</option><option value="manual">{{ t('Manual tasks') }}</option><option value="automatic">{{ t('Automatic reminders') }}</option><option value="closed">{{ t('Completed / cancelled') }}</option></select></label>
      <label>{{ t('Search') }}<input v-model="search" type="search" :placeholder="t('Task, customer, or employee')" /></label>
      <button class="btn" :disabled="tasks.busy || session.offline" @click="refresh">{{ t(tasks.busy ? 'Refreshing…' : 'Refresh') }}</button>
      <label class="tasks-check"><input v-model="sound" type="checkbox" @change="saveSound" />{{ t('Alarm sound') }}</label>
      <button class="btn" @click="notifications">{{ t('Browser notifications') }}</button>
    </div>
    <p class="muted small">{{ t('Times use the site timezone:') }} {{ tasks.data?.timezone || '—' }}. {{ t('Alarms work while POS is open. Sound may require browser permission. Automatic cheques alert one day before at 09:00; invoices on their due date at 09:00.') }}</p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <p v-if="tasks.data?.truncated" role="status">{{ t('Showing up to 500 active tasks, 100 recently closed tasks, and 500 automatic reminders. Older records may be omitted.') }}</p>
    <div class="tasks-list" :aria-busy="tasks.busy">
      <article v-for="row in visible" :key="row.id" class="task-row" :class="{ overdue: row.due_date < tasks.data?.today }">
        <div class="task-date"><strong>{{ row.due_date }}</strong><span>{{ row.priority || row.source }}</span></div>
        <div class="task-copy"><h2>{{ row.title }}</h2><p v-if="row.customer">{{ t('Customer') }}: {{ row.customer }}</p><p v-if="row.employee">{{ t('Assigned employee') }}: {{ row.employee }} <span v-if="!row.assigned_user">({{ t('No linked login; creator tracks this task') }})</span></p><p v-if="row.notes" class="task-notes">{{ row.notes }}</p><small class="muted">{{ t('Reminder') }}: {{ row.remind_at }} <span v-if="row.source_status"> · {{ t(row.source_status) }}</span><span v-if="row.amount"> · {{ money(row.amount, row.currency) }}</span></small></div>
        <div class="task-actions" v-if="row.source === 'Manual'"><span>{{ t(row.status) }}</span><button class="btn" :disabled="session.offline || saving" @click="edit(row)">{{ t('Open task') }}</button><button v-if="!['Completed','Cancelled'].includes(row.status)" class="btn" :disabled="session.offline || saving" @click="complete(row)">{{ t('Complete') }}</button></div>
        <router-link v-else class="btn" :to="{path:'/b2b', query:{tab:row.source === 'Cheque' ? 'cheques' : 'invoices'}}">{{ t('Review in B2B') }}</router-link>
      </article>
      <p v-if="!visible.length && !tasks.busy" class="tasks-empty">{{ t('No matching tasks. Add a task or check another filter. Cheques and unpaid B2B invoices appear automatically within seven days of their due date.') }}</p>
    </div>
    <dialog ref="dialog" class="task-dialog" @cancel="cancelDialog" @close="form = null">
      <form v-if="form" @submit.prevent="save">
        <header class="tasks-heading"><h2>{{ t(form.name ? 'Task details' : 'Add task') }}</h2><button class="btn" type="button" :disabled="saving" @click="close">{{ t('Close') }}</button></header>
        <p v-if="formError" role="alert">{{ formError }}</p>
        <label>{{ t('Task') }}<input v-model="form.title" maxlength="140" required :disabled="!canEdit" /></label>
        <div class="tasks-form-grid"><label>{{ t('Due date') }}<input v-model="form.due_date" type="date" required :disabled="!canEdit" /></label><label>{{ t('Reminder time (site time)') }}<input v-model="form.remind_at" type="datetime-local" required :disabled="!canEdit" /></label></div>
        <div class="tasks-form-grid"><label>{{ t('Priority') }}<select v-model="form.priority" :aria-label="t('Priority')" :disabled="!canEdit"><option v-for="item in ['Low','Normal','High','Urgent']" :key="item">{{ item }}</option></select></label><label>{{ t('Status') }}<select v-model="form.status" :aria-label="t('Status')"><option v-for="item in ['Open','In progress','Completed','Cancelled']" :key="item">{{ item }}</option></select></label></div>
        <label>{{ t('Customer (optional)') }}<input v-model="customerSearch" :placeholder="t('Search customers')" :disabled="!canEdit" @input="find('Customer')" /><select v-model="form.customer" :aria-label="t('Selected customer')" :disabled="!canEdit"><option value="">{{ t('No customer') }}</option><option v-if="form.customer && !customers.some(r => r.name === form.customer)" :value="form.customer">{{ form.customer }}</option><option v-for="row in customers" :key="row.name" :value="row.name">{{ row.label }} ({{ row.name }})</option></select></label>
        <label>{{ t('Assign to employee (optional)') }}<input v-model="employeeSearch" :placeholder="t('Search employees')" :disabled="!canEdit" @input="find('Employee')" /><select v-model="form.employee" :aria-label="t('Assigned employee')" :disabled="!canEdit"><option value="">{{ t('Unassigned') }}</option><option v-if="form.employee && !employees.some(r => r.name === form.employee)" :value="form.employee">{{ form.employee }}</option><option v-for="row in employees" :key="row.name" :value="row.name">{{ row.label }} ({{ row.name }})</option></select></label>
        <p class="muted small">{{ t('Employee search requires Employee read permission. A linked user with outlet access receives the task in POS. Customers are linked for follow-up; no message is sent to them.') }}</p>
        <label>{{ t('Notes') }}<textarea v-model="form.notes" maxlength="4000" rows="3" :disabled="!canEdit"></textarea></label>
        <button class="btn btn-primary" :disabled="saving || session.offline">{{ t(saving ? 'Saving…' : 'Save task') }}</button>
      </form>
    </dialog>
  </div>
</template>

<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { useSessionStore } from '../stores/session'
import { useTasksStore } from '../stores/tasks'
import { call } from '../api'
import { t } from '../i18n'
import { money } from '../format'
const session = useSessionStore()
const tasks = useTasksStore()
const filter = ref('active'), search = ref(''), form = ref(null), dialog = ref(null)
const saving = ref(false), formError = ref(''), notice = ref('')
const customers = ref([]), employees = ref([]), customerSearch = ref(''), employeeSearch = ref('')
const sound = ref(localStorage.getItem('esafepos-task-sound') === '1')
const canEdit = computed(() => !form.value?.name || tasks.data?.can_manage || form.value.owner === tasks.data?.user)
const visible = computed(() => tasks.rows.filter(row => {
  const closed = ['Completed','Cancelled'].includes(row.status)
  if (filter.value === 'closed' ? !closed : closed) return false
  if (filter.value === 'manual' && row.source !== 'Manual') return false
  if (filter.value === 'automatic' && row.source === 'Manual') return false
  if (filter.value === 'today' && row.due_date > tasks.data?.today) return false
  return `${row.title} ${row.customer || ''} ${row.employee || ''} ${row.notes || ''}`.toLowerCase().includes(search.value.toLowerCase())
}).sort((a,b) => a.due_date.localeCompare(b.due_date)))
function refresh() { if (!session.offline && !session.reportsOnly) return tasks.load(session.posProfile) }
function close() { dialog.value.close(); form.value = null }
function cancelDialog(event) { if (saving.value) event.preventDefault(); else close() }
function edit(row) { formError.value = ''; customers.value = []; employees.value = []; customerSearch.value = ''; employeeSearch.value = ''; form.value = {...row, remind_at:row.remind_at.replace(' ','T').slice(0,16)}; dialog.value.showModal() }
function create() { const today = tasks.data.today; edit({title:'', notes:'', customer:'', employee:'', due_date:today, remind_at:`${today} 09:00:00`, priority:'Normal', status:'Open'}) }
async function save() {
  saving.value = true; formError.value = ''
  const profile = session.posProfile
  try { await call('esafepos.api.tasks.save_task', {pos_profile:profile, payload:{...form.value, remind_at:form.value.remind_at.replace('T',' ')}}); if (profile === session.posProfile) { close(); await refresh() } }
  catch(e) { formError.value = e.message }
  finally { saving.value = false }
}
async function complete(row) {
  saving.value = true
  try { await call('esafepos.api.tasks.save_task', {pos_profile:session.posProfile, payload:{...row, status:'Completed'}}); await refresh() }
  catch(e) { notice.value = e.message }
  finally { saving.value = false }
}
let searchTimer
function find(kind) {
  clearTimeout(searchTimer)
  const profile = session.posProfile, currentForm = form.value
  const text = kind === 'Customer' ? customerSearch.value : employeeSearch.value
  searchTimer = setTimeout(async () => {
    try {
      const rows = await call('esafepos.api.tasks.search_links', {pos_profile:profile, kind, text})
      if (profile !== session.posProfile || currentForm !== form.value || text !== (kind === 'Customer' ? customerSearch.value : employeeSearch.value)) return
      if (kind === 'Customer') customers.value = rows; else employees.value = rows
    } catch(e) { if (profile === session.posProfile && currentForm === form.value) formError.value = e.message }
  }, 300)
}
function saveSound() {
  localStorage.setItem('esafepos-task-sound', sound.value ? '1' : '0')
  if (sound.value) {
    try { const Audio = window.AudioContext || window.webkitAudioContext; const audio = new Audio(); const tone = audio.createOscillator(); tone.connect(audio.destination); tone.start(); tone.stop(audio.currentTime + .1); tone.onended = () => audio.close() } catch { notice.value = t('Sound is unavailable in this browser. Visual reminders remain enabled.') }
  }
}
async function notifications() {
  if (!('Notification' in window)) { notice.value = t('Browser notifications are unavailable. Visual reminders remain enabled.'); return }
  const permission = await Notification.requestPermission()
  localStorage.setItem('esafepos-task-notifications', permission === 'granted' ? '1' : '0')
  notice.value = t(permission === 'granted' ? 'Notifications enabled while POS is open.' : 'Notifications blocked. Allow them in browser settings to enable alerts.')
}
watch(() => [session.posProfile, session.user, session.reportsOnly], () => { if (dialog.value?.open) close(); refresh() }, {immediate:true})
onBeforeUnmount(() => clearTimeout(searchTimer))
</script>

<style scoped>
.tasks-page { max-width: 1240px; margin: 0 auto; padding: 24px; }
.tasks-heading { display:flex; justify-content:space-between; gap:16px; align-items:center; margin-bottom:20px; }
.tasks-heading h1, .tasks-heading h2 { margin:0; }.tasks-heading p { margin:8px 0 0; }
.tasks-toolbar { display:flex; flex-wrap:wrap; align-items:end; gap:12px; margin-bottom:14px; }
.tasks-page label { display:flex; flex-direction:column; gap:6px; }.tasks-toolbar .tasks-check { flex-direction:row; align-items:center; align-self:center; }
.tasks-list { border-top:1px solid var(--border); margin-top:24px; }.task-row { display:flex; gap:24px; padding:20px 0; border-bottom:1px solid var(--border); align-items:start; }.task-row.overdue { border-inline-start:3px solid var(--red); padding-inline-start:12px; }
.task-date { display:flex; flex-direction:column; gap:6px; min-width:110px; }.task-date span { color:var(--text-muted); font-size:12px; }.task-copy { flex:1; min-width:0; overflow-wrap:anywhere; }.task-copy h2 { font-size:16px; margin:0 0 8px; }.task-copy p { margin:5px 0; }.task-notes { white-space:pre-wrap; }.task-actions { display:flex; flex-wrap:wrap; align-items:center; gap:8px; }.tasks-empty { padding:36px 0; color:var(--text-muted); }
.task-dialog { width:min(620px, calc(100vw - 32px)); max-height:90dvh; overflow:auto; border:1px solid var(--border); border-radius:12px; padding:24px; background:var(--card-bg); color:var(--text); }.task-dialog::backdrop { background:rgb(0 0 0 / .4); }.task-dialog form { display:grid; gap:16px; }.task-dialog .tasks-heading { margin:0; }.tasks-form-grid { display:grid; grid-template-columns:1fr 1fr; gap:12px; }.task-dialog input, .task-dialog select, .task-dialog textarea { width:100%; min-width:0; }.tasks-notice { padding:16px; }
@media(max-width:640px) { .tasks-page { padding:16px; }.tasks-heading { align-items:start; }.tasks-heading h1 { font-size:23px; }.task-row { flex-wrap:wrap; gap:12px; }.task-date { width:100%; flex-direction:row; }.task-copy { flex-basis:100%; }.tasks-form-grid { grid-template-columns:1fr; }.tasks-toolbar > label { flex:1 1 140px; }.task-dialog { padding:18px; } }
</style>




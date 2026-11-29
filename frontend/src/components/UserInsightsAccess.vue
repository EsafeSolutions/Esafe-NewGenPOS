<template>
  <section ref="panel" class="user-insights" :aria-label="t('Insights and report restrictions')">
    <h3>{{ t('Insights and report restrictions') }}</h3>
    <p class="muted">{{ t('Turn Insights off for an employee or cashier, or choose their reports individually. These choices do not change their selling access or ERPNext roles.') }}</p>
    <form v-if="management.users.length" @submit.prevent="save">
      <div class="report-controls">
        <label><span>{{ t('User') }}</span><select v-model="user" :disabled="busy" :aria-label="t('Report access for user')"><option v-for="person in management.users" :key="person.name" :value="person.name">{{ person.full_name || person.name }} · {{ person.name }}</option></select></label>
        <label><span>{{ t('Insights access') }}</span><select v-model="mode" :disabled="busy" :aria-label="t('Insights access')"><option v-for="option in management.report_modes" :key="option" :value="option">{{ t(option) }}</option></select></label>
        <button type="button" class="btn btn-outline" :disabled="busy || !user" @click="turnOff">{{ t('Turn Insights off') }}</button>
      </div>
      <fieldset v-if="mode === 'Selected reports'" :disabled="busy" class="report-options">
        <legend>{{ t('Allowed reports') }}</legend>
        <label v-for="option in management.report_options" :key="option.key"><input v-model="reports" type="checkbox" :value="option.key" /><span>{{ t(option.label) }}</span></label>
      </fieldset>
      <p v-if="mode === 'Off'" class="muted">{{ t('All POS Insights reports and report exports are blocked for this user.') }}</p>
      <p v-else-if="mode === 'Selected reports'" class="muted">{{ t('Only checked POS reports are allowed. Company and outlet restrictions and site feature switches still apply. The Sales dashboard also needs manager and reporting-app permissions.') }}</p>
      <p v-else class="muted">{{ t('Existing roles, access profiles and report action rules decide which reports this user may see.') }}</p>
      <p v-if="error" class="report-error" role="alert">{{ error }} <button type="button" class="btn btn-outline" :disabled="busy" @click="$emit('refresh')">{{ t('Refresh access') }}</button></p>
      <div class="report-actions"><button class="btn btn-primary" :disabled="busy || !user">{{ busy ? t('Saving…') : t('Save report access') }}</button><span class="muted">{{ t('Saves separately from the POS access level.') }}</span></div>
    </form>
    <p v-else class="muted">{{ t('No users match') }}</p>
  </section>
</template>

<script setup>
import { nextTick, ref, watch } from 'vue'
import { call } from '../api'
import { useSessionStore } from '../stores/session'
import { t } from '../i18n'
const props = defineProps({ management: { type: Object, required: true }, selectedUser: String })
const emit = defineEmits(['saved', 'refresh'])
const session = useSessionStore(), panel = ref(null), user = ref(''), mode = ref('Use existing permissions'), reports = ref([])
const busy = ref(false), error = ref(''), revision = ref('')
function read() {
  const saved = props.management.report_assignments.find(row => row.user === user.value)
  mode.value = saved?.mode || 'Use existing permissions'; reports.value = [...(saved?.reports || [])]
  revision.value = saved?.revision || ''; error.value = ''
}
watch(() => props.management, () => {
  if (!props.management.users.some(row => row.name === user.value)) user.value = props.management.users[0]?.name || ''
  read()
}, { immediate: true })
watch(user, read)
watch(() => props.selectedUser, async value => {
  if (!value) return
  user.value = value
  await nextTick()
  panel.value?.scrollIntoView({ block: 'nearest', behavior: 'auto' })
})
async function turnOff() { mode.value = 'Off'; await save() }
async function save() {
  if (busy.value || !user.value) return
  busy.value = true; error.value = ''
  try {
    const saved = await call('esafepos.api.user_access.save_user_reports', { user: user.value, access_mode: mode.value,
      reports: mode.value === 'Selected reports' ? reports.value : [], expected_revision: revision.value })
    revision.value = saved.revision
    emit('saved', saved)
    if (user.value === session.user) await session.refreshReportAccess()
    session.notify(t('Insights access saved'))
  } catch (err) { error.value = err.message }
  finally { busy.value = false }
}
</script>

<style scoped>
.user-insights { margin-top: 20px; padding-top: 18px; border-top: 1px solid var(--border); min-width: 0; }
h3 { margin: 0; font-size: 15px; } p { font-size: 12px; line-height: 1.6; }
.report-controls { display: flex; gap: 12px; align-items: end; flex-wrap: wrap; }
.report-controls label { display: grid; gap: 6px; flex: 1 1 200px; min-width: 0; font-size: 12px; }
select { width: 100%; min-width: 0; }
.report-options { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; margin: 18px 0 0; padding: 14px; border: 1px solid var(--border); border-radius: 8px; }
.report-options legend { padding: 0 6px; font-weight: 600; font-size: 13px; }
.report-options label { display: flex; align-items: center; gap: 8px; font-size: 13px; }
.report-actions { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; margin-top: 14px; font-size: 12px; }
.report-error { color: var(--red); }
@media (max-width: 600px) { .report-options { grid-template-columns: minmax(0, 1fr); } .report-controls > button, .report-actions > button { width: 100%; } }
</style>

<template>
  <div class="shift-help" role="status" aria-live="polite">
    <p v-if="failed && state.closing_error" class="muted small">{{ t('Result of the last closing attempt') }}</p>
    <div class="help-heading"><Icon :name="failed ? 'warning' : 'hourglass'" :size="20" /><strong>{{ issue.title }}</strong></div>
    <p>{{ issue.message }}</p>
    <ProcessingProgress v-if="!failed && state.status !== 'Closed' && state.closing_status !== 'Submitted'" :label="t('Posting shift sales…')" :detail="t('Your closing count is saved. Please wait while ERPNext finishes posting. You do not need to retry while this is running.')" />
    <p v-if="issue.item" class="item-name">{{ t('Item') }}: <b>{{ issue.item }}</b></p>
    <p>{{ issue.action }}</p>
    <p v-if="failed" class="muted small">
      {{ Number(state.closing_attempts) >= 30
        ? t('Automatic retries have paused after repeated failures. A manager can correct the cause and retry here.')
        : t('Background recovery retries posting, up to 30 attempts. Missing costs, stock or accounting settings need a manager to correct them first.') }}
    </p>
    <a v-if="issue.item && manager" class="entry-link" :href="`/app/item/${encodeURIComponent(issue.item)}`" target="_blank" rel="noopener">{{ t('Check item in ERPNext') }}</a>
    <ClosingIssueReport v-if="failed && manager && sessionName" :key="`report:${sessionName}:${reportVersion}`" :session-name="sessionName" />
    <ClosingRepair v-if="failed && manager && sessionName && /valuation|selling rate|last purchase/i.test(plainText(state.closing_error))" :key="sessionName" :session-name="sessionName" />
    <section v-if="failed && manager && sessionName" class="closing-issues">
      <strong>{{ t('Current disabled-product checks') }}</strong>
      <button class="btn btn-outline btn-sm" :disabled="checking || session.offline" @click="loadIssues">{{ t('Refresh issues') }}</button>
      <button v-if="issues.some(problem => problem.item_code)" class="btn btn-outline btn-sm" :disabled="checking || session.offline || issues.some(problem => problem.item_code && !problem.can_enable)" @click="check('enable_all_closing_items')">{{ t('Enable all affected products') }}</button>
      <ProcessingProgress v-if="checking" :label="t('Checking…')" />
      <ul><li v-for="(problem, index) in issues" :key="index">
        <span>{{ plainText(problem.message) }}</span>
        <button v-if="problem.item_code && problem.can_enable" class="btn btn-outline btn-sm" :disabled="checking || session.offline" @click="enableItem(problem.item_code)">{{ t('Enable product') }} · {{ problem.item_code }}</button>
      </li></ul>
      <p v-if="checked && !checking && !issues.length && !checkError" role="status">{{ t('No disabled products found in the unposted sales you can access. The saved error below is from the previous closing attempt. Use Check and retry closing to validate your ERPNext fixes.') }}</p>
      <p>{{ t('Refresh checks current disabled products; it does not retry posting or revalidate valuation, stock or accounting. Generate the repair report for wider checks, then use Check and retry closing after repairs.') }}</p>
      <p v-if="issues.length">{{ t('Enabling a product makes it available for sale again in all outlets.') }}</p>
      <p v-if="checkError" role="alert">{{ checkError }}</p>
    </section>
    <details v-if="historicalErrors.length" open>
      <summary>{{ t('Details for manager') }}</summary>
      <p v-if="sessionName"><b>{{ t('Session') }}: {{ sessionName }}</b></p>
      <p>{{ t('Saved errors from previous closing attempts. These messages do not confirm the current Item settings. They are replaced or cleared when ERPNext processes another closing attempt.') }}</p>
      <pre v-for="(error, index) in historicalErrors" :key="index">{{ plainText(error) }}</pre>
    </details>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { call } from '../api'
import { useSessionStore } from '../stores/session'
import Icon from './Icon.vue'
import ClosingRepair from './ClosingRepair.vue'
import ClosingIssueReport from './ClosingIssueReport.vue'
import ProcessingProgress from './ProcessingProgress.vue'
import { closingIssue } from '../shiftHelp'
import { plainText } from '../format'
import { t } from '../i18n'
const props = defineProps({ state: { type: Object, required: true }, sessionName: String, manager: Boolean })
const issue = computed(() => closingIssue(props.state))
const failed = computed(() => props.state.closing_status === 'Failed')
const session = useSessionStore()
const issues = ref([]), checking = ref(false), checkError = ref('')
const checked = ref(false), savedErrors = ref([])
const reportVersion = ref(0)
const historicalErrors = computed(() => [...new Set([props.state.closing_error, ...savedErrors.value].filter(Boolean))])
async function check(method, args = {}) {
  if (checking.value || session.offline) return
  checking.value = true
  const requestedSession = props.sessionName
  checkError.value = ''
  try {
    const result = await call(`esafepos.api.closing_repairs.${method}`, { session: requestedSession, ...args })
    if (requestedSession !== props.sessionName) return
    issues.value = result.issues
    savedErrors.value = result.saved_errors || []
    if (checked.value) reportVersion.value++
    checked.value = true
  } catch (e) { checkError.value = e.message }
  finally { checking.value = false }
}
function loadIssues() { return check('closing_issues') }
function enableItem(item_code) { return check('enable_closing_item', { item_code }) }
watch(() => [props.sessionName, props.state.closing_error, props.state.closing_status, props.manager], () => {
  issues.value = []
  savedErrors.value = []
  checked.value = false
  reportVersion.value++
  if (props.manager && props.sessionName && failed.value) loadIssues()
}, { immediate: true })
</script>

<style scoped>
.shift-help { background: var(--surface-2); border: 1px solid var(--border); border-radius: var(--radius); padding: 14px; margin-bottom: 14px; line-height: 1.55; overflow-wrap: anywhere; }
.help-heading { display: flex; align-items: center; gap: 9px; font-size: 16px; }
.help-heading :first-child { flex-shrink: 0; color: var(--brand-dark); }
.shift-help p { margin: 8px 0 0; }
.small { font-size: 12px; }
.shift-help details { margin-top: 12px; border-top: 1px solid var(--border); padding-top: 10px; }
.shift-help summary { cursor: pointer; font-weight: 600; }
.shift-help pre { white-space: pre-wrap; overflow-wrap: anywhere; font: 12px/1.6 var(--mono); max-height: 180px; overflow-y: auto; user-select: text; }
.entry-link { display: inline-block; margin-top: 10px; color: var(--brand-dark); }
.closing-issues { margin-top: 12px; border-top: 1px solid var(--border); padding-top: 12px; }
.closing-issues li { margin: 10px 0; white-space: pre-wrap; }
.closing-issues button { margin: 6px; white-space: normal; }
</style>

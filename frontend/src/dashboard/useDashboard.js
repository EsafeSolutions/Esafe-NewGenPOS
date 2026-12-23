import { computed, nextTick, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

export const sections = [
  { key: 'quick', label: 'Quick Check', icon: 'detail' },
  { key: 'buying', label: 'Buying', icon: 'store' },
  { key: 'selling', label: 'Selling', icon: 'tag' },
  { key: 'stock', label: 'Stock', icon: 'grid' },
  { key: 'items', label: 'Item check', icon: 'barcode' },
  { key: 'accounting', label: 'Accounting', icon: 'report' },
]
export function useDashboard() {
  const route = useRoute(), router = useRouter()
  const config = ref(null), data = ref(null), loading = ref(false), error = ref(''), updated = ref(''), expired = ref(false)
  const itemRevision = ref(0)
  const filters = reactive({ scope: '', period: 'today', from_date: '', to_date: '', source: 'all', party: '', warehouse: '', account: '', price_list: '', search: '', status: '', date_type: 'cheque_date', due: '' })
  const section = computed(() => sections.some(s => s.key === route.params.section) ? route.params.section : 'quick')
  const insight = computed(() => route.params.insight || '')
  const title = computed(() => sections.find(s => s.key === section.value)?.label || 'Quick Check')
  const visibleSections = computed(() => sections.filter(s => config.value?.access[s.key === 'items' ? 'stock' : s.key]))
  let controller, timer, scrollPosition = 0, overviewQuery = null, active = true
  let requestId = 0
  const savedScroll = new Map()
  function readQuery() {
    for (const key of Object.keys(filters)) filters[key] = String(route.query[key] ?? ({ period: 'today', source: 'all', date_type: 'cheque_date' }[key] || ''))
  }
  function dates() {
    if (filters.period === 'custom') return
    const today = config.value.today, date = new Date(today + 'T00:00:00Z')
    let end = today
    if (filters.period === 'yesterday') { date.setUTCDate(date.getUTCDate() - 1); end = date.toISOString().slice(0, 10) }
    if (filters.period === 'week') date.setUTCDate(date.getUTCDate() - 6)
    if (filters.period === 'month') date.setUTCDate(1)
    filters.from_date = date.toISOString().slice(0, 10); filters.to_date = end
  }
  async function get(method, params, signal) {
    const response = await fetch(`/api/method/esafepos.api.dashboard.${method}?${new URLSearchParams(params)}`, { credentials: 'same-origin', cache: 'no-store', signal })
    if (response.status === 401) { expired.value = true; throw new Error('Your session has expired. Sign in again.') }
    if (response.status === 403) throw new Error('Your account cannot view this insight. Ask a manager to check your access.')
    const result = await response.json()
    if (!response.ok || result.exc || !result.message) {
      let message = 'Unable to load this insight. Try again or narrow your filters.'
      try { const messages = JSON.parse(result._server_messages || '[]'); const first = JSON.parse(messages[0] || '{}'); if (first.message && !/[<>]/.test(first.message)) message = first.message } catch { /* Keep plain fallback; never render server HTML. */ }
      throw new Error(message)
    }
    return result.message
  }
  async function load(append = false, refresh = false) {
    const previousRows = refresh ? data.value?.detail?.rows.length || 20 : 20
    const id = ++requestId
    controller?.abort(); controller = new AbortController()
    const signal = controller.signal
    const timeout = setTimeout(() => controller?.signal === signal && controller.abort(), 30000)
    loading.value = true; error.value = ''; expired.value = false
    if (!append && !refresh) data.value = null
    try {
      const freshConfig = await get('bootstrap', {}, signal)
      if (!active || id !== requestId) return
      config.value = freshConfig
      if (!config.value.access[section.value === 'items' ? 'stock' : section.value]) {
        const first = visibleSections.value[0]
        if (first) { await router.replace({ path: '/' + first.key, query: route.query }); return }
        throw new Error('No dashboard sections are available for your account.')
      }
      const scopes = [...config.value.companies.map(c => 'company:' + c), ...config.value.profiles.map(p => 'profile:' + p.name)]
      if (!scopes.includes(filters.scope)) filters.scope = scopes[0] || ''
      if (!filters.scope) throw new Error('No companies are available for your account.')
      if (section.value === 'items') { data.value = null; updated.value = ''; itemRevision.value++; return }
      dates()
      const params = { ...filters, section: section.value, insight: insight.value, start: append ? data.value.detail.rows.length : 0 }
      if (filters.scope.startsWith('company:')) params.company = filters.scope.slice(8)
      else params.pos_profile = filters.scope.slice(8)
      delete params.scope; delete params.period
      const result = await get('insights', params, signal)
      if (refresh && result.detail) {
        while (result.detail.has_more && result.detail.rows.length < previousRows) {
          const page = await get('insights', { ...params, start: result.detail.rows.length }, signal)
          result.detail.rows.push(...page.detail.rows)
          result.detail.has_more = page.detail.has_more
        }
      }
      if (!active || id !== requestId) return
      if (append) result.detail.rows = [...data.value.detail.rows, ...result.detail.rows]
      data.value = result
      updated.value = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    } catch (e) {
      if (!active || id !== requestId) return
      error.value = navigator.onLine === false ? 'You are offline. Connect to view current business figures.' : e.name === 'AbortError' ? 'The request timed out. Try again or choose a shorter period.' : e.message
      data.value = null
    } finally { clearTimeout(timeout); if (id === requestId) loading.value = false }
  }
  function query() { return Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== '')) }
  async function apply() {
    if (JSON.stringify(route.query) === JSON.stringify(query())) await load()
    else await router.push({ path: route.path, query: query() })
  }
  function changeSection(key) {
    filters.party = ''; filters.search = ''; filters.warehouse = ''; filters.account = ''; filters.status = ''; filters.due = ''
    router.push({ path: '/' + key, query: query() })
  }
  function expand(key) {
    scrollPosition = window.scrollY
    overviewQuery = query()
    savedScroll.set('/' + section.value, scrollPosition)
    router.push({ path: `/${section.value}/${key}`, query: query() })
  }
  function back() { router.push({ path: '/' + section.value, query: overviewQuery || query() }) }
  async function routeChanged() {
    readQuery()
    await load()
    await nextTick()
    window.scrollTo({ top: insight.value ? 0 : savedScroll.get('/' + section.value) || 0 })
  }
  const canRefresh = () => document.visibilityState === 'visible' && !loading.value && !document.querySelector('dialog[open]') && !['INPUT', 'SELECT'].includes(document.activeElement?.tagName)
  const foreground = () => { if (canRefresh()) load(false, true) }
  watch(() => route.fullPath, routeChanged)
  onMounted(() => {
    routeChanged()
    timer = setInterval(foreground, 30000)
    document.addEventListener('visibilitychange', foreground)
    window.addEventListener('online', foreground)
  })
  onUnmounted(() => { active = false; controller?.abort(); clearInterval(timer); document.removeEventListener('visibilitychange', foreground); window.removeEventListener('online', foreground) })
  return { config, data, loading, error, updated, expired, filters, section, insight, title, visibleSections, load, apply, changeSection, expand, back, itemRevision }
}

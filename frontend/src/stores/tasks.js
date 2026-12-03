import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { call } from '../api'

export const useTasksStore = defineStore('tasks', () => {
  const data = ref(null)
  const error = ref('')
  const busy = ref(false)
  const alarm = ref(null)
  let generation = 0
  let clockOffset = 0
  let seen = new Map()
  let scope = ''
  const rows = computed(() => [
    ...(data.value?.tasks || []).map(row => ({ ...row, id: row.name, source: 'Manual' })),
    ...(data.value?.automatic || []),
  ])
  function reset() {
    generation++
    data.value = null
    alarm.value = null
    error.value = ''
    scope = ''
    seen = new Map()
    busy.value = false
  }
  function check() {
    if (!data.value) return
    const now = Date.now() + clockOffset
    const due = rows.value.filter(row => !['Completed', 'Cancelled'].includes(row.status)
      && siteClock(row.remind_at) <= now
      && (!seen.has(alarmKey(row)) || seen.get(alarmKey(row)) <= now))
    if (due.length && !alarm.value) {
      alarm.value = due
      // One alert per item per session; snooze explicitly opts back in.
      for (const row of due) seen.set(alarmKey(row), Infinity)
    }
  }
  async function load(profile) {
    if (scope && scope !== profile) reset()
    scope = profile
    const token = ++generation
    busy.value = true
    try {
      const result = await call('esafepos.api.tasks.list_tasks', { pos_profile: profile })
      if (token !== generation || profile !== scope) return
      data.value = result
      // Compare site-local timestamps against a site-local server clock,
      // independent of the workstation's timezone.
      clockOffset = siteClock(result.server_now) - Date.now()
      const current = new Map(rows.value.map(row => [row.id, row]))
      if (alarm.value) alarm.value = alarm.value.map(row => current.get(row.id)).filter(row => row && !['Completed', 'Cancelled'].includes(row.status))
      if (!alarm.value?.length) alarm.value = null
      error.value = ''
      check()
    } catch (e) {
      if (token === generation) { error.value = e.message; alarm.value = null; data.value = null }
    } finally { if (token === generation) busy.value = false }
  }
  function dismiss(minutes = 0) {
    if (minutes) for (const row of alarm.value || []) seen.set(alarmKey(row), Date.now() + clockOffset + minutes * 60000)
    alarm.value = null
  }
  function alarmKey(row) { return `${row.id}:${row.remind_at}:${row.source_status || ''}` }
  // Treat all site-local values as one naive clock. Parsing with the browser's
  // timezone would introduce its DST rules into a different site's schedule.
  function siteClock(value) { return Date.parse(value.replace(' ', 'T') + 'Z') }
  return { data, rows, busy, error, alarm, load, reset, check, dismiss }
})

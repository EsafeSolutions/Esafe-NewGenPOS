<template>
  <aside v-if="tasks.alarm && !session.locked" class="task-alarm card" role="status" aria-live="polite">
    <strong>{{ t('Tasks need attention') }} ({{ tasks.alarm.length }})</strong>
    <p>{{ tasks.alarm[0].title }}</p>
    <div class="task-alarm-actions">
      <router-link class="btn btn-primary" to="/tasks" @click="tasks.dismiss()">{{ t('View tasks') }}</router-link>
      <button class="btn" @click="tasks.dismiss(15)">{{ t('Snooze 15 min') }}</button>
      <button class="btn" @click="tasks.dismiss()">{{ t('Dismiss') }}</button>
    </div>
  </aside>
</template>

<script setup>
import { watch, onBeforeUnmount } from 'vue'
import { useSessionStore } from '../stores/session'
import { useTasksStore } from '../stores/tasks'
import { t } from '../i18n'
const session = useSessionStore()
const tasks = useTasksStore()
let timer
let context = ''
let lastFetch = 0
function tick() {
  if (!session.loaded || session.offline || session.locked || session.reportsOnly || document.hidden) return
  tasks.check()
  if (!tasks.busy && Date.now() - lastFetch >= 300000) {
    lastFetch = Date.now()
    tasks.load(session.posProfile)
  }
}
watch(() => [session.posProfile, session.user, session.loaded, session.reportsOnly], () => {
  const next = `${session.user}:${session.posProfile}:${session.reportsOnly}`
  if (context !== next || !session.loaded) { tasks.reset(); lastFetch = 0; context = next }
  clearInterval(timer)
  if (session.loaded && session.posProfile && !session.reportsOnly) { tick(); timer = setInterval(tick, 15000) }
}, { immediate: true })
watch(() => tasks.alarm, rows => {
  if (!rows?.length || session.locked) return
  if (localStorage.getItem('esafepos-task-sound') === '1') {
    try {
      const Audio = window.AudioContext || window.webkitAudioContext
      const audio = new Audio()
      const oscillator = audio.createOscillator()
      const gain = audio.createGain()
      oscillator.connect(gain); gain.connect(audio.destination)
      gain.gain.value = 0.08; oscillator.frequency.value = 660
      oscillator.start(); oscillator.stop(audio.currentTime + 0.35)
      oscillator.onended = () => audio.close()
    } catch { /* Visual alarms remain available when browser audio is blocked. */ }
  }
  if (localStorage.getItem('esafepos-task-notifications') === '1' && 'Notification' in window && Notification.permission === 'granted') {
    try { new Notification(t('Tasks need attention'), { body: t('Open POS Tasks to review your reminders.'), tag: 'esafepos-tasks' }) } catch { /* Browser may require a service worker. */ }
  }
})
document.addEventListener('visibilitychange', tick)
onBeforeUnmount(() => { clearInterval(timer); document.removeEventListener('visibilitychange', tick); tasks.reset() })
</script>

<style scoped>
.task-alarm { position: fixed; inset-inline-end: 18px; bottom: 18px; z-index: 90; width: min(450px, calc(100vw - 36px)); padding: 18px; border: 2px solid var(--brand); }
.task-alarm p { margin: 10px 0; overflow-wrap: anywhere; }
.task-alarm-actions { display: flex; gap: 8px; flex-wrap: wrap; }
</style>

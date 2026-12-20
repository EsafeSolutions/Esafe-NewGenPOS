<template>
  <button type="button" class="btn btn-danger hold-confirm" :disabled="disabled" :aria-label="label + ' — ' + t('hold to confirm')"
    @pointerdown="press" @pointerup="release" @pointercancel="release" @lostpointercapture="release" @blur="release"
    @keydown.space.prevent="keyPress" @keyup.space.prevent="release" @keydown.enter.prevent="keyPress" @keyup.enter.prevent="release" @keydown.esc="release" @click.prevent>
    <span class="hold-fill" :style="{ transform: `scaleX(${progress})` }" aria-hidden="true" />
    <span class="hold-label">{{ label }}</span><span class="hold-count" aria-hidden="true">{{ Math.round(progress * 100) }}%</span>
  </button>
</template>
<script setup>
import { ref, watch, onBeforeUnmount } from 'vue'
import { t } from '../i18n'
const props = defineProps({ label: String, disabled: Boolean })
const emit = defineEmits(['confirm'])
const progress = ref(0)
let frame, pressed = false, completed = false, last = 0
function tick(now) {
  const elapsed = Math.min(50, now - last); last = now
  progress.value = Math.max(0, Math.min(1, progress.value + elapsed / (pressed ? 1100 : -300)))
  if (pressed && progress.value >= 1) { pressed = false; completed = true; emit('confirm'); return }
  if (pressed || progress.value > 0) frame = requestAnimationFrame(tick)
}
function start() { if (props.disabled || pressed || completed) return; progress.value = 0; pressed = true; cancelAnimationFrame(frame); last = performance.now(); frame = requestAnimationFrame(tick) }
function press(event) { if (event.button !== 0) return; event.currentTarget.setPointerCapture(event.pointerId); start() }
function keyPress(event) { if (!event.repeat) start() }
function release() { pressed = false; completed = false; cancelAnimationFrame(frame); last = performance.now(); frame = requestAnimationFrame(tick) }
watch(() => props.disabled, () => release())
function visibility() { if (document.hidden) release() }
document.addEventListener('visibilitychange', visibility)
onBeforeUnmount(() => { cancelAnimationFrame(frame); document.removeEventListener('visibilitychange', visibility) })
</script>
<style scoped>
.hold-confirm { position:relative; overflow:hidden; touch-action:none; user-select:none; gap:14px; }
.hold-fill { position:absolute; inset:0; background:rgba(0,0,0,.22); transform-origin:left; pointer-events:none; }
.hold-label,.hold-count { position:relative; }.hold-count { font-variant-numeric:tabular-nums; font-size:11px; min-width:4ch; }
</style>

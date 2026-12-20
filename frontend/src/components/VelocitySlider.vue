<template>
  <span class="velocity-slider" :class="{ moving: active }">
    <output aria-hidden="true" :style="{ left: `${ratio * 100}%`, transform: `translateX(-50%) rotate(${tilt}deg)` }">{{ display }}{{ suffix }}</output>
    <input type="range" :min="min" :max="max" :step="step" :value="modelValue" :aria-label="label" @input="input" @pointerdown="active = true" @pointerup="settle" @pointercancel="settle" @focus="active = true" @blur="settle" />
  </span>
</template>
<script setup>
import { computed, ref, onBeforeUnmount } from 'vue'
const props = defineProps({ modelValue: [Number, String], min: { default: 0 }, max: { default: 100 }, step: { default: 1 }, suffix: { default: '' }, label: String, multiplier: { default: 1 } })
const emit = defineEmits(['update:modelValue'])
const tilt = ref(0), active = ref(false)
const ratio = computed(() => (Number(props.modelValue) - Number(props.min)) / (Number(props.max) - Number(props.min)))
const display = computed(() => Math.round(Number(props.modelValue) * Number(props.multiplier)))
let last = 0, value = Number(props.modelValue), timer
function input(event) {
  const now = performance.now(), next = Number(event.target.value)
  tilt.value = matchMedia('(prefers-reduced-motion:reduce)').matches ? 0 : Math.max(-18, Math.min(18, (next - value) / (Number(props.max) - Number(props.min)) * 16000 / Math.max(16, now - last)))
  value = next; last = now; clearTimeout(timer); timer = setTimeout(() => { tilt.value = 0 }, 90)
  emit('update:modelValue', next)
}
function settle() { active.value = false; tilt.value = 0 }
onBeforeUnmount(() => clearTimeout(timer))
</script>
<style scoped>
.velocity-slider { position:relative; display:block; padding-inline:12px; min-width:90px; }
.velocity-slider input { width:100%; accent-color:var(--brand); padding:0; box-shadow:none; }
output { position:absolute; top:-30px; border-radius:8px; background:var(--brand); color:var(--on-brand); padding:5px 8px; font-size:11px; font-variant-numeric:tabular-nums; pointer-events:none; opacity:0; transition:transform 260ms var(--ease-spring),opacity 140ms ease; transform-origin:50% 100%; }
.moving output { opacity:1; }
@media(prefers-reduced-motion:reduce) { output { transition:none; } }
</style>

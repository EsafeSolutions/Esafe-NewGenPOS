<template>
  <button type="button" class="favorite-heart" :class="{ filled: active }" :aria-pressed="active" :aria-label="label" :title="label" :disabled="disabled" @click="$emit('change', !active)">
    <svg viewBox="0 0 24 24" aria-hidden="true"><defs><clipPath :id="id"><path d="M12 21S2 15 2 8.5C2 2.5 9 1 12 6c3-5 10-3.5 10 2.5C22 15 12 21 12 21Z" /></clipPath></defs>
      <g :clip-path="`url(#${id})`"><path class="heart-liquid" d="M-4 4Q0 0 4 4T12 4T20 4T28 4V28H-4Z" /></g>
      <path d="M12 21S2 15 2 8.5C2 2.5 9 1 12 6c3-5 10-3.5 10 2.5C22 15 12 21 12 21Z" fill="none" stroke="currentColor" stroke-width="1.7" />
    </svg>
  </button>
</template>
<script setup>
import { useId } from 'vue'
defineProps({ active: Boolean, disabled: Boolean, label: String })
defineEmits(['change'])
const id = 'heart-' + useId()
</script>
<style scoped>
.favorite-heart { display:grid; place-items:center; width:36px; height:36px; border-radius:50%; color:var(--text-muted); background:var(--card-bg); border:1px solid var(--border); }
.favorite-heart svg { width:20px; height:20px; overflow:visible; }
.favorite-heart.filled { color:var(--highlight-ink); border-color:var(--highlight); }
.heart-liquid { fill:var(--highlight); transform:translateY(25px); transition:transform 480ms var(--ease-spring); }
.filled .heart-liquid { transform:translateY(-4px); animation:heart-slosh 650ms ease-out; }
@keyframes heart-slosh { 0% { transform:translateY(25px) rotate(-9deg); } 65% { transform:translateY(-5px) rotate(7deg); } 85% { transform:translateY(-3px) rotate(-3deg); } 100% { transform:translateY(-4px); } }
@media(prefers-reduced-motion:reduce) { .heart-liquid { transition:none; }.filled .heart-liquid { animation:none; } }
</style>

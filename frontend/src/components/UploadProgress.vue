<template>
  <div class="upload-morph" :class="{ uploading: phase === 'upload', reading: phase === 'reading' }">
    <div v-if="phase === 'upload'" class="upload-meter" role="progressbar" :aria-label="t('Uploading invoice')" :aria-valuenow="progress" aria-valuemin="0" aria-valuemax="100">
      <span :style="{ transform: `scaleX(${progress / 100})` }" /><b>{{ progress }}%</b>
    </div>
    <a v-else-if="phase === 'done' && href" class="btn btn-primary" :href="href" target="_blank" rel="noopener">{{ t('Open file') }}</a>
    <button v-else v-magnetic type="button" class="btn btn-primary" :disabled="disabled || phase === 'reading'" @click="$emit('start')"><span>{{ t(phase === 'reading' ? 'Reading invoice…' : 'Upload and read invoice') }}</span></button>
  </div>
</template>
<script setup>
import { t } from '../i18n'
defineProps({ phase: String, progress: Number, href: String, disabled: Boolean })
defineEmits(['start'])
</script>
<style scoped>
.upload-morph { width:240px; max-width:100%; min-height:44px; display:grid; align-items:center; transition:width 260ms var(--ease-spring),min-height 260ms var(--ease-spring); }
.upload-morph .btn { border-radius:24px; min-height:44px; }.uploading { width:320px; min-height:32px; }
.upload-meter { position:relative; height:28px; border-radius:14px; overflow:hidden; background:var(--surface-2); border:1px solid var(--border); }
.upload-meter span { position:absolute; inset:0; transform-origin:left; background:var(--highlight); transition:transform 160ms linear; }
.upload-meter b { position:absolute; inset:0; display:grid; place-items:center; color:var(--text); font-size:11px; font-variant-numeric:tabular-nums; }
.reading .btn { border-inline-start:4px solid var(--highlight); }
@media(prefers-reduced-motion:reduce) { .upload-morph,.upload-meter span { transition:none; } }
</style>

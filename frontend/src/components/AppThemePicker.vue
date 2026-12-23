<template>
  <label class="app-theme-picker">Theme
    <select :value="theme" aria-label="Theme" @change="setTheme($event.target.value)"><option v-for="option in themeOptions" :key="option.value" :value="option.value">{{ option.label }}</option></select>
    <small>Shared with POS and other apps on this store and browser.</small>
  </label>
</template>
<script setup>
import { theme, themeOptions, setTheme } from '../theme'
</script>
<style scoped>
.app-theme-picker{display:grid;gap:8px;padding:16px 0;margin:10px 0;border-top:1px solid var(--border);border-bottom:1px solid var(--border);font-size:14px;color:var(--text)}.app-theme-picker select{width:100%;min-height:44px;padding:12px;border:1px solid var(--border);border-radius:10px;background:var(--input-bg);color:var(--text);font:inherit}.app-theme-picker small{font-size:12px;line-height:1.6;color:var(--text-muted)}.app-theme-picker select:focus-visible{outline:3px solid var(--brand-dark);outline-offset:2px}
</style>

<template><WarrantyWorkspace :initial-query="String(route.query.invoice || route.query.serial || '')" @dirty="dirty = $event" @busy="busy = $event" /></template>
<script setup>
import { ref } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute } from 'vue-router'
import WarrantyWorkspace from '../components/WarrantyWorkspace.vue'
import { t } from '../i18n'
const route = useRoute(), dirty = ref(false), busy = ref(false)
const canLeave = () => !busy.value && (!dirty.value || window.confirm(t('Discard unsaved warranty entries?')))
onBeforeRouteLeave(canLeave)
onBeforeRouteUpdate(canLeave)
</script>

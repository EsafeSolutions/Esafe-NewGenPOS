<template>
  <section v-if="session.permissions.is_manager && session.permissions.close_register !== false && ['Failed', 'Queued', 'Pending'].includes(state.closing_status)" class="force-close">
    <p v-if="released || state.force_shift_released" role="status">{{ t('Shift released. Open your next shift below. Previous sales still need posting; use Check and retry closing after repairing the issue.') }}</p>
    <template v-else>
      <button class="btn btn-primary" :disabled="busy || session.offline" :aria-expanded="expanded" @click="expanded = !expanded">{{ t('Continue with a new shift') }}</button>
      <div v-if="expanded" class="force-form">
        <p>{{ t('Releases this register so a new shift can start. Saved counts and sales stay on the previous shift, with posting still pending. A manager must repair and retry its closing.') }}</p>
        <label>{{ t('Reason for allowing the next shift') }}<textarea v-model="reason" maxlength="500" :disabled="busy" /></label>
        <button class="btn btn-primary" :disabled="busy || session.offline || !reason.trim()" @click="release">{{ busy ? t('Working…') : t('Allow next shift') }}</button>
      </div>
    </template>
    <p v-if="error" role="alert">{{ error }}</p>
  </section>
</template>
<script setup>
import { ref } from 'vue'
import { call } from '../api'
import { t } from '../i18n'
import { useSessionStore } from '../stores/session'
const props = defineProps({ sessionName: String, state: { type: Object, required: true } })
const emit = defineEmits(['released'])
const session = useSessionStore()
const expanded = ref(false), reason = ref('Continue trading while previous shift posting is repaired.'), busy = ref(false), error = ref(''), released = ref(false)
async function release() {
  if (busy.value || session.offline || !reason.value.trim()) return
  busy.value = true
  error.value = ''
  try {
    await call('esafepos.api.register.force_close_shift', { session: props.sessionName, reason: reason.value.trim() })
    released.value = true
    await session.bootstrap(session.posProfile)
    emit('released')
  } catch (e) { error.value = e.message }
  finally { busy.value = false }
}
</script>
<style scoped>
.force-close { margin: 14px 0; }
.force-form { display: grid; gap: 10px; margin-top: 12px; }
.force-form p { margin: 0; }
label { display: grid; gap: 6px; }
textarea { width: 100%; min-height: 72px; }
button { justify-self: start; white-space: normal; }
</style>

<template>
  <label class="buying-doc-field" :class="{ wide: multiline }">
    <span>{{ field.label }}<span v-if="field.required" aria-hidden="true"> *</span></span>
    <input v-if="field.type === 'Check'" type="checkbox" :checked="Boolean(Number(modelValue))" :disabled="disabled || field.readonly" @change="update($event.target.checked ? 1 : 0)" />
    <textarea v-else-if="multiline" :value="modelValue || ''" rows="3" :disabled="disabled || field.readonly" :required="field.required" @input="update($event.target.value)" />
    <select v-else-if="field.type === 'Select'" :value="modelValue || ''" :disabled="disabled || field.readonly" :required="field.required" @change="update($event.target.value)"><option value="">{{ t('Choose') }}</option><option v-for="option in choices" :key="option" :value="option">{{ t(option) }}</option></select>
    <input v-else :value="modelValue ?? ''" :type="inputType" :step="numeric ? 'any' : undefined" :disabled="disabled || field.readonly" :required="field.required" autocomplete="off" @input="input($event.target.value)" @focus="search" />
    <span v-if="field.type === 'Link' && !field.readonly" class="buying-doc-hint">{{ t('Find') }} {{ field.options }}</span>
    <span v-if="linkError" class="buying-doc-field-error" role="alert">{{ linkError }}</span>
    <span v-if="results.length && !disabled" class="buying-doc-suggestions"><button v-for="row in results" :key="row.name" type="button" @click="choose(row.name)">{{ row.label && row.label !== row.name ? row.label + ' · ' + row.name : row.name }}</button><button type="button" @click="results = []">{{ t('Close suggestions') }}</button></span>
  </label>
</template>
<script setup>
import { computed, onUnmounted, ref } from 'vue'
import { call } from '../api'
import { t } from '../i18n'
const props = defineProps({ field: Object, modelValue: [String, Number, Boolean], disabled: Boolean, profile: String, doctype: String, table: String, row: Object })
const emit = defineEmits(['update:modelValue', 'selected'])
const results = ref([]), linkError = ref('')
let timer, version = 0
const multiline = computed(() => ['Small Text', 'Text', 'Long Text', 'Text Editor'].includes(props.field.type))
const numeric = computed(() => ['Currency', 'Float', 'Int', 'Percent'].includes(props.field.type))
const inputType = computed(() => numeric.value ? 'number' : ({ Date: 'date', Datetime: 'datetime-local', Time: 'time' }[props.field.type] || 'text'))
const choices = computed(() => String(props.field.options || '').split('\n').filter(Boolean))
function update(value) { emit('update:modelValue', value) }
function input(value) { update(numeric.value && value !== '' ? Number(value) : value); search(value) }
function choose(value) { update(value); results.value = []; ++version; emit('selected', value) }
function search(value) {
  if (props.disabled || props.field.readonly || !['Link', 'Dynamic Link'].includes(props.field.type)) return
  const query = typeof value === 'string' ? value : props.modelValue || ''
  clearTimeout(timer); const request = ++version
  timer = setTimeout(async () => {
    try {
      const rows = await call('esafepos.api.buying_documents.search_link', { pos_profile: props.profile, doctype: props.doctype, table: props.table || null, fieldname: props.field.name, search: query, target_doctype: props.row?.[props.field.options] || null }, { progress: false })
      if (request === version) { results.value = rows; linkError.value = '' }
    } catch (e) { if (request === version) linkError.value = e.message }
  }, 200)
}
onUnmounted(() => { ++version; clearTimeout(timer) })
</script>

import { reactive } from 'vue'

const choices = reactive({})
const keyFor = profile => 'esafepos-auto-receipt:' + encodeURIComponent(profile || '')

export function automaticReceiptEnabled(profile, defaults = {}) {
  const key = keyFor(profile)
  if (!(key in choices)) {
    try {
      const saved = localStorage.getItem(key)
      choices[key] = saved === 'on' ? true : saved === 'off' ? false : null
    } catch { choices[key] = null }
  }
  return choices[key] ?? !!defaults.automatic_receipt
}

export function setAutomaticReceipt(profile, enabled) {
  const key = keyFor(profile)
  // Report storage failure instead of showing a preference that was not saved.
  localStorage.setItem(key, enabled ? 'on' : 'off')
  choices[key] = !!enabled
}

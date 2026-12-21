import { reactive } from 'vue'

const choices = reactive({})
const keyFor = profile => 'esafepos-auto-receipt:' + encodeURIComponent(profile || '')

export function automaticReceiptEnabled(profile) {
  const key = keyFor(profile)
  if (!(key in choices)) {
    try {
      const saved = localStorage.getItem(key)
      choices[key] = saved === 'on' ? true : saved === 'off' ? false : null
    } catch { choices[key] = null }
  }
  // This till must explicitly opt in. Outlet defaults must never turn an
  // untouched/off switch into automatic paper output after checkout.
  return choices[key] === true
}

window.addEventListener('storage', event => {
  if (event.key?.startsWith('esafepos-auto-receipt:')) choices[event.key] = event.newValue === 'on'
})

export function setAutomaticReceipt(profile, enabled) {
  const key = keyFor(profile)
  // Report storage failure instead of showing a preference that was not saved.
  localStorage.setItem(key, enabled ? 'on' : 'off')
  choices[key] = !!enabled
}

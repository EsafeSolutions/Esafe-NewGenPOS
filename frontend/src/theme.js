// Copyright (c) 2026 Esafe (PVT) LTD
// SPDX-License-Identifier: AGPL-3.0-only
// "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md.
// Light/dark theme: persisted in localStorage, applied as data-theme on
// <html>. Defaults to the OS preference on first run.
import { ref } from 'vue'

const KEY = 'esafepos-theme'
export const themeOptions = [
  { value: 'light', label: 'Green glass' },
  { value: 'lime', label: 'Lime glass' },
  { value: 'blue', label: 'Blue and white' },
  { value: 'white', label: 'Bright white' },
  { value: 'dark', label: 'Metal black' },
]
const validTheme = value => themeOptions.some(option => option.value === value)

function initial() {
  const saved = localStorage.getItem(KEY)
  if (validTheme(saved)) return saved
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export const theme = ref(initial())

export function applyTheme() {
  document.documentElement.setAttribute('data-theme', theme.value)
}

export function setTheme(value) {
  if (!validTheme(value)) return
  theme.value = value
  localStorage.setItem(KEY, theme.value) // explicit EsafePOS choice, wins over ERPNext
  applyTheme()
}

export function toggleTheme() {
  setTheme(theme.value === 'dark' ? 'light' : 'dark')
}

// Follow the user's ERPNext desk theme (Light / Dark / Automatic) unless they
// have explicitly toggled the theme inside EsafePOS on this device.
export function syncFromErp(deskTheme) {
  if (validTheme(localStorage.getItem(KEY))) return
  if (deskTheme === 'Dark') theme.value = 'dark'
  else if (deskTheme === 'Light') theme.value = 'light'
  else theme.value = window.matchMedia?.('(prefers-color-scheme: dark)').matches
    ? 'dark'
    : 'light'
  applyTheme()
}

// Apply immediately so there's no flash of the wrong theme.
applyTheme()

window.addEventListener('storage', event => {
  if (event.key === KEY && validTheme(event.newValue)) { theme.value = event.newValue; applyTheme() }
})
export function applyDisplayTheme(value) {
  if (validTheme(value)) { theme.value = value; applyTheme() }
}

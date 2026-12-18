import { printJournal } from './journal.js'
const key = url => 'print-image:' + url
export async function cachePrintImage(url) {
  if (!url || url.startsWith('data:')) return
  const controller = new AbortController(), timer = setTimeout(() => controller.abort(), 2000)
  try {
    const target = new URL(url, location.href)
    if (!['http:', 'https:'].includes(target.protocol)) return
    const response = await fetch(target.href, { signal: controller.signal, credentials: target.origin === location.origin ? 'same-origin' : 'omit' })
    if (!response.ok) return
    const blob = await response.blob()
    if (blob.size > 5 * 1024 * 1024 || !/^image\/(png|jpeg|webp|svg\+xml)$/.test(blob.type)) return
    const data = await new Promise((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(reader.result); reader.onerror = reject; reader.readAsDataURL(blob) })
    await printJournal.saveSetting(key(url), data)
  } catch { /* A missing logo must never block local output. */ }
  finally { clearTimeout(timer) }
}
export async function localPrintImage(image) {
  const url = image.currentSrc || image.src
  if (url.startsWith('data:')) return url
  const cached = await printJournal.setting(key(url))
  if (cached) return cached
  if (image.complete && image.naturalWidth > 0) {
    try {
      const canvas = document.createElement('canvas')
      canvas.width = image.naturalWidth; canvas.height = image.naturalHeight
      if (canvas.width * canvas.height > 20000000) return ''
      canvas.getContext('2d').drawImage(image, 0, 0)
      const data = canvas.toDataURL('image/png')
      await printJournal.saveSetting(key(url), data)
      return data
    } catch { /* Cross-origin pixels are unavailable offline. */ }
  }
  return ''
}

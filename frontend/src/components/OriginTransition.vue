<template><Transition :css="false" @enter="enter" @leave="leave" @enter-cancelled="cancel" @leave-cancelled="cancel"><slot /></Transition></template>
<script setup>
const props = defineProps({ anchor: Object, disabled: Boolean })
const animations = new WeakMap()
function cancel(el) { animations.get(el)?.cancel() }
function run(el, done, closing) {
  cancel(el)
  el.inert = closing
  if (props.disabled || matchMedia('(prefers-reduced-motion:reduce)').matches) { done(); return }
  const anchor = props.anchor?.matches?.('button,input,summary') ? props.anchor : props.anchor?.querySelector?.('summary,input,button')
  const trigger = anchor?.getBoundingClientRect()
  if (trigger) {
    if (!closing) {
      el.style.translate = ''
      const box = el.getBoundingClientRect()
      const dx = box.right > innerWidth - 8 ? innerWidth - 8 - box.right : box.left < 8 ? 8 - box.left : 0
      const dy = box.bottom > innerHeight - 8 && trigger.top > box.height ? trigger.top - box.bottom - 6 : 0
      el.style.translate = `${dx}px ${dy}px`
    }
    const box = el.getBoundingClientRect()
    el.style.transformOrigin = `${Math.abs(trigger.left - box.left) < Math.abs(trigger.right - box.right) ? trigger.left - box.left : trigger.right - box.left}px ${box.top >= trigger.bottom ? trigger.bottom - box.top : trigger.top - box.top}px`
  }
  const frames = [{ opacity:0,transform:'scale(.94)' },{ opacity:1,transform:'scale(1)' }]
  const animation = el.animate(closing ? frames.reverse() : frames, { duration:closing ? 130 : 190, easing:'cubic-bezier(.22,1,.36,1)' })
  animations.set(el, animation); animation.finished.then(done).catch(() => {})
}
function enter(el, done) { run(el, done, false) }
function leave(el, done) { run(el, done, true) }
</script>

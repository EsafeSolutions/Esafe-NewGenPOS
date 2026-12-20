// Shared, interruptible motion. Input state remains owned by Vue/native controls.
const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches
const spring = 'cubic-bezier(.22,1.22,.36,1)'
export const glide = {
  mounted(el) {
    const pill = document.createElement('span')
    pill.className = 'glide-pill'; pill.setAttribute('aria-hidden', 'true'); el.append(pill)
    el.classList.add('has-glide')
    let last, animation, frame
    const update = () => {
      cancelAnimationFrame(frame)
      frame = requestAnimationFrame(() => {
        const selected = el.querySelector('button.on,button.active,button[aria-selected="true"]')
        if (!selected) { pill.hidden = true; return }
        pill.hidden = false
        const r = selected.getBoundingClientRect(), box = el.getBoundingClientRect()
        const next = { x: r.left - box.left + el.scrollLeft - el.clientLeft, y: r.top - box.top + el.scrollTop - el.clientTop, w: r.width, h: r.height }
        if (last && Object.keys(next).every(k => next[k] === last[k])) return
        animation?.cancel()
        Object.assign(pill.style, { left: next.x + 'px', top: next.y + 'px', width: next.w + 'px', height: next.h + 'px' })
        if (last && !reduced()) {
          const left = Math.min(last.x, next.x), right = Math.max(last.x + last.w, next.x + next.w)
          animation = pill.animate([
            { transform: `translate(${last.x - next.x}px,${last.y - next.y}px) scaleX(${last.w / next.w})` },
            { transform: `translate(${left - next.x}px,0) scaleX(${(right - left) / next.w})`, offset: .44 },
            { transform: 'translate(0,0) scaleX(1)' },
          ], { duration: 360, easing: spring })
        }
        last = next
      })
    }
    const observer = new MutationObserver(update)
    observer.observe(el, { subtree: true, attributes: true, attributeFilter: ['class', 'aria-selected'], childList: true })
    const resize = new ResizeObserver(update); resize.observe(el)
    for (const button of el.querySelectorAll('button')) resize.observe(button)
    el.addEventListener('scroll', update, { passive: true }); update()
    el._glideCleanup = () => { observer.disconnect(); resize.disconnect(); cancelAnimationFrame(frame); animation?.cancel(); el.removeEventListener('scroll', update); pill.remove() }
  },
  beforeUnmount(el) { el._glideCleanup?.() },
}

export const magnetic = {
  mounted(el) {
    let animation
    const move = event => {
      if (reduced() || !matchMedia('(hover:hover) and (pointer:fine)').matches || el.disabled || event.buttons) return
      const r = el.getBoundingClientRect(), x = (event.clientX - r.left - r.width / 2) * .06, y = (event.clientY - r.top - r.height / 2) * .09
      // Background moves inside a stable hit target; label has a second layer.
      el.style.setProperty('--magnet-x', `${x}px`); el.style.setProperty('--magnet-y', `${y}px`)
    }
    const reset = () => { el.style.setProperty('--magnet-x', '0px'); el.style.setProperty('--magnet-y', '0px'); animation?.cancel() }
    el.classList.add('magnetic'); el.addEventListener('pointermove', move); el.addEventListener('pointerleave', reset); el.addEventListener('pointerdown', reset)
    el._magnetCleanup = () => { el.removeEventListener('pointermove', move); el.removeEventListener('pointerleave', reset); el.removeEventListener('pointerdown', reset) }
  },
  beforeUnmount(el) { el._magnetCleanup?.() },
}

function origin(root, panel) {
  const trigger = root.querySelector('summary,button'), r = trigger?.getBoundingClientRect(), p = panel.getBoundingClientRect()
  if (r) panel.style.transformOrigin = `${Math.abs(r.left - p.left) < Math.abs(r.right - p.right) ? r.left - p.left : r.right - p.left}px ${p.top >= r.bottom ? r.bottom - p.top : r.top - p.top}px`
}
export async function closeOrigin(root) {
  if (!root?.open || root._closing) return
  const panel = root.querySelector(':scope > section,:scope > .tools-panel')
  root._closing = true
  if (panel && !reduced()) {
    origin(root, panel)
    await panel.animate([{ opacity: 1, transform: 'scale(1)' }, { opacity: 0, transform: 'scale(.94)' }], { duration: 130, easing: 'ease-in' }).finished.catch(() => {})
  }
  root.removeAttribute('open'); root._closing = false
}
export const originMenu = {
  mounted(root) {
    const trigger = root.querySelector('summary')
    const click = event => {
      event.preventDefault()
      if (root.open) closeOrigin(root)
      else {
        root.open = true
        const panel = root.querySelector(':scope > section,:scope > .tools-panel')
        if (panel && !reduced()) { origin(root, panel); panel.animate([{ opacity: 0, transform: 'scale(.94)' }, { opacity: 1, transform: 'scale(1)' }], { duration: 190, easing: spring }) }
      }
    }
    trigger?.addEventListener('click', click)
    root._originCleanup = () => trigger?.removeEventListener('click', click)
  },
  beforeUnmount(root) { root._originCleanup?.() },
}

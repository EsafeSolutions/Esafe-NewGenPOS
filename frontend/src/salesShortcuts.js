export const salesShortcuts = [
  ['F2', 'Search or scan items'], ['F3', 'Choose customer'], ['F4', 'Take payment'],
  ['F6', 'Park sale'], ['F7', 'Retrieve sale'], ['F8', 'Price check'],
  ['F9', 'Keyboard shortcuts'], ['F10', 'Complete payment or finish receipt'],
]

// Function keys leave ordinary typing and scanner bursts alone. Actions use
// the same buttons/guards as touch; never submit through another open dialog.
export function handleSalesShortcut(event, { session, cart, document, actions }) {
  if (event.defaultPrevented || event.repeat || event.isComposing || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey ||
      session.locked || cart.submitting || session.permissions.sell === false || !session.registerOpen || session.sellBlockedBy || session.shiftComputerBlocked || document.querySelector('.content[inert]')) return
  if (!salesShortcuts.some(([key]) => key === event.key)) return
  const dialogs = [...document.querySelectorAll('dialog[open], .modal-backdrop')].filter(el => el.getClientRects().length)
  if (event.key === 'F10') {
    const top = dialogs.at(-1)
    const button = top?.querySelector('.complete, [data-sales-finish]')
    if (!button || button.disabled || button.closest('[inert]')) return
    event.preventDefault(); button.click(); return
  }
  if (dialogs.length || [...document.querySelectorAll('details[open]')].some(el => el.checkVisibility())) return
  const action = actions[event.key]
  if (action) { event.preventDefault(); action() }
}

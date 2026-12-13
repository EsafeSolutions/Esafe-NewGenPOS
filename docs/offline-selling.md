# Offline selling and compact POS controls

Before an outage, sign in on the POS device, open the shift and choose **Connection → Send & sync** with an empty cart. This saves the current user's outlet settings, promotions, product catalogue, prices and recent customers, and prepares the current app build for offline reopening. Check the cache details in the same menu: required files, worker control, matching user/outlet and last product save. Use HTTPS and a browser with service workers and IndexedDB.

When the connection drops, standard sales use the saved catalogue. Known offline sales go directly to the durable local queue without waiting for another server request. Search, barcode entry, cached customers, local parking, payment entry and built-in browser receipts remain available within the existing offline rules. A browser reload can reopen the saved app after its worker has installed. Product pictures and receipt logos already viewed from `/files/` are cached separately, up to 200 images; missing images do not stop selling.

Offline parked sales are unpaid drafts saved on this device for this user and outlet, separately from completed sales awaiting upload. F6 saves the draft before clearing the cart; F7 retrieves it, including after reopening the app. Drafts do not upload as invoices automatically. Price check uses saved prices and register stock offline and labels them as saved figures; other warehouse details require a connection.

Keep the same user, outlet, browser profile and open shift while disconnected. The till blocks switching outlets offline and will not browse another user's or outlet's cached catalogue. Saved prices and stock can be older than ERPNext. Clear neither site data nor browser storage while sales remain unsent. Persistence is requested but the browser can decline it.

On reconnection, foreground and supported background uploads share a lock and reuse each sale's original idempotency key. The sale stays queued until ERPNext returns an invoice name. Timeouts, partial responses, expired sessions and gateway outages leave work available for retry. Server validation refusals stay visible in **Connection → Offline sales log**. Background uploading follows the site's existing setting; browsers without Background Sync upload while the POS is open.

The compact header keeps the page, shop/outlet, **Connection** and **Tools**. The Connection menu contains connection tests, cache checks, queue count/log, Send & sync and update consent. Tools contains clocks, version, printer/display-related sales controls, sound, theme, language, register and help actions. Escape closes either menu and returns focus to its trigger. Updates still require explicit agreement and a safe, empty sale screen.

## Keyboard shortcuts

| Key | Action |
| --- | --- |
| F2 | Focus and select product search/barcode input |
| F3 | Choose customer |
| F4 | Open payment using the normal sale guards |
| F6 | Park the current sale |
| F7 | Retrieve a parked sale |
| F8 | Price check, when enabled |
| F9 | Show shortcut help |
| F10 | Complete an enabled payment, finish the receipt, or continue from the thank-you screen |
| Tab / Shift+Tab | Move between controls |
| Enter | Activate a focused control; in the payment amount field, add the default tender |
| Escape | Close supported menus/dialogs without submitting |

Function shortcuts ignore held-key repeats, input composition and modified keystrokes. They do not bypass locks, selling permissions, shift ownership, disabled payment controls or another open dialog. Some keyboards need **Fn** with a function key. F10 only acts on the current payment/receipt; it never fills or confirms an incomplete payment.

## Operations that still require the server

Live financial balances and approvals cannot be verified from a disconnected device. Existing restrictions remain for account sales, gift cards, store credit, cashback, loyalty redemption/change saving, customer-specific price lists, ERPNext Pricing Rules, alternate selling units, serialized items, delivery-app sales, exchanges and server-generated documents. Shift opening/closing and online administration also need ERPNext. Use a supported ordinary sale rather than treating these checks as offline approval. Physical paper output still depends on the printer, local manager/driver and the operating-system print dialog.

Screenshots: [800-pixel header](screenshots/offline-workspace/header-800.png), [connection menu](screenshots/offline-workspace/connection-menu.png), [shortcut help](screenshots/offline-workspace/keyboard.png), [offline receipt](screenshots/offline-workspace/offline-sale.png).

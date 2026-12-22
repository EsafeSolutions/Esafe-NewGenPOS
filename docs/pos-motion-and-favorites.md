# POS layout, motion and store favorites

Applies to version 8.0.24. Run the site migration before using shared favorites.

## Selling

The current retail POS reference uses a green gradient sidebar with a curved active item, pale gray canvas, restrained white product cards on the left and the desktop cart on the right. Dark mode keeps slate surfaces and muted icons. Teal identifies navigation and primary actions. Orange provides small favorite and status highlights; teal buttons add products and complete checkout. The four Sell overview cards have been removed. Select the arrow beside the official ESAFE menu logo to collapse or expand desktop navigation; the choice is saved in this browser. The desktop shows labeled navigation beside the sale and catalog. On mobile, totals and Pay stay visible; select **Show basket** to edit lines, select a customer or use basket tools.

The product/barcode search remains ready for typing and scanning. Existing F2–F9 shortcuts remain available. In Customers, select the search icon or press `/` outside an input to expand search. Escape clears and collapses it.

Product cards are larger, with a dedicated image area. Use the plus button to add directly to the cart. Select the product image, name or card body to open the item details popup, including description, quantity, price/discount options, permitted warehouse availability and a public product link when its Website Item is published.

## Cart controls and glass surfaces

Use minus, quantity entry or plus directly on a cart row. Remove is always visible. Select the unit price or line amount to edit amount, unit price, discount or batch in a drawer sliding left over the catalog. Done or Escape closes it; valid edits already apply to the draft. Quantity remains locked to serial scans for serialized goods, and bundle quantity changes affect the whole bundle from its first line.

Customer selection is a face icon in the Current sale heading, showing the customer photo when available. Coupon, order discount, notes and utility actions sit above checkout; Printing and Park sit beside Pay. The Printing sidebar link remains on other screens. Desktop has one official ESAFE logo in the sidebar; mobile retains its menu button. Tools → Theme offers Green glass, Lime glass, Blue and white, Bright white and Metal black. The choice is remembered on this device. Light palettes use the coloured ESAFE logo; dark uses white. Cards and buttons share a glass material. Discount highlights and swells its own editing area. Dialogs, Pay and Printing form smoothly when opened; reduced-motion preferences disable these effects.

## Shared store favorites

Select the heart on a product to add it to the store list. Select it again to remove it. Every cashier assigned to the outlet can change this list. Registers sharing the existing outlet identity share favorites; different companies/outlets remain separate.

Select **Store favorites** above the catalog to browse the list. Search, brand and group filters still apply. Configured quick keys remain available through their existing star button when enabled; removing a shared favorite does not remove a configured quick key.

Offline favorite edits save on this browser before the heart changes. Keep the site's data and return as the same user to synchronize pending work. Offline selling still requires the saved product catalog. Other tills see changes after synchronization; while Sell is open, each till checks periodically and also retries when the session reconnects.

If another till changed the same product, review the store choice and your pending choice:

- **Keep store choice** discards your pending edit.
- **Apply my choice** resubmits your edit against the current revision. A further conflicting change will ask again.

A refused change, such as a product no longer available at the register, shows its error and **Discard favorite change**. Other products can still synchronize. Browser storage errors leave the heart unchanged and show the error.

## Interaction effects

Binary sound, invoice scanning and messaging settings use spring switches. Segmented controls glide between selections. Selected primary buttons respond to mouse hover while their hit areas remain stationary. Menus open and close from the trigger corner and stay within the viewport.

Initial catalog loading shows skeleton cards, then a directional reveal when products arrive. Existing products stay visible during background refresh and loading more. Invoice scanning shows actual upload progress, followed by **Reading invoice…** while the server processes the document. **Open file** appears when scanning succeeds and a local preview exists; the original preview remains accessible separately.

Sound volume and label zoom show value bubbles while adjusting. Favorite hearts fill with orange liquid. System reduced-motion preferences remove decorative motion while preserving every action and status.

Sale deletion retains its eligibility, reason, exact invoice and payment acknowledgment checks. Hold the final button with a pointer, Space or Enter until completion. Releasing early cancels and drains the fill; losing focus or hiding the page also cancels. Native server permissions remain authoritative.

## Verification

Use `node pos-motion-browser-check.mjs` from frontend for responsive screenshots, checkout shortcut, persistent offline favorites, two-tab edits, conflicts, hold cancellation and keyboard completion, tabs, search, progress states, menu lifecycle and reduced-motion checks. Use `python scripts/test_favorites.py` for standalone endpoint permission, catalog eligibility, migration, idempotency, revision and tombstone checks. These use synthetic data and framework stubs; they do not post or delete live transactions.

Production builds include POS, reporting dashboard and inventory dashboard. Run the existing promotion engine/parity checks alongside the focused checks. Live migration, concurrent database writes, outlet permissions and invoice scanning against the configured service need deployment smoke testing.

![Desktop POS with synthetic products](screenshots/pos-motion/desktop.png)

![Mobile POS with totals and Pay visible](screenshots/pos-motion/mobile.png)

Verified for this change: 11 favorite endpoint tests, 41 promotion engine tests, 23 browser promotion parity scenarios, the shift schedule checks, the POS motion/offline/cart-image/descriptive-card browser suite, sale deletion regression, invoice scanning upload/error/retry regression, and payment layout checks across nine desktop/mobile/landscape sizes. All passed. Production POS, dashboard and inventory bundles rebuilt; version and release IDs verified.

Primary action labels retain their theme foreground during hover, press and focus, including the moving Pay background. Disabled buttons retain opaque muted labels. Lime glass uses dark olive text on bright lime fills. Keyboard focus uses a contrasting accent outline.

## Automatic receipt switch

Use the printer-icon **Auto print** spring switch beside Gift or on Payment. Both show the same browser/POS Profile preference, starting in Manual print: Off until this till explicitly opts in. Off suppresses automatic receipts for future completed sales; manual Print remains available. Turning off does not cancel a job already sent or change cash-drawer behavior.

If ESAFE Printer Manager is disconnected, enabling opens setup help and stays off. Start the manager, install its certificate through native Settings, select **Connect and enable**, and approve the website and browser local-network prompt. POS Printing must already have silent printing enabled and an approved receipt-printer assignment; ask a manager to configure these if needed. Cancel or Escape leaves the preference unchanged. No test receipt is sent by the toggle.

Complete Sale fills from 0–100% as split payments and loyalty cover the sale. During saving it becomes a slim moving bar without a percentage, then shows 100% saved and opens the receipt on success. If saving fails, the payment screen returns with tenders intact.

## Receipt workspace

The wide completion screen fits the receipt on the left and keeps Print beside it. Paper-feed motion follows print preparation/submission and respects reduced motion; printer job status reports the actual result. The preview fit never shrinks the print source. Use the right tabs for WhatsApp, Send e-invoice, Customer and More. Long advanced panels can scroll independently.

WhatsApp desktop prepares the reviewed mobile number, message and e-invoice link in the installed app. Windows may request permission. Review and press Send there; POS cannot confirm app delivery or attach a PNG through this text handoff. Use the web fallback, copy action or existing image/API tools when needed.

Online submitted receipts show a QR for the existing protected e-invoice URL. The QR also appears in PDF/browser prints and shared receipt images. Existing expiration/access rules apply. Queued offline receipts get no public link until synchronized and reopened.

The basket has its own accent edge and fill in every theme, with red line amounts and totals. Click an item card to open its left drawer; the selected row stays highlighted. Done, Escape and outside click dismiss it. Theme selection is in Tools and synchronizes with the paired customer display. Pay transforms from its button into the central dialog; reduced motion skips this transition. The logo is highlighted and the menu toggle sits at its bottom edge.

The switch states are explicit: **Manual print: Off** leaves receipt paper printing to the Print receipt button after the sale. **Auto print: On** requests automatic printing after a successful sale. Existing saved choices remain; a new till never opts in just because the outlet default is enabled.

In Printing → Receipt, the designer can hide/show the e-invoice QR and set its size from 20–48 mm, with a 32 mm default and an available-width cap. Save for all receipts or a selected outlet. The built-in preview, PDF/browser output and images use the saved design. Invoice-link sharing stays available when the printed QR is off.

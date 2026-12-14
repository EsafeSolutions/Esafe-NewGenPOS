# Stock expiry management

Expiry is stored on the native ERPNext **Batch**, so deliveries of the same product can have different dates. No separate expiry ledger or product-wide expiry date is introduced.

## Set up and receive

1. In ERPNext Item, enable **Has Batch No** and **Has Expiry Date** for products requiring expiry control. Configure these before receiving stock. Convert existing untracked stock through an administrator-reviewed native stock workflow; changing the flags on stock with history is not a POS migration feature.
2. In **Buying → New purchase invoice**, select the product and enter its batch number, manufacturing date and expiry date. Add the same product again to enter another batch. Each line receives one batch. The purchase invoice posts stock and the supplier payable together.
3. Alternatively, use **Items & stock → Inventory & transfers → Add to warehouse** and supply the batch and dates when posting a Material Receipt. Do not receive the same goods again through Buying.

Expiry is mandatory when the Item requires it. Manufacturing date is optional and defaults to the receipt posting date for a new batch. Already expired batches, manufacturing dates after receipt, and expiry before manufacturing are rejected. An expiry equal to the posting date is valid through that date, using the site's calendar. Existing batch dates are checked rather than silently overwritten. New batches require native Batch create permission; managers receive read/write/create after migration. Staff retain their existing POS receiving/buying capability and native document requirements.

Buying remains online and company-currency only; serialized goods now accept per-unit serial entry alongside batch dates. Order/receipt-linked purchasing and supplier returns continue through ERPNext. See [warranties in POS and B2B](warranties.md). Date fields are included in existing request fingerprints, so changing dates cannot reuse an earlier posting request.

## Review and maintain

Open **Items & stock → Stock expiry**. The report lists dated batches with positive on-hand quantities in accessible warehouses, earliest expiry first. It distinguishes **Expired**, **Expiring soon**, and **Valid**. Set a warning period (default 30 days), press Refresh, and filter by status. Load more batches to continue beyond the first 100 batches; a page can contain no positive stock and still offer more. Reports use native batch quantities, including expired stock, and are online only. On-hand stock can differ from sellable stock because open POS sales and reservations hold quantities.

Click a batch number to open its native ERPNext record and correct dates with Batch write permission. Native record permissions and validation apply. Changes affect the batch wherever used. Undated batches are outside this dated-stock report; enable expiry on the item and complete existing batch dates before selling them. The sale checks reject missing expiry for items that require it.

Use native Stock Entry transfers to move expired stock to a quarantine warehouse, native purchase returns for supplier returns, and authorized Material Issues for write-offs. Keep the original batch on every movement. Expiry does not automatically write off inventory, alter valuation or notify suppliers/customers.

## Sell and return

Batch-tracked cart lines show a batch selector with available quantity and expiry. The earliest valid expiry is suggested; the cashier must confirm it matches the physical goods. Another valid batch can be selected. A cart line uses one batch and its entire stock-unit quantity must fit that batch; splitting one product across multiple batches within the same POS sale is not yet supported. Use ERPNext for that sale. Batch-tracked product bundles are not supported.

The server validates item/batch identity, required dates, expiry and available stock again during sale construction. Batch row locks serialize POS validation; native ERPNext remains responsible for stock posting and reservations. Before-submit checks also inspect native Serial and Batch Bundles on POS Invoices, Sales Invoices and Delivery Notes. Quantity lookup accommodates legacy numeric and newer row-based native responses. Cashiers receive Batch read access after migration. Batch-tracked sales require a connection and cannot enter the offline queue.

Native returns retain batch identity and are allowed after expiry; the original date remains on the batch and prevents resale. Review expired returns and move them into quarantine. Existing native return accounting and invoice quantity rules remain authoritative. Warranty claim/repair workflows are separate from this stock-expiry addition.

## Verification and rollout

Run the expiry, buying, inventory receipt, sales pricing and return/B2B suites, then `cd frontend; npm run build`. `node expiry-check.mjs` uses Playwright and synthetic API responses to verify the real Vue components and generate [desktop](screenshots/stock-expiry/desktop.png) and [mobile](screenshots/stock-expiry/mobile.png) screenshots. If Playwright is supplied outside frontend dependencies, set `PLAYWRIGHT_MODULE` to its module URL.

Deploy the rebuilt assets and run the site's normal `bench --site <site> migrate` to apply Batch role grants, then restart workers and refresh the POS. No new DocTypes or custom fields are required. Before production use, exercise a purchase, two expiry batches, a transfer, sale, expired rejection, return and shift consolidation on a real site for each deployed ERPNext major version. Local tests use framework stubs and browser fixtures, not a live stock ledger.

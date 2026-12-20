# Buying documents and transaction flow

Available in EsafePOS **8.0.16**. Run the site migration before use.

## Workspaces

- **Supplier accounts** retains stock purchases, supplier balances, payments, returns, cash refunds and credit adjustment.
- **All purchase invoices** lists accessible invoices for every supplier in the current outlet company. Search document/supplier/reference, filter by status and date, and page through fifty records at a time. Drafts, submitted invoices, returns and cancelled documents remain distinguishable.
- **Purchase orders** lists orders with native received and billed percentages.
- **Buying workflow** gives access to installed, permitted Material Requests (Purchase), Requests for Quotation, Supplier Quotations, Purchase Orders, Purchase Receipts, Purchase Invoices, supplier Payment Entries, Landed Cost Vouchers and purchasing Blanket Orders.

The displayed types and actions follow your native ERP permissions. EsafePOS Manager receives read/write/create/submit/print access to these newly exposed transaction types during migration. Cashier permissions do not change. Native user/company restrictions, approval roles, period locks, accounting dimensions and stock validations still apply.

## Follow a transaction

Open a document to see its progress and connected records. Connections come from actual native document references, including item-row references and payment allocations. Other documents from the same supplier are not joined merely because the supplier or date matches.

```mermaid
flowchart LR
    MR[Purchase request] --> RFQ[Request for quotation]
    RFQ --> SQ[Supplier quotation]
    SQ --> PO[Purchase order]
    MR --> PO
    PO --> PR[Purchase receipt]
    PR --> PI[Purchase invoice]
    PO --> PI
    PI --> PE[Supplier payment or credit adjustment]
```

The **Receive, invoice and settle** bar averages those three operational outcomes. Native order received/billed percentages show partial deliveries and billing; settlement uses submitted invoice totals and remaining outstanding amounts. With several connected orders the document percentages are averaged. A direct stock-updating invoice can show received goods without a separate receipt. An advance payment alone does not mean an invoice is settled. Optional requests, enquiries and quotations remain **Not linked** when unused, rather than being falsely marked complete.

For example: an order is 50% received and 40% billed, while its posted invoice is half paid. The bar shows **46.7%**, and those stages remain partial. Returns and cancelled records do not falsely complete purchasing stages.

Click a connected record to inspect it. **Document connections** shows the actual links. Large chains are bounded to sixty readable records, seven traversal levels and 140 reverse-reference queries; a limited-view notice tells you when to open another record to explore further. Journal entries appear as read-only connection nodes; credit allocation details remain available in Supplier accounts.

## Create and process documents

1. Choose a document type and **New …**. Fill the document fields and add rows. Required fields are marked with an asterisk; optional fields appear under **More document details** or **More row details**. Native custom fields appear when their type/permissions are supported.
2. Link searches find permitted records and respect company restrictions. Item/supplier/account names are searchable where the native metadata exposes them. Choose a result to keep its underlying identifier.
3. Use **Recalculate** to ask native controllers for defaults and totals, then **Save draft**. A saved draft does not submit stock or accounting entries.
4. Choose **Submit document**, or the permitted native approval action when a workflow is configured. Save edited fields before submitting. Native errors must be resolved; POS does not bypass them.
5. Submitted requests/enquiries/quotations/orders/receipts offer supported **Create …** next steps. Mapping is rebuilt by the native controller on save, retaining source-row references and remaining quantities.
6. If native permissions allow it, **Cancel document** follows normal linked-document checks. A permitted cancelled document can be amended into a new draft linked to its original. **Print document** opens the native print view for a saved record.
7. **Open supplier account** returns to POS supplier payment, return, refund and credit workflows without opening a native document editor.

### Receive and invoice an order

Open the submitted order, choose **Create purchase receipt**, edit the quantities actually arriving, and save/submit the receipt. Open that receipt and choose **Create purchase invoice**. The invoice keeps the receipt and order references; do not enable Update Stock for goods already received. The server prevents duplicate stock receipt on receipt-linked invoices. Alternatively, use the order's direct invoice mapper where your native buying configuration allows it.

For landed costs, choose the receipt documents and charges, then **Get receipt items and costs**. The native receipt-item loader populates the source items. Changed receipt selections are refreshed before saving; native distribution/account checks remain authoritative.

### Retry and connection loss

If the server response is lost, use **Check document result** before editing or leaving. The request identity recovers the same document/action instead of inserting or submitting it twice. Reload stale drafts before editing; modified checks protect concurrent changes. Unsaved navigation inside Buying prompts before discarding a draft. Reconnecting does not discard the open editor. Documents cannot be posted offline.

## Specialist ERP options

The workspace also discovers permitted Buying-module settings, supplier evaluation/setup pages, subcontracting documents, inventory/pricing/batch/serial tools and relevant query/script reports. These links are explicitly labeled and open the native ERP workspace in a new tab. They are available options, not recreated POS forms. Custom ERP client scripts and specialist browser widgets do not execute in the POS editor; use **Open in ERPNext** on a saved record for native-only actions or configurations that depend on them. Server-side controllers and validations still run for every POS document action.

## Screenshots

- [All purchase invoices, desktop](screenshots/buying-flow/all-invoices-desktop.png) and [mobile](screenshots/buying-flow/all-invoices-mobile.png).
- [Connected order flow, desktop](screenshots/buying-flow/order-flow-desktop.png) and [mobile](screenshots/buying-flow/order-flow-mobile.png).
- [New purchase order, desktop](screenshots/buying-flow/new-order-desktop.png) and [mobile](screenshots/buying-flow/new-order-mobile.png).

## Verification and deployment

Local Python and browser checks use framework fixtures and do not post real stock or accounting. After migration, verify request/quotation/order/receipt/invoice conversions, partial quantities, supplier payment references, approval transitions, landed-cost distribution, cancellation and site-specific custom fields against the site's installed ERPNext version before production rollout.

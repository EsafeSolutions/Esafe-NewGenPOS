# Selling settings

Open **Settings → Selling → Selling rules**, or `/pos#/settings?section=selling`.

**Allow selling below valuation and buying rate** presents ERPNext's shared cost-validation rule in the direction of the action you want:

- **On:** selling below valuation or last buying rate is allowed; ERPNext `Selling Settings.validate_selling_price` is saved as `0`.
- **Off:** ERPNext enforces its purchase/valuation selling-price checks; the native setting is saved as `1`.

Change the checkbox, then choose **Save selling rule**. ERPNext uses one shared flag for both checks; these are not two independently configurable controls. The setting applies to all companies and outlets, including ERPNext shift posting. It does not change item costs, Item Prices, quantities or already submitted sales. Saved errors from prior shift attempts need a fresh closing retry to obtain the current result. Other native or custom validations can still reject a sale or closing.

The control requires a manager with native **Selling Settings** write permission and a connection. It uses the existing permission checks, stale-value comparison, singleton row lock, native save, cache clearing and audit entry. A concurrent change requires Refresh before saving again. No value is changed merely by opening the page.

**Automatic item price updates** is a separate control on this page. It changes ERPNext Stock Settings and has its own save button; it does not control selling below cost. The General **Save Settings** button is omitted here because these native controls save independently.

The **Selling** category also contains Payments and delivery, Returns and refunds, Holds and deposits, Sales on account, Promotions, Bundles, Price Books and Cashback, when the user has access. Till and checkout contains Features and Shift Management. Product image search and Invoice scanning are under Products and purchasing. Customer, finance, staff and system categories retain their own destinations. Search still filters translated category and destination names.

The validation-oriented control in failed-closing help keeps its existing wording: **Validate selling price against cost**. There, validation **Off** has the same meaning as the new **Allow** control **On**. Both read and write the same ERPNext setting.

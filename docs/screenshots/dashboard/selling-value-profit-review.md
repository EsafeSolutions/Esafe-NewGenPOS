# Stock selling value and Accounting profit — 2026-12-13

Extended the existing approved dashboard card, filter, Expand and record-list patterns. No new visual system or schema was introduced.

- Stock selling value uses a full-width teal total in Quick Check and Stock. The price-list selector uses the existing filter control. The expanded list shows live quantities, stock units, selling rates and values. Synthetic Retail→Wholesale selection changed the fixture total from LKR 234,600 to LKR 187,680, with corresponding row rates/values.
- Accounting's first cards now show Income, Cost of goods sold, Other expenses and posted Net profit. Gross profit and expenses by account use existing expandable list/bar patterns. Existing receivable/payable and cash/bank cards remain below them.
- Expanded net profit shows positive income and negative expense contributions. The fixture reconciles LKR 10,000 income − 3,000 cost − 1,500 other expenses = LKR 5,500 posted net profit. Expense expansion, Account selector and the new guide topic were checked.
- Screens were checked at 390×844, 320×740 and 1280×900. No horizontal overflow at 320 pixels or browser console errors were observed. Rounded corners, palette, typography, bottom navigation and accessible control labels retain the existing design.

Evidence: [selling value, desktop](selling-value-expanded-desktop.jpg), [selling value, mobile](selling-value-expanded-mobile.jpg), [Accounting, desktop](profit-expenses-desktop.jpg), [Accounting, mobile](profit-expenses-mobile.jpg), [expanded net profit](net-profit-expanded-mobile.jpg). Images contain synthetic QA data only.

Verification: full production build plus final dashboard rebuild; 139 dashboard/inventory/closing/buying backend tests; Python 3.7 parsing and whitespace checks. Tests cover live positive quantities, missing prices/permissions, source-list access, signed income/expense reversals, loss, profit permissions, opening/period-close exclusion, selected-date P&L and current cash dates. Target-bench reconciliation and deployment remain outstanding. No live ERP data was changed.

"""Mobile report boundaries and reconciliation, runnable without a Frappe bench."""
import ast
from collections import defaultdict
from datetime import date
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import Mock, patch


class Row(dict):
    def __getattr__(self, key):
        return self.get(key)

    def __setattr__(self, key, value):
        self[key] = value


class DashboardDataTests(unittest.TestCase):
    def setUp(self):
        self.frappe = Mock()
        self.frappe.PermissionError = PermissionError
        self.frappe.throw.side_effect = lambda message, kind=ValueError: self.fail_with(message, kind)
        self.frappe._dict = Row
        self.frappe.has_permission.return_value = True
        self.frappe.get_meta.return_value.has_field.return_value = True
        self.ns = {"frappe": self.frappe, "_": lambda text: text, "defaultdict": defaultdict,
                   "cint": lambda v: int(v or 0), "flt": lambda v: float(v or 0), "nowdate": lambda: "2026-12-10", "PAGE": 20, "SCAN_LIMIT": 50000}
        tree = ast.parse(Path(__file__).with_name("dashboard_data.py").read_text())
        funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        exec(compile(ast.Module(body=funcs, type_ignores=[]), "dashboard_data.py", "exec"), self.ns)
        self.selling_value = self.ns["_stock_selling_value"]
        self.ns["_stock_selling_value"] = lambda *a: self.ns["_panel"]("stock_selling_value", "Stock selling value", [], value="Not available", unit="text")
        self.ctx = dict(company="Shop", profile=None, profiles=[], from_date="2026-12-01", to_date="2026-12-31", currency="LKR", profit=False,
                        source="all", party="", warehouse="", search="", status="", date_type="cheque_date", due="")
        self.reports = ModuleType("esafepos.api.reports")
        self.reports._period = lambda start, end: (date.fromisoformat(start), date.fromisoformat(end))
        self.reports._payments = Mock(return_value=[])
        self.reports._line_discounts = Mock(return_value={})
        self.catalog = ModuleType("esafepos.api.catalog")
        self.catalog.internal_item_codes = lambda: {"INTERNAL"}
        self.catalog._POS_HELD_SQL = "select pending {sales_only} where warehouse=%(warehouse)s"
        self.compat = ModuleType("esafepos.erpnext_compat")
        self.compat.returns_held_until_posted = lambda: False
        self.register = ModuleType("esafepos.api.register")
        self.register.CLOSING_LOCK = "closing"
        self.modules = patch.dict(sys.modules, {"esafepos.api.reports": self.reports, "esafepos.api.catalog": self.catalog, "esafepos.erpnext_compat": self.compat, "esafepos.api.register": self.register})
        self.modules.start()
        self.addCleanup(self.modules.stop)

    @staticmethod
    def fail_with(message, kind):
        raise kind(message)

    def test_permission_aware_scan_reads_every_page(self):
        self.frappe.get_list.side_effect = [[Row(name=str(i)) for i in range(500)], [Row(name="last")]]
        rows = self.ns["_scan"]("Sales Invoice", {"company": "Shop"}, ["name"])
        self.assertEqual(len(rows), 501)
        self.assertEqual(self.frappe.get_list.call_args.kwargs["limit_start"], 500)
        self.frappe.get_all.assert_not_called()

    def test_scan_refuses_partial_totals(self):
        self.ns["SCAN_LIMIT"] = 1
        self.frappe.get_list.return_value = [Row(name="a"), Row(name="b")]
        with self.assertRaisesRegex(ValueError, "Too many records"):
            self.ns["_scan"]("Purchase Invoice", {}, ["name"])

    def test_documents_combine_erp_and_pos_without_consolidated_copy(self):
        self.frappe.get_list.return_value = [Row(name="ERP", posting_date="2026-12-10", customer="C", base_net_total=100),
                                             Row(name="COPY", posting_date="2026-12-10", is_consolidated=1, base_net_total=100),
                                             Row(name="POS", posting_date="2026-12-10", pos_profile="Till", base_net_total=50)]
        docs = self.ns["_documents"](self.ctx, "Sales Invoice", "customer")
        self.assertEqual([r["name"] for r in docs], ["ERP", "POS"])
        self.assertEqual(sum(r["amount"] for r in docs), 150)
        self.assertEqual({r["source"] for r in docs}, {"ERP", "POS"})
        ctx = dict(self.ctx, source="erp")
        self.assertEqual([r["name"] for r in self.ns["_documents"](ctx, "Sales Invoice", "customer")], ["ERP"])

    def test_document_filters_are_sent_to_native_permission_query(self):
        self.frappe.get_list.return_value = []
        self.ns["_documents"](dict(self.ctx, profile="Till", party="Supplier A"), "Purchase Invoice", "supplier")
        filters = self.frappe.get_list.call_args.kwargs["filters"]
        self.assertEqual(filters["company"], "Shop")
        self.assertEqual(filters["supplier"], "Supplier A")
        self.assertEqual(filters["esafepos_buying_profile"], "Till")
        self.assertEqual(filters["docstatus"], 1)

    def test_erp_only_reader_can_see_consolidated_invoice_once(self):
        self.frappe.has_permission.side_effect = lambda dt, action: dt != "POS Invoice"
        self.frappe.get_list.return_value = [Row(name="MERGED", posting_date="2026-12-10", customer="C", currency="LKR", is_consolidated=1, base_net_total=100)]
        docs = self.ns["_documents"](self.ctx, "Sales Invoice", "customer")
        self.assertEqual(len(docs), 1)
        self.assertEqual(docs[0]["source"], "POS")

    def test_b2b_register_link_is_included_without_guessing_owner(self):
        self.frappe.get_list.return_value = []
        self.ns["_documents"](dict(self.ctx, profile="Till"), "Sales Invoice", "customer")
        self.assertEqual(self.frappe.get_list.call_args.kwargs["or_filters"], {"pos_profile": "Till", "esafepos_b2b_profile": "Till"})
        self.assertEqual(self.ns["_origin"]({"esafepos_b2b_profile": "Till"}, "Payment Entry"), "POS")

    def test_base_sales_amount_keeps_company_currency(self):
        self.frappe.get_list.return_value = [Row(name="USD-INVOICE", posting_date="2026-12-10", customer="C", currency="USD", base_net_total=30000)]
        row = self.ns["_documents"](self.ctx, "Sales Invoice", "customer")[0]
        self.assertEqual(row["currency"], "LKR")
        self.assertEqual(row["document_currency"], "USD")
        self.assertEqual(row["amount"], 30000)

    def test_outstanding_already_in_company_account_currency_is_not_converted_twice(self):
        self.frappe.get_list.return_value = [Row(name="USD-INVOICE", posting_date="2026-12-10", customer="C", currency="USD", party_account_currency="LKR", conversion_rate=300, outstanding_amount=30000)]
        panel = self.ns["_balances"](self.ctx, "Customer")
        self.assertEqual(panel["value"], 30000)
        self.assertEqual(panel["rows"][0]["currency"], "LKR")

    def test_hourly_chart_keeps_negative_returns(self):
        rows = [dict(date="2026-12-10", posting_time="8:20:00", amount=100), dict(date="2026-12-10", posting_time="8:50:00", amount=-20), dict(date="2026-12-10", posting_time="10:00:00", amount=10)]
        self.assertEqual(self.ns["_trend"](rows, True), [dict(date="08:00", amount=80), dict(date="10:00", amount=10)])

    def test_missing_native_read_access_never_queries_invoice(self):
        self.frappe.has_permission.return_value = False
        self.assertEqual(self.ns["_documents"](self.ctx, "Sales Invoice", "customer"), [])
        self.frappe.get_list.assert_not_called()

    def test_sales_returns_units_and_profit_reconcile(self):
        self.ctx["profit"] = True
        docs = [dict(name="SALE", date="2026-12-10", party="C", amount=100, is_return=0, document_currency="USD", currency="LKR", doctype="Sales Invoice"),
                dict(name="RETURN", date="2026-12-10", party="C", amount=-20, is_return=1, document_currency="USD", currency="LKR", doctype="Sales Invoice")]
        for doc in docs:
            doc["source"] = "ERP"
        self.ns["_documents"] = lambda ctx, dt, party: docs if dt == "Sales Invoice" else []
        self.ns["_children"] = lambda dt, parents, fields: [Row(parent="SALE", item_code="Rice", item_name="Rice", qty=2, stock_qty=2, stock_uom="bags", base_net_amount=100, warehouse="Store"), Row(parent="RETURN", item_code="Rice", item_name="Rice", qty=-1, stock_qty=-1, stock_uom="bags", base_net_amount=-20, warehouse="Store")] if parents else []
        def cost(lines):
            for line in lines:
                line.cost = 60 if line.parent == "SALE" else -10
                line.estimated = False
        self.reports._cost = cost
        panels = {p["key"]: p for p in self.ns["_sales"](self.ctx)}
        self.assertEqual(panels["sales"]["value"], 100)
        self.assertEqual(panels["returns"]["value"], 20)
        self.assertEqual(panels["net_sales"]["value"], 80)
        self.assertEqual(panels["items_sold"]["value"], "2 bags")
        self.assertEqual(panels["profit"]["value"], 30)
        self.assertEqual(self.reports._payments.call_args.args[0][0].currency, "USD")

    def test_cheque_date_does_not_imply_clearance_and_undated_remain(self):
        rows = [dict(name="a", cheque_date="2026-12-09", status="Received", source="POS"),
                dict(name="b", cheque_date="2026-12-09", status="Cleared", source="ERP"),
                dict(name="c", cheque_date=None, status="Received", source="POS")]
        self.assertEqual(len(self.ns["_filter_cheques"](rows, self.ctx)), 3)
        past = self.ns["_filter_cheques"](rows, dict(self.ctx, due="past"))
        self.assertEqual([r["name"] for r in past], ["a"])
        self.assertEqual(past[0]["status"], "Received")

    def test_cheque_filter_uses_selected_date_not_received_date(self):
        row = dict(name="a", cheque_date="2027-01-05", received_date="2026-12-08", source="POS", status="Received")
        self.assertEqual(self.ns["_filter_cheques"]([row], self.ctx), [])
        self.assertEqual(len(self.ns["_filter_cheques"]([row], dict(self.ctx, date_type="received_date"))), 1)

    def test_cheque_totals_keep_currencies_and_states_separate(self):
        self.ns["_cheques"] = Mock(return_value=[dict(amount=10, currency="USD", status="Received"), dict(amount=20, currency="LKR", status="Cleared"), dict(amount=30, currency="LKR", status="Returned")])
        panel = self.ns["_cheque_panel"](self.ctx, "received")
        self.assertIn("USD 10.00", panel["value"])
        self.assertIn("LKR 20.00", panel["value"])
        self.assertNotIn("LKR 50", panel["value"])
        self.assertEqual(len(panel["cheque_totals"]), 3)

    def test_current_stock_accounts_for_pending_sales_and_missing_bins(self):
        def scan(dt, filters, fields):
            if dt == "Warehouse": return [Row(name="Store")]
            if dt == "Item": return [Row(name="Rice", item_name="Rice", stock_uom="Bag"), Row(name="Milk", item_name="Milk", stock_uom="Pack")]
            return []
        self.ns["_scan"] = scan
        self.frappe.get_all.side_effect = lambda dt, **kw: [Row(item_code="Rice", warehouse="Store", actual_qty=10)] if dt == "Bin" else []
        self.frappe.db.sql.return_value = [Row(item_code="Rice", qty=3)]
        panels, wh = self.ns["_stock_snapshot"](self.ctx)
        live = next(p for p in panels if p["key"] == "available")
        self.assertEqual(live["rows"][0]["available"], 7)
        empty = next(p for p in panels if p["key"] == "out_of_stock")
        self.assertEqual([r["name"] for r in empty["rows"]], ["Milk"])
        # After closing, Bin reduces and pending disappears: same live result.
        self.frappe.get_all.side_effect = lambda dt, **kw: [Row(item_code="Rice", warehouse="Store", actual_qty=7)] if dt == "Bin" else []
        self.frappe.db.sql.return_value = []
        again, _ = self.ns["_stock_snapshot"](self.ctx)
        self.assertEqual(again[0]["rows"][0]["available"], 7)

    def test_pending_stock_query_failure_is_not_hidden(self):
        self.ns["_scan"] = lambda dt, f, fields: [Row(name="Store")] if dt == "Warehouse" else []
        self.frappe.db.sql.side_effect = RuntimeError("database unavailable")
        with self.assertRaises(RuntimeError):
            self.ns["_stock_snapshot"](self.ctx)

    def test_pending_returns_restore_live_stock(self):
        self.ns["_scan"] = lambda dt, f, fields: [Row(name="Store")] if dt == "Warehouse" else [Row(name="Milk", item_name="Milk", stock_uom="Pack")] if dt == "Item" else []
        self.frappe.get_all.side_effect = lambda dt, **kw: [Row(item_code="Milk", warehouse="Store", actual_qty=0)] if dt == "Bin" else []
        self.frappe.db.sql.return_value = [Row(item_code="Milk", qty=-2)]
        panels, _ = self.ns["_stock_snapshot"](self.ctx)
        self.assertEqual(panels[0]["rows"][0]["available"], 2)
        self.assertEqual(panels[1]["value"], 0)

    def test_customer_cheque_clearance_payment_is_not_counted_twice(self):
        self.ns["_journal_payments"] = lambda *a, **kw: []
        self.ns["_documents"] = lambda *a: []
        def scan(dt, filters, fields, *args):
            if dt == "EsafePOS Customer Cheque":
                return [Row(name="CQ", customer="C", amount=100, currency="LKR", status="Cleared", cheque_date="2026-12-10", payment_entry="PAY-1")]
            if dt == "Payment Entry":
                return [Row(name="PAY-1", party="C", mode_of_payment="Cheque", base_received_amount=100, reference_date="2026-12-10")]
            return []
        self.ns["_scan"] = scan
        self.frappe.get_all.return_value = [Row(name="Cheque")]
        rows = self.ns["_cheques"](self.ctx, "received")
        self.assertEqual([r["name"] for r in rows], ["CQ"])
        self.assertEqual(sum(r["amount"] for r in rows), 100)

    def test_stock_snapshot_cannot_overlap_shift_closing(self):
        self.frappe.db.sql.return_value = [(0,)]
        self.ns["_stock_snapshot"] = Mock()
        with self.assertRaisesRegex(ValueError, "Shift closing"):
            self.ns["_stock"](self.ctx)
        self.ns["_stock_snapshot"].assert_not_called()

    def test_stock_snapshot_releases_closing_lock_after_failure(self):
        self.frappe.db.sql.return_value = [(1,)]
        self.ns["_stock_snapshot"] = Mock(side_effect=RuntimeError("offline"))
        with self.assertRaises(RuntimeError):
            self.ns["_stock"](self.ctx)
        self.assertIn("release_lock", self.frappe.db.sql.call_args.args[0])

    def test_summary_and_detail_totals_match_beyond_first_page(self):
        docs = [dict(name=str(i), date="2026-12-10", amount=i, party="Supplier A") for i in range(27)]
        self.ns["_buying"] = lambda ctx: [self.ns["_panel"]("purchases", "Purchases", docs)]
        self.ns["_balances"] = lambda *a: None
        self.ns["_collections"] = lambda *a: None
        self.frappe.has_permission.return_value = False
        config = {"profiles": [], "access": {"profit": False}}
        args = [config, "buying", "Shop", None, "2026-12-01", "2026-12-31", "all", "", "", "", "", "cheque_date", ""]
        overview = self.ns["report"](*(args + ["", 0]))
        first = self.ns["report"](*(args + ["purchases", 0]))["detail"]
        second = self.ns["report"](*(args + ["purchases", 20]))["detail"]
        self.assertEqual(overview["panels"][0]["value"], first["value"])
        self.assertEqual(first["value"], sum(r["amount"] for r in first["rows"] + second["rows"]))
        self.assertEqual(first["total"], 27)
        self.assertTrue(first["has_more"])
        self.assertFalse(second["has_more"])

    def test_accounting_register_scope_does_not_leak_company_gl(self):
        panels, notices = self.ns["_accounting"](dict(self.ctx, profile="Till"))
        self.assertEqual(panels, [])
        self.assertTrue(notices)
        self.frappe.get_list.assert_not_called()

    def test_selling_value_uses_live_positive_stock_and_reports_missing_prices(self):
        inventory = ModuleType("esafepos.api.inventory_dashboard")
        inventory._prices = Mock(return_value={"prices": {"Rice": 100}})
        self.ns["_scan"] = lambda *a: [Row(name="Retail")]
        self.ctx["price_list"] = "Retail"
        self.frappe._dict = lambda **kwargs: Row(kwargs)
        rows = [dict(name="Rice", available=7, warehouse="Store"), dict(name="Tea", available=-2, warehouse="Store"), dict(name="Milk", available=3, warehouse="Store")]
        with patch.dict(sys.modules, {"esafepos.api.inventory_dashboard": inventory}):
            panel = self.selling_value(self.ctx, rows, [Row(name="Rice", stock_uom="Bag"), Row(name="Milk", stock_uom="Pack")])
        self.assertEqual(panel["value"], 700)
        self.assertEqual(panel["total"] if "total" in panel else len(panel["rows"]), 2)
        self.assertIn("1 of 2", panel["note"])
        self.assertIsNone(panel["rows"][1]["amount"])

    def test_selling_value_denies_unreadable_price_list(self):
        self.ctx["price_list"] = "Private"
        self.ns["_scan"] = lambda *a: [Row(name="Retail")]
        with self.assertRaises(PermissionError):
            self.selling_value(self.ctx, [], [])

    def test_selling_value_no_price_permission_is_unavailable_not_zero(self):
        self.frappe.has_permission.return_value = False
        panel = self.selling_value(self.ctx, [], [])
        self.assertEqual(panel["value"], "Not available")
        self.assertEqual(panel["unit"], "text")

    def test_posted_profit_excludes_closing_opening_and_balance_sheet(self):
        ctx = dict(self.ctx, profit=True)
        accounts = {"Sales": Row(root_type="Income", report_type="Profit and Loss"), "COGS": Row(root_type="Expense", report_type="Profit and Loss", account_type="Cost of Goods Sold"), "Rent": Row(root_type="Expense", report_type="Profit and Loss"), "Cash": Row(root_type="Asset", report_type="Balance Sheet")}
        rows = [dict(account="Sales", debit=0, credit=1000), dict(account="Sales", debit=100, credit=0), dict(account="COGS", debit=400, credit=0), dict(account="Rent", debit=150, credit=0), dict(account="Rent", debit=0, credit=20), dict(account="Cash", debit=500, credit=0), dict(account="Sales", debit=0, credit=5000, voucher_type="Period Closing Voucher"), dict(account="Rent", debit=9000, credit=0, is_opening="Yes")]
        panels = {p["key"]: p for p in self.ns["_profit_expenses"](ctx, rows, accounts, [])}
        self.assertEqual(panels["income"]["value"], 900)
        self.assertEqual(panels["cost_of_goods"]["value"], 400)
        self.assertEqual(panels["other_expenses"]["value"], 130)
        self.assertEqual(panels["posted_gross_profit"]["value"], 500)
        self.assertEqual(panels["net_profit"]["value"], 370)
        self.assertEqual(sum(r["amount"] for r in panels["net_profit"]["rows"]), 370)

    def test_net_loss_remains_negative_and_profit_permission_is_enforced(self):
        accounts = {"Rent": Row(root_type="Expense", report_type="Profit and Loss")}
        rows = [dict(account="Rent", debit=150, credit=0)]
        panels = {p["key"]: p for p in self.ns["_profit_expenses"](dict(self.ctx, profit=True), rows, accounts, [])}
        self.assertEqual(panels["net_profit"]["value"], -150)
        denied = {p["key"]: p for p in self.ns["_profit_expenses"](dict(self.ctx, profit=False), rows, accounts, [])}
        self.assertNotIn("net_profit", denied)
        self.assertIn("other_expenses", denied)

    def test_accounting_period_profit_and_current_cash_use_distinct_dates(self):
        rows = [Row(name="old", posting_date="2026-11-30", account="Sales", debit=0, credit=500),
                Row(name="sale", posting_date="2026-12-10", account="Sales", debit=0, credit=100),
                Row(name="rent", posting_date="2026-12-10", account="Rent", debit=30, credit=0),
                Row(name="cash", posting_date="2026-12-10", account="Cash", debit=70, credit=0),
                Row(name="future-cash", posting_date="2026-12-20", account="Cash", debit=900, credit=0)]
        accounts = [Row(name="Sales", root_type="Income", report_type="Profit and Loss"), Row(name="Rent", root_type="Expense", report_type="Profit and Loss"), Row(name="Cash", account_type="Cash", root_type="Asset", report_type="Balance Sheet")]
        calls = []
        def scan(dt, filters, fields):
            calls.append((dt, filters))
            return rows if dt == "GL Entry" else accounts
        self.ns["_scan"] = scan
        panels, _ = self.ns["_accounting"](dict(self.ctx, profit=True))
        panels = {p["key"]: p for p in panels}
        self.assertEqual(panels["net_profit"]["value"], 70)
        self.assertEqual(panels["cash"]["value"], 70)
        self.assertEqual(calls[0][1]["posting_date"], ["<=", "2026-12-31"])


if __name__ == "__main__":
    unittest.main()

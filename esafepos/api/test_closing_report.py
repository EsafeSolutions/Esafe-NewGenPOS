"""Read-only report coverage without requiring a live Frappe site."""
import ast
from datetime import timedelta
import math
from pathlib import Path
import unittest
from esafepos.api import test_closing_repairs as repair_tests


class Row(dict):
    __getattr__ = dict.get


class ClosingReportTests(unittest.TestCase):
    def setUp(self):
        fixture = repair_tests.ClosingRepairTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.item = fixture.item
        self.item.item_name = "Paddy"
        self.item.valuation_rate = 0
        self.invoice = Row(name="INV-1", posting_date="2026-12-02", posting_time="10:00:00", is_return=0)
        self.line = Row(parent="INV-1", item_code="PADDY", item_name="Paddy", warehouse="Shelf", qty=2,
                        base_net_rate=145, conversion_factor=1, allow_zero_valuation_rate=0)
        fixture.frappe.get_list.return_value = [self.invoice]
        fixture.frappe.get_all.side_effect = lambda dt, **kw: [Row(self.line)] if dt == "POS Invoice Item" else []
        self.ns = dict(fixture.ns, timedelta=timedelta, math=math)
        nodes = [node for node in ast.parse(Path(__file__).with_name("closing_report.py").read_text()).body if isinstance(node, ast.FunctionDef)]
        for node in nodes:
            node.decorator_list = []
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "closing_report.py", "exec"), self.ns)

    def inspect(self):
        return self.ns["_inspect_line"](self.line, self.invoice, "Shop", True, True, {}, {})

    def codes(self):
        return {f["code"] for f in self.inspect()["findings"]}

    def report(self):
        return self.ns["get_report"]("REG-3")

    def test_disabled_and_missing_cost_and_stock_reported_together(self):
        self.item.disabled = 1
        self.fixture.stock.return_value = (0, 0)
        self.assertEqual(self.codes(), {"disabled_item", "missing_valuation", "stock_shortage"})

    def test_item_fallback_avoids_false_missing_valuation(self):
        self.item.valuation_rate = 100
        self.fixture.stock.return_value = (0, 0)
        self.assertNotIn("missing_valuation", self.codes())
        self.assertEqual(self.inspect()["effective_rate"], 100)

    def test_rate_and_quantity_are_normalized_to_stock_units(self):
        self.line["conversion_factor"] = 5
        row = self.inspect()
        self.assertEqual(row["selling_rate"], 29)
        self.assertEqual(row["stock_qty"], 10)
        self.fixture.stock.assert_called_with("PADDY", "Shelf", "2026-12-02", "09:59:59", with_valuation_rate=True)

    def test_explicit_zero_cost_and_returns_are_respected(self):
        self.line["allow_zero_valuation_rate"] = 1
        self.invoice["is_return"] = 1
        self.fixture.stock.return_value = (10, 0)
        self.assertNotIn("missing_valuation", self.codes())
        self.assertNotIn("below_valuation", self.codes())

    def test_disabled_price_policy_keeps_below_cost_out_of_report(self):
        self.fixture.policy.validate_selling_price = 0
        self.assertEqual(self.report()["rows"], [])

    def test_native_permissions_and_outlet_scope_are_enforced(self):
        self.fixture.permissions.is_manager.return_value = False
        with self.assertRaises(PermissionError):
            self.report()
        self.fixture.permissions.is_manager.return_value = True
        self.fixture.permissions.assert_outlet.side_effect = PermissionError
        with self.assertRaises(PermissionError):
            self.report()
        self.fixture.frappe.get_list.assert_not_called()

    def test_item_permissions_produce_incomplete_check(self):
        self.item.check_permission.side_effect = PermissionError
        self.assertEqual(self.codes(), {"item_unreadable"})
        self.fixture.stock.assert_not_called()

    def test_stock_capability_is_required_to_reveal_historical_balances(self):
        self.fixture.permissions.allowed.return_value = False
        report = self.report()
        self.assertEqual(report["rows"][0]["findings"][0]["severity"], "unchecked")
        self.assertIsNone(report["rows"][0]["historical_qty"])
        self.fixture.stock.assert_not_called()

    def test_failed_lookup_does_not_abort_or_claim_clean_scan(self):
        self.fixture.stock.side_effect = RuntimeError("Unavailable")
        self.assertIn("stock_check_failed", self.codes())

    def test_missing_item_and_invalid_warehouse_have_native_repair_targets(self):
        self.fixture.frappe.db.exists.return_value = False
        row = self.inspect()
        self.assertEqual(row["findings"][0]["code"], "missing_item")
        self.assertEqual(row["findings"][0]["doctype"], "Item")
        self.fixture.frappe.db.exists.return_value = True
        self.fixture.warehouse.company = "Different Company"
        row = self.inspect()
        self.assertEqual(row["findings"][0]["code"], "invalid_warehouse")
        self.assertEqual(row["findings"][0]["name"], "Shelf")

    def test_policy_access_failure_is_explicitly_incomplete(self):
        self.fixture.policy.check_permission.side_effect = PermissionError
        result = self.report()
        self.assertIsNone(result["selling_price_validation"])
        self.assertEqual(len(result["notes"]), 1)

    def test_return_does_not_report_below_cost_but_disabled_item_is_retained(self):
        self.invoice["is_return"] = 1
        self.item.disabled = 1
        self.assertEqual(self.codes(), {"disabled_item"})

    def test_all_invoices_bundles_and_saved_day_errors_are_included(self):
        self.fixture.frappe.get_list.return_value = [self.invoice, Row(self.invoice, name="INV-2")]
        self.fixture.shift.closing_error = "Latest failure"
        self.fixture.shift.erpnext_days = [repair_tests.Doc(closing_status="Failed", closing_error="Earlier day failure")]
        self.item.disabled = 1
        self.fixture.frappe.get_all.side_effect = lambda dt, **kw: [Row(self.line)] if dt == "POS Invoice Item" else [Row(self.line, parent="INV-2")]
        report = self.report()
        self.assertEqual(report["invoice_count"], 2)
        self.assertEqual({r["invoice"] for r in report["rows"]}, {"INV-1", "INV-2"})
        self.assertEqual({r["source"] for r in report["rows"]}, {"POS Invoice Item", "Packed Item"})
        self.assertEqual(report["saved_errors"], ["Latest failure", "Earlier day failure"])

    def test_report_does_not_mutate_or_submit_records(self):
        self.report()
        self.fixture.entry.insert.assert_not_called()
        self.fixture.entry.submit.assert_not_called()
        self.fixture.frappe.db.commit.assert_not_called()
        self.fixture.ns["audit"].log.assert_not_called()


if __name__ == "__main__":
    unittest.main()

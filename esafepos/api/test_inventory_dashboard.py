"""Inventory valuation safeguards, runnable without an ERPNext bench."""
import ast
import hashlib
import json
import math
from datetime import datetime
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4


class Row(dict):
    __getattr__ = dict.__getitem__


class InventoryDashboardTests(unittest.TestCase):
    def setUp(self):
        self.frappe = Mock()
        self.frappe.PermissionError = PermissionError
        self.frappe.throw.side_effect = self.throw
        self.frappe.session.user = "manager@example.test"
        self.frappe._dict = lambda **kwargs: Row(kwargs)
        self.frappe.parse_json = json.loads
        self.frappe.has_permission.return_value = True
        self.permissions = Mock()
        self.permissions.can_see_profit.return_value = True
        self.permissions.is_manager.return_value = True
        self.profile = SimpleNamespace(name="Till", company="Shop", selling_price_list="Retail")
        self.ns = {"frappe": self.frappe, "_": lambda text: text, "permissions": self.permissions,
            "cint": lambda v: int(v or 0), "flt": lambda v, p=None: round(float(v or 0), p) if p is not None else float(v or 0),
            "nowdate": lambda: "2026-12-07", "getdate": lambda d: datetime.fromisoformat(str(d)).date(),
            "now_datetime": lambda: datetime(2026, 12, 7, 10), "math": math, "hashlib": hashlib,
            "json": json, "uuid4": uuid4, "PAGE_SIZE": 50, "MAX_ADJUSTMENTS": 100, "PREVIEW_TTL": 900,
            "_can_view_stock": Mock(return_value=True), "_can_adjust_stock": Mock(return_value=True),
            "_profile": Mock(return_value=self.profile), "_warehouses": Mock(return_value=["Shelf"]),
            "_stock_item": Mock(), "_require": self.require}
        tree = ast.parse(Path(__file__).with_name("inventory_dashboard.py").read_text())
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        for fn in functions:
            fn.decorator_list = []
        exec(compile(ast.Module(body=functions, type_ignores=[]), "inventory_dashboard.py", "exec"), self.ns)
        self.real_scope = self.ns["_scope"]
        self.stock = ModuleType("esafepos.api.stock_app")
        self.stock._has_workflow = Mock(return_value=False)
        self.stock._unposted = Mock(return_value=[])
        self.stock._refuse_unposted = Mock(side_effect=lambda held: self.throw("Close open shifts", ValueError) if held else None)
        self.register = ModuleType("esafepos.api.register")
        self.register.CLOSING_LOCK = "closing"
        self.audit = ModuleType("esafepos.api.audit")
        self.audit.log = Mock()
        self.currency = ModuleType("esafepos.currency")
        self.currency.company_currency = Mock(return_value="LKR")
        self.currency.list_currency = Mock(return_value="USD")
        self.currency.current_rate = Mock(return_value=300)
        self.erp = ModuleType("erpnext.stock.utils")
        self.erp.get_stock_balance = Mock(return_value=(10, 0))
        self.utils = ModuleType("frappe.utils")
        self.utils.get_datetime = lambda d: datetime.fromisoformat(d)
        modules = {"esafepos.api.stock_app": self.stock, "esafepos.api.register": self.register,
            "esafepos.api.audit": self.audit, "esafepos.currency": self.currency,
            "erpnext.stock.utils": self.erp, "frappe.utils": self.utils}
        self.patcher = patch.dict(sys.modules, modules)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.saved = {}
        self.cache = Mock()
        self.cache.set_value.side_effect = lambda key, value, **kwargs: self.saved.update({key: value})
        self.cache.get_value.side_effect = lambda key: self.saved.get(key)
        self.frappe.cache.return_value = self.cache
        self.item = SimpleNamespace(item_name="Rice", stock_uom="kg", disabled=0,
            is_stock_item=1, has_variants=0, has_serial_no=0, has_batch_no=0,
            check_permission=Mock())
        self.entry = None
        self.frappe.get_doc.side_effect = self.document
        self.frappe.get_cached_value.return_value = "LKR"
        self.frappe.db.sql.return_value = [(1,)]
        self.frappe.db.get_value.side_effect = lambda *a, **k: self.entry.name if self.entry else None
        self.snapshot = {"item_code": "RICE", "item_name": "Rice", "stock_uom": "kg", "warehouse": "Shelf",
            "qty": 10, "old_rate": 0, "ledger": "SLE-1"}
        self.real_snapshot = self.ns["_snapshot"]
        self.ns["_snapshot"] = Mock(side_effect=lambda *a: dict(self.snapshot))
        self.real_prices = self.ns["_prices"]
        self.ns["_prices"] = Mock(return_value={"prices": {"RICE": 100}, "currency": "LKR", "price_list": "Retail"})
        self.row = {"item_code": "RICE", "warehouse": "Shelf", "actual_qty": 10, "valuation_rate": 0}

    @staticmethod
    def throw(message, kind=ValueError):
        raise kind(message)

    @staticmethod
    def require(granted):
        if not granted:
            raise PermissionError("Denied")

    def document(self, value, *args, **kwargs):
        if isinstance(value, dict):
            self.document_data = value
            self.entry = Mock()
            self.entry.name = "pending"
            self.entry.company = value["company"]
            self.entry.remarks = value["remarks"]
            self.entry.doctype = "Stock Reconciliation"
            self.entry.docstatus = 0
            self.entry.insert.side_effect = lambda **opts: setattr(self.entry, "name", opts["set_name"])
            self.entry.submit.side_effect = lambda: setattr(self.entry, "docstatus", 1)
            return self.entry
        return self.entry if value == "Stock Reconciliation" else self.item

    def preview(self, **kwargs):
        return self.ns["preview"](**dict(pos_profile="Till", rows=[self.row], reason="Emergency estimated cost", **kwargs))

    def test_view_requires_cost_and_stock_permissions(self):
        self.assertTrue(self.ns["can_view"]())
        self.permissions.can_see_profit.return_value = False
        self.assertFalse(self.ns["can_view"]())
        with self.assertRaises(PermissionError):
            self.real_scope("Till")

    def test_scope_rejects_foreign_warehouse_and_nonmanager_writes(self):
        with self.assertRaises(PermissionError): self.real_scope("Till", "Other")
        self.permissions.is_manager.return_value = False
        with self.assertRaises(PermissionError): self.real_scope("Till", "Shelf", write=True)

    def test_zero_rate_is_70_percent_of_selling_price_not_of_zero(self):
        result = self.preview()
        row = result["rows"][0]
        self.assertEqual((row["qty"], row["old_rate"], row["new_rate"], row["difference"]), (10, 0, 70, 700))
        self.assertEqual(result["currency"], "LKR")
        self.cache.set_value.assert_called_once()
        self.assertEqual(self.cache.set_value.call_args.kwargs["expires_in_sec"], 900)

    def test_rates_reject_invalid_percentages_nonfinite_and_rounding_to_zero(self):
        for basis, amount in [("selling_percentage", 101), ("selling_percentage", 0), ("manual", -1),
                              ("manual", "nan"), ("manual", "inf"), ("manual", 1e-9), ("bad", 50)]:
            with self.subTest(basis=basis, amount=amount), self.assertRaises(ValueError):
                self.ns["_proposed_rate"](basis, amount, 100)

    def test_manual_rate_does_not_require_a_selling_price(self):
        result = self.preview(basis="manual", amount=42)
        self.assertEqual(result["rows"][0]["new_rate"], 42)
        self.ns["_prices"].assert_not_called()

    def test_missing_price_tracked_and_nonpositive_stock_are_explicit_skips(self):
        self.ns["_prices"].return_value = {"prices": {}}
        result = self.preview()
        self.assertEqual(len(result["skipped"]), 1)
        self.assertEqual(result["rows"], [])
        self.item.has_batch_no = 1
        result = self.preview()
        self.assertIn("tracked", result["skipped"][0]["reason"])
        self.item.has_batch_no = 0
        self.snapshot["qty"] = 0
        self.assertIn("positive", self.preview()["skipped"][0]["reason"])

    def test_stale_table_and_duplicate_rows_are_refused(self):
        self.snapshot["qty"] = 11
        with self.assertRaisesRegex(ValueError, "Stock changed"): self.preview()
        self.snapshot["qty"] = 10
        with self.assertRaisesRegex(ValueError, "only once"):
            self.ns["preview"]("Till", rows=[self.row, self.row], reason="test")

    def test_filters_are_bounded_and_cannot_override_server_pagination(self):
        with self.assertRaisesRegex(ValueError, "filters"):
            self.preview(filters={"limit": 5000})
        self.ns["_rows"] = Mock(return_value=(self.profile, [self.row], True, {}, []))
        with self.assertRaisesRegex(ValueError, "More than 100"):
            self.preview(filters={"valuation": "zero"})
        self.assertEqual(self.ns["_rows"].call_args.kwargs["limit"], 100)

    def test_open_shift_sales_and_workflows_block_preview(self):
        self.stock._has_workflow.return_value = True
        with self.assertRaisesRegex(ValueError, "stock approval"): self.preview()
        self.stock._has_workflow.return_value = False
        self.stock._unposted.return_value = [{"qty": 1}]
        with self.assertRaisesRegex(ValueError, "open shifts"): self.preview()

    def test_submit_preserves_quantity_uses_native_permissions_and_is_idempotent(self):
        token = self.preview()["preview_id"]
        result = self.ns["apply"](token)
        self.assertEqual(self.document_data["items"], [{"item_code": "RICE", "warehouse": "Shelf", "qty": 10, "valuation_rate": 70}])
        self.assertEqual(result["docstatus"], 1)
        self.entry.check_permission.assert_any_call("create")
        self.entry.check_permission.assert_any_call("submit")
        self.frappe.db.commit.assert_called_once()
        again = self.ns["apply"](token)
        self.assertTrue(again["replayed"])
        self.entry.insert.assert_called_once()
        self.entry.submit.assert_called_once()
        self.assertEqual(self.frappe.db.sql.call_args.args[0], "select release_lock(%s)")

    def test_changed_ledger_and_changed_prices_cannot_submit(self):
        token = self.preview()["preview_id"]
        self.snapshot["ledger"] = "SLE-2"
        with self.assertRaisesRegex(ValueError, "after preview"): self.ns["apply"](token)
        self.assertIsNone(self.entry)
        self.frappe.db.rollback.assert_called_once()
        self.snapshot["ledger"] = "SLE-1"
        self.ns["_prices"].return_value = {"prices": {"RICE": 110}, "currency": "LKR", "price_list": "Retail"}
        with self.assertRaisesRegex(ValueError, "Selling prices"): self.ns["apply"](token)
        self.assertIsNone(self.entry)

    def test_expired_cross_user_and_missing_lock_cannot_mutate(self):
        with self.assertRaisesRegex(ValueError, "expired"): self.ns["apply"]("a" * 32)
        token = self.preview()["preview_id"]
        self.frappe.session.user = "other@example.test"
        with self.assertRaisesRegex(ValueError, "expired"): self.ns["apply"](token)
        self.frappe.session.user = "manager@example.test"
        self.frappe.db.sql.return_value = [(0,)]
        with self.assertRaisesRegex(ValueError, "running"): self.ns["apply"](token)
        self.assertIsNone(self.entry)

    def test_submit_failure_rolls_back_and_releases_lock(self):
        token = self.preview()["preview_id"]
        original = self.document
        def doc(*args, **kwargs):
            result = original(*args, **kwargs)
            if isinstance(args[0], dict): result.submit.side_effect = ValueError("Native stock validation")
            return result
        self.frappe.get_doc.side_effect = doc
        with self.assertRaisesRegex(ValueError, "Native stock"): self.ns["apply"](token)
        self.frappe.db.rollback.assert_called_once()
        self.frappe.db.commit.assert_not_called()
        self.assertEqual(self.frappe.db.sql.call_args.args[0], "select release_lock(%s)")

    def test_stock_unit_prices_use_validity_and_company_currency(self):
        self.frappe.get_cached_value.return_value = SimpleNamespace(enabled=1, selling=1)
        def price(uom="kg", value=2, begin=None, end=None):
            return SimpleNamespace(item_code="RICE", uom=uom, price_list_rate=value, valid_from=begin, valid_upto=end)
        self.frappe.get_list.return_value = [price(), price("bag", 50), price(value=9, begin="2027-01-01"), price(value=8, end="2026-01-01")]
        result = self.real_prices(self.profile, {"RICE": self.item})
        self.assertEqual(result["prices"], {"RICE": 600})
        self.assertEqual(result["exchange_rate"], 300)
        self.assertEqual(self.frappe.get_list.call_args.kwargs["filters"]["customer"], ["is", "not set"])

    def test_snapshot_checks_future_entries_and_tracking(self):
        self.frappe.get_list.return_value = [SimpleNamespace(name="future", posting_date="2026-12-08", posting_time="10:00:00")]
        self.ns["_stock_item"].return_value = self.item
        with self.assertRaisesRegex(ValueError, "Future-dated"): self.real_snapshot(self.profile, "RICE", "Shelf")
        self.item.has_serial_no = 1
        with self.assertRaisesRegex(ValueError, "tracked"): self.real_snapshot(self.profile, "RICE", "Shelf")

    def test_missing_exchange_rate_keeps_inventory_readable_without_estimated_prices(self):
        self.frappe.get_cached_value.return_value = SimpleNamespace(enabled=1, selling=1)
        self.currency.current_rate.side_effect = ValueError("Missing exchange")
        self.assertEqual(self.real_prices(self.profile, {"RICE": self.item})["prices"], {})
        self.frappe.clear_last_message.assert_called_once()

    def test_zero_filter_applies_before_pagination_with_accessible_items_only(self):
        item = Row(name="RICE", item_name="Rice", stock_uom="kg", disabled=0, has_serial_no=0, has_batch_no=0)
        bins = [Row(item_code="RICE", warehouse="Shelf", actual_qty=10, valuation_rate=0, stock_value=0) for _ in range(51)]
        self.frappe.get_list.side_effect = lambda doctype, **kwargs: [item] if doctype == "Item" else bins
        _profile, rows, more, _pricing, _stores = self.ns["_rows"]("Till", valuation="zero", start=50)
        self.assertTrue(more)
        self.assertEqual(len(rows), 50)
        args = self.frappe.get_list.call_args.kwargs
        self.assertEqual(args["filters"]["valuation_rate"], ["=", 0])
        self.assertEqual(args["filters"]["warehouse"], ["in", ["Shelf"]])
        self.assertEqual(args["limit_start"], 50)


if __name__ == "__main__":
    unittest.main()

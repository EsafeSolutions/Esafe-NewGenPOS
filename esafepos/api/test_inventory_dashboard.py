"""Inventory valuation safeguards, runnable without an ERPNext bench."""
import ast
import hashlib
import json
import math
from datetime import datetime, timedelta
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4


class Row(dict):
    __getattr__ = dict.__getitem__


class InventoryDashboardTests(unittest.TestCase):
    def test_quantity_addition_reuses_native_stock_guard(self):
        items = ModuleType("esafepos.api.items")
        items.adjust_stock = Mock(return_value={"name": "REC-1"})
        with patch.dict(sys.modules, {"esafepos.api.items": items}):
            result = self.ns["set_item_quantity"]("Till", "RICE", "Shelf", 12, 10, "Counted delivery")
        self.assertEqual(result["name"], "REC-1")
        items.adjust_stock.assert_called_once_with("Till", "RICE", "Shelf", 12, 10, "Counted delivery", valuation_rate=None, include_snapshot=1)

    def test_quantity_addition_requires_manager_and_accessible_warehouse(self):
        items = ModuleType("esafepos.api.items")
        items.adjust_stock = Mock()
        with patch.dict(sys.modules, {"esafepos.api.items": items}):
            self.permissions.is_manager.return_value = False
            with self.assertRaises(PermissionError):
                self.ns["set_item_quantity"]("Till", "RICE", "Shelf", 12, 10, "Count")
            self.permissions.is_manager.return_value = True
            with self.assertRaises(PermissionError):
                self.ns["set_item_quantity"]("Till", "RICE", "Other company", 12, 10, "Count")
        items.adjust_stock.assert_not_called()

    def setUp(self):
        self.frappe = Mock()
        self.frappe.PermissionError = PermissionError
        self.frappe.throw.side_effect = self.throw
        self.frappe.session.user = "manager@example.test"
        self.frappe._dict = lambda **kwargs: Row(kwargs)
        self.frappe.parse_json = json.loads
        self.frappe.has_permission.return_value = True
        self.permissions = Mock()
        self.permissions.assert_outlet = Mock()
        self.permissions.can_see_profit.return_value = True
        self.permissions.is_manager.return_value = True
        self.profile = SimpleNamespace(name="Till", company="Shop", selling_price_list="Retail")
        self.ns = {"frappe": self.frappe, "_": lambda text: text, "permissions": self.permissions,
            "cint": lambda v: int(v or 0), "flt": lambda v, p=None: round(float(v or 0), p) if p is not None else float(v or 0),
            "nowdate": lambda: "2026-12-07", "getdate": lambda d: datetime.fromisoformat(str(d)).date(),
            "now_datetime": lambda: datetime(2026, 12, 7, 10), "math": math, "hashlib": hashlib, "timedelta": timedelta,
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
        self.repairs = ModuleType("esafepos.api.closing_repairs")
        self.repairs._scope = Mock()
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
            "erpnext.stock.utils": self.erp, "frappe.utils": self.utils,
            "esafepos.api.closing_repairs": self.repairs}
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
        self.real_buying = self.ns["_buying_rates"]
        self.buying = {"rates": {"RICE": 82.5}, "sources": {"RICE": {"doctype": "Purchase Invoice", "name": "PI-1", "line": "PI-LINE-1", "rate": 82.5}}, "currency": "LKR"}
        self.ns["_buying_rates"] = Mock(side_effect=lambda *args: json.loads(json.dumps(self.buying)))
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

    def test_missing_item_rates_include_items_without_bins_and_null_defaults(self):
        self.frappe.get_list.return_value = [
            Row(name="A", valuation_rate=0), Row(name="B", valuation_rate=None),
            Row(name="C", valuation_rate=25), Row(name="D", valuation_rate=-1)]
        result = self.ns["missing_item_valuations"]("Till")
        self.assertEqual([item.name for item in result["items"]], ["A", "B", "D"])
        self.assertFalse(result["has_more"])
        self.frappe.get_list.assert_called_once()
        args = self.frappe.get_list.call_args
        self.assertEqual(args.args[0], "Item")
        self.assertNotIn("warehouse", args.kwargs["filters"])
        self.assertNotIn("actual_qty", args.kwargs["filters"])
        self.frappe.db.commit.assert_not_called()

    def test_missing_item_rates_filter_before_pagination(self):
        self.frappe.get_list.return_value = [Row(name="VALID", valuation_rate=100)] + [Row(name=str(i), valuation_rate=0) for i in range(52)]
        result = self.ns["missing_item_valuations"]("Till", start=50)
        self.assertEqual([item.name for item in result["items"]], ["50", "51"])
        self.assertFalse(result["has_more"])
        self.assertTrue(self.ns["missing_item_valuations"]("Till")["has_more"])

    def test_missing_item_rate_search_and_access_are_enforced(self):
        self.frappe.get_list.return_value = []
        self.ns["missing_item_valuations"]("Till", search=" Rice ")
        self.assertEqual(self.frappe.get_list.call_args.kwargs["or_filters"]["item_name"], ["like", "%Rice%"])
        self.permissions.can_see_profit.return_value = False
        self.frappe.get_list.reset_mock()
        with self.assertRaises(PermissionError):
            self.ns["missing_item_valuations"]("Till")
        self.frappe.get_list.assert_not_called()

    def test_missing_item_rate_invalid_search_is_refused(self):
        for value in ([], "x" * 141):
            with self.assertRaises(ValueError):
                self.ns["missing_item_valuations"]("Till", search=value)
        self.frappe.get_list.assert_not_called()

    def recovery(self):
        return {"posting_date": "2026-12-06", "posting_time": "08:59:59",
            "invoices": ["INV-1"], "shifts": ["SHIFT-1"], "pairs": [["RICE", "Shelf"]]}

    def test_recovery_uses_historical_quantity_and_date_with_pending_sales(self):
        context = self.recovery()
        self.ns["_recovery_context"] = Mock(return_value=context)
        self.stock._unposted.return_value = [{"qty": 2}]
        self.snapshot["qty"] = 30  # Today's table quantity is only 10.
        result = self.preview(recover_closing=1)
        self.assertEqual(result["rows"][0]["qty"], 30)
        self.assertEqual(result["difference"], 2100)
        self.assertEqual(result["recovery"], context)
        self.stock._refuse_unposted.assert_not_called()
        self.ns["_snapshot"].assert_called_with(self.profile, "RICE", "Shelf", "2026-12-06", "08:59:59")
        self.ns["apply"](result["preview_id"])
        self.assertEqual(self.document_data["posting_date"], "2026-12-06")
        self.assertEqual(self.document_data["posting_time"], "08:59:59")
        self.assertEqual(self.document_data["items"][0]["qty"], 30)
        self.ns["_recovery_context"].assert_called_with(self.profile, [{"item_code": "RICE", "warehouse": "Shelf"}], lock=True)
        self.stock._refuse_unposted.assert_not_called()

    def test_recovery_rechecks_failed_shifts_before_submitting(self):
        self.ns["_recovery_context"] = Mock(side_effect=[self.recovery(), {**self.recovery(), "invoices": ["INV-2"]}])
        result = self.preview(recover_closing=1)
        with self.assertRaisesRegex(ValueError, "shifts or sales changed"):
            self.ns["apply"](result["preview_id"])
        self.assertIsNone(self.entry)
        self.frappe.db.rollback.assert_called_once()

    def test_recovery_skips_unrelated_rows_and_refuses_nonpositive_historical_balance(self):
        self.ns["_recovery_context"] = Mock(return_value={**self.recovery(), "pairs": [["OTHER", "Shelf"]]})
        result = self.preview(recover_closing=1)
        self.assertEqual(result["rows"], [])
        self.assertIn("Not involved", result["skipped"][0]["reason"])
        self.ns["_recovery_context"].return_value = self.recovery()
        self.snapshot["qty"] = 0
        self.assertEqual(self.preview(recover_closing=1)["rows"], [])

    def test_recovery_point_requires_accessible_failed_shifts_and_earliest_pending_invoice(self):
        held = [{"item_code": "RICE", "warehouse": "Shelf", "invoices": ["INV-2", "INV-1"]}]
        self.stock._unposted.return_value = held
        invoices = {
            "INV-1": Row(name="INV-1", pos_profile="Till", docstatus=1, consolidated_invoice=None,
                esafepos_session="SHIFT-1", posting_date="2026-12-06", posting_time="09:00:00", check_permission=Mock()),
            "INV-2": Row(name="INV-2", pos_profile="Till", docstatus=1, consolidated_invoice=None,
                esafepos_session="SHIFT-2", posting_date="2026-12-07", posting_time="08:00:00", check_permission=Mock()),
        }
        self.frappe.get_cached_value.return_value = "Shop"
        self.frappe.get_doc.side_effect = lambda dt, name, **kwargs: invoices[name] if dt == "POS Invoice" else self.item
        context = self.ns["_recovery_context"](self.profile, [self.row])
        self.assertEqual(context["posting_date"], "2026-12-06")
        self.assertEqual(context["posting_time"], "08:59:59")
        self.assertEqual(context["shifts"], ["SHIFT-1", "SHIFT-2"])
        self.repairs._scope.assert_any_call("SHIFT-1")
        self.repairs._scope.assert_any_call("SHIFT-2")
        self.repairs._scope.side_effect = ValueError("Shift is not failed")
        with self.assertRaisesRegex(ValueError, "not failed"):
            self.ns["_recovery_context"](self.profile, [self.row])
        self.repairs._scope.side_effect = None
        invoices["INV-1"]["consolidated_invoice"] = "POSTED"
        with self.assertRaisesRegex(ValueError, "sales changed"):
            self.ns["_recovery_context"](self.profile, [self.row])

    def test_recovery_cannot_be_used_without_pending_sales_or_with_invalid_mode(self):
        with self.assertRaisesRegex(ValueError, "No affected unposted"):
            self.preview(recover_closing=1)
        with self.assertRaisesRegex(ValueError, "Choose current"):
            self.preview(recover_closing="force-all")

    def test_historical_snapshot_limits_ledger_identity_to_before_the_correction(self):
        self.ns["_stock_item"].return_value = self.item
        self.frappe.get_list.return_value = [SimpleNamespace(name="OLD-SLE", posting_date="2026-12-05", posting_time="10:00:00")]
        result = self.real_snapshot(self.profile, "RICE", "Shelf", "2026-12-06", "08:59:59")
        self.assertEqual(result["ledger"], "OLD-SLE")
        self.erp.get_stock_balance.assert_called_with("RICE", "Shelf", "2026-12-06", "08:59:59", with_valuation_rate=True)
        filters = self.frappe.get_list.call_args.kwargs
        self.assertEqual(filters["filters"]["posting_date"], ["<=", "2026-12-06"])
        self.assertEqual(filters["or_filters"], [["posting_date", "<", "2026-12-06"], ["posting_time", "<=", "08:59:59"]])

    def test_mixed_unchanged_and_changed_rows_only_recheck_used_prices(self):
        other = {"item_code": "OTHER", "warehouse": "Shelf", "actual_qty": 10, "valuation_rate": 70}
        self.ns["_snapshot"].side_effect = lambda profile, code, warehouse: {**self.snapshot, "item_code": code, "old_rate": 70 if code == "OTHER" else 0}
        self.ns["_prices"].side_effect = [
            {"prices": {"RICE": 100, "OTHER": 100}, "currency": "LKR"},
            {"prices": {"RICE": 100}, "currency": "LKR"},
        ]
        result = self.ns["preview"]("Till", rows=[self.row, other], reason="Mixed batch")
        self.assertEqual(len(result["rows"]), 1)
        self.assertEqual(self.ns["apply"](result["preview_id"])["docstatus"], 1)

    def test_last_buying_rate_is_exact_not_a_percentage_and_preserves_quantity(self):
        result = self.preview(basis="last_buying", amount="unused")
        self.assertEqual(result["rows"][0]["new_rate"], 82.5)
        self.assertEqual(result["rows"][0]["buying_source"]["name"], "PI-1")
        self.assertEqual(result["difference"], 825)
        self.ns["_prices"].assert_not_called()
        self.ns["apply"](result["preview_id"])
        self.assertEqual(self.document_data["items"][0], {"item_code": "RICE", "warehouse": "Shelf", "qty": 10, "valuation_rate": 82.5})

    def test_last_buying_rate_supports_failed_shift_recovery(self):
        self.ns["_recovery_context"] = Mock(return_value=self.recovery())
        self.snapshot["qty"] = 30
        result = self.preview(basis="last_buying", recover_closing=1)
        self.assertEqual(result["rows"][0]["new_rate"], 82.5)
        self.ns["apply"](result["preview_id"])
        self.assertEqual(self.document_data["posting_date"], "2026-12-06")
        self.assertEqual(self.document_data["items"][0]["qty"], 30)

    def test_last_buying_source_changes_block_submission(self):
        result = self.preview(basis="last_buying")
        self.buying["sources"]["RICE"]["name"] = "NEW-PI"
        with self.assertRaisesRegex(ValueError, "purchase document changed"):
            self.ns["apply"](result["preview_id"])
        self.assertIsNone(self.entry)
        self.frappe.db.rollback.assert_called_once()

    def test_missing_buying_rate_is_skipped_without_guessing_from_selling_price(self):
        self.buying = {"rates": {}, "sources": {}, "currency": "LKR"}
        result = self.preview(basis="last_buying")
        self.assertEqual(result["rows"], [])
        self.assertIn("No positive submitted buying rate", result["skipped"][0]["reason"])
        self.ns["_prices"].assert_not_called()

    def test_buying_lookup_normalizes_base_rate_to_stock_unit_and_filters_company(self):
        def line(name, parent, rate, factor=1, unit="kg", **extra):
            return Row(name=name, parent=parent, item_code="RICE", base_net_rate=rate,
                       conversion_factor=factor, stock_uom=unit, idx=1, **extra)
        def header(name, date, time="09:00:00"):
            return Row(name=name, posting_date=date, posting_time=time, creation=date + " " + time, modified=date + " " + time)
        self.frappe.get_all.side_effect = lambda dt, **kwargs: (
            [line("PR-L", "PR-1", 120), line("FREE", "PR-1", 999, is_free_item=1)]
            if dt == "Purchase Receipt Item" else [line("PI-L", "PI-1", 165, 2),
                line("BAD-UNIT", "PI-1", 1000, 1, "bag"), line("BAD-FACTOR", "PI-1", 1000, 0),
                line("HIDDEN", "OTHER-COMPANY-PI", 10000)])
        self.frappe.get_list.side_effect = lambda dt, **kwargs: (
            [header("PR-1", "2026-12-05")] if dt == "Purchase Receipt" else [header("PI-1", "2026-12-06")])
        result = self.real_buying(self.profile, {"RICE": self.item})
        self.assertEqual(result["rates"], {"RICE": 82.5})
        self.assertEqual(result["sources"]["RICE"]["name"], "PI-1")
        self.assertEqual(result["sources"]["RICE"]["currency"], "LKR")
        for call in self.frappe.get_list.call_args_list:
            self.assertEqual(call.kwargs["filters"]["company"], "Shop")
            self.assertEqual(call.kwargs["filters"]["docstatus"], 1)
            self.assertEqual(call.kwargs["filters"]["is_return"], 0)

    def test_buying_lookup_requires_read_permissions_for_both_document_types(self):
        self.frappe.has_permission.side_effect = lambda doctype, mode: doctype != "Purchase Invoice"
        with self.assertRaises(PermissionError):
            self.real_buying(self.profile, {"RICE": self.item})
        self.frappe.get_all.assert_not_called()


if __name__ == "__main__":
    unittest.main()

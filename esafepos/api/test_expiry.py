"""Expiry boundaries, executable without a Frappe bench."""
import datetime
import sys
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from esafepos.api.test_stock_manager import load_functions


class Row(dict):
    def __getattr__(self, key):
        return self.get(key)


class ExpiryTests(unittest.TestCase):
    def setUp(self):
        self.frappe = Mock()
        self.frappe.whitelist.side_effect = lambda **kwargs: lambda f: f
        self.frappe.throw.side_effect = ValueError
        self.frappe.db.exists.return_value = False
        self.frappe.get_cached_value.return_value = 1
        self.item = Row(name="MILK", has_batch_no=1, has_expiry_date=1)
        self.batch = Row(name="LOT", item="MILK", disabled=0, expiry_date="2026-12-13", manufacturing_date="2026-12-01")
        self.batch.check_permission = Mock()
        self.batch.insert = Mock()
        self.frappe.get_doc.return_value = self.batch
        self.ns = {"frappe": self.frappe, "_": lambda v: v,
                   "getdate": lambda v: datetime.date.fromisoformat(str(v)),
                   "nowdate": lambda: "2026-12-13", "cint": lambda v: int(v or 0), "flt": lambda v: float(v or 0),
                   "batch_quantity": Mock(return_value=4)}
        load_functions("expiry.py", {"prepare_batch", "validate_line_batch", "validate_sale_expiry", "batch_quantity"}, self.ns)
        self.ns["batch_quantity"] = Mock(return_value=4)

    def test_expiry_today_is_receivable_and_saleable(self):
        self.ns["prepare_batch"](self.item, "LOT", "2026-12-13", "2026-12-01")
        self.batch.insert.assert_called_once()
        self.ns["validate_line_batch"]("MILK", "LOT", "Shelf", 4)

    def test_expired_receipt_is_rejected(self):
        with self.assertRaises(ValueError):
            self.ns["prepare_batch"](self.item, "LOT", "2026-12-12")
        self.batch.insert.assert_not_called()

    def test_invalid_date_order_and_future_manufacturing_rejected(self):
        for expiry, manufactured in (("2026-12-14", "2026-12-15"), ("2026-12-14", "2026-12-14")):
            with self.assertRaises(ValueError):
                self.ns["prepare_batch"](self.item, "LOT", expiry, manufactured)

    def test_expiry_required_for_new_expiry_item_batch(self):
        with self.assertRaises(ValueError):
            self.ns["prepare_batch"](self.item, "LOT")

    def test_matching_existing_batch_keeps_dates(self):
        self.frappe.db.exists.return_value = True
        self.ns["prepare_batch"](self.item, "LOT", "2026-12-13")
        self.batch.insert.assert_not_called()

    def test_existing_batch_dates_cannot_be_overwritten(self):
        self.frappe.db.exists.return_value = True
        with self.assertRaises(ValueError):
            self.ns["prepare_batch"](self.item, "LOT", "2027-01-01")

    def test_existing_expired_batch_cannot_be_received_without_dates(self):
        self.frappe.db.exists.return_value = True
        self.batch.expiry_date = "2026-12-12"
        self.batch["expiry_date"] = "2026-12-12"
        with self.assertRaises(ValueError):
            self.ns["prepare_batch"](self.item, "LOT")

    def test_other_item_and_disabled_batch_rejected(self):
        self.frappe.db.exists.return_value = True
        self.batch["item"] = "OTHER"
        with self.assertRaises(ValueError):
            self.ns["prepare_batch"](self.item, "LOT", "2026-12-13")
        self.batch["item"] = "MILK"
        self.batch["disabled"] = 1
        with self.assertRaises(ValueError):
            self.ns["validate_line_batch"]("MILK", "LOT", "Shelf", 1)

    def test_non_batch_expiry_metadata_rejected(self):
        self.item["has_batch_no"] = 0
        with self.assertRaises(ValueError):
            self.ns["prepare_batch"](self.item, "LOT", "2027-01-01")

    def test_missing_batch_and_insufficient_stock_rejected(self):
        with self.assertRaises(ValueError):
            self.ns["validate_line_batch"]("MILK", None, "Shelf", 1)
        with self.assertRaises(ValueError):
            self.ns["validate_line_batch"]("MILK", "LOT", "Shelf", 5)

    def test_sale_expired_and_missing_expiry_rejected(self):
        for expiry in ("2026-12-12", None):
            self.batch["expiry_date"] = expiry
            with self.assertRaises(ValueError):
                self.ns["validate_line_batch"]("MILK", "LOT", "Shelf", 1)

    def test_submit_checks_bundle_batches_but_allows_returns(self):
        bundle = Row(entries=[Row(batch_no="LOT")])
        self.frappe.get_doc.side_effect = lambda kind, name: bundle if kind == "Serial and Batch Bundle" else self.batch
        self.batch["expiry_date"] = "2026-12-12"
        sale = Row(posting_date="2026-12-13", items=[Row(serial_and_batch_bundle="BUNDLE")])
        with self.assertRaises(ValueError):
            self.ns["validate_sale_expiry"](sale)
        sale["is_return"] = 1
        self.ns["validate_sale_expiry"](sale)

    def test_native_batch_quantity_supports_numeric_and_row_results(self):
        ns = dict(self.ns)
        load_functions("expiry.py", {"batch_quantity"}, ns)
        module = ModuleType("erpnext.stock.doctype.batch.batch")
        calls = []
        def qty(batch_no=None, warehouse=None, item_code=None, for_stock_levels=False, ignore_reserved_stock=False):
            calls.append((for_stock_levels, ignore_reserved_stock))
            return [Row(qty=2), Row(qty=3)]
        module.get_batch_qty = qty
        with patch.dict(sys.modules, {"erpnext.stock.doctype.batch.batch": module}):
            self.assertEqual(ns["batch_quantity"]("LOT", "Shelf", "MILK", True), 5)
            self.assertEqual(calls, [(True, True)])
            module.get_batch_qty = lambda batch_no, warehouse, item_code: 7
            self.assertEqual(ns["batch_quantity"]("LOT", "Shelf", "MILK", True), 7)

    def test_report_includes_expired_stock_and_only_allowed_warehouses(self):
        items = ModuleType("esafepos.api.items")
        items._profile = Mock(return_value=Row(name="Till"))
        items._can_view_stock = Mock(return_value=True)
        items._require = Mock()
        items._warehouses = Mock(return_value=["Allowed"])
        self.frappe.get_list.return_value = [Row(name="LOT", item="MILK", expiry_date="2026-12-12", manufacturing_date="2026-12-01")]
        self.frappe.has_permission.return_value = True
        load_functions("expiry.py", {"stock_expiry"}, self.ns)
        with patch.dict(sys.modules, {"esafepos.api.items": items}):
            result = self.ns["stock_expiry"]("Till", warning_days=30)
        self.assertEqual(result["rows"][0]["status"], "Expired")
        self.assertEqual(result["rows"][0]["warehouse"], "Allowed")
        self.ns["batch_quantity"].assert_called_once_with("LOT", "Allowed", "MILK", include_expired=True)
        self.assertIsNone(result["next_start"])

    def test_report_requires_stock_capability_and_hides_unreadable_items(self):
        items = ModuleType("esafepos.api.items")
        items._profile = Mock(return_value=Row(name="Till"))
        items._can_view_stock = Mock(return_value=False)
        items._require = Mock(side_effect=PermissionError)
        items._warehouses = Mock(return_value=["Allowed"])
        load_functions("expiry.py", {"stock_expiry"}, self.ns)
        with patch.dict(sys.modules, {"esafepos.api.items": items}):
            with self.assertRaises(PermissionError):
                self.ns["stock_expiry"]("Till")
            self.frappe.get_list.assert_not_called()
            items._require.side_effect = None
            self.frappe.get_list.return_value = [Row(name="LOT", item="MILK", expiry_date="2026-12-12")]
            self.frappe.has_permission.return_value = False
            self.assertEqual(self.ns["stock_expiry"]("Till")["rows"], [])


if __name__ == "__main__":
    unittest.main()

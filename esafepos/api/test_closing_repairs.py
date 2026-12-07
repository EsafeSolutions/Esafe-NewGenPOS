"""Closing repair authorization, historical valuation and native posting boundaries."""
import ast
from datetime import datetime, timedelta
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class Doc(SimpleNamespace):
    def get(self, key, default=None):
        return getattr(self, key, default)


class ClosingRepairTests(unittest.TestCase):
    def setUp(self):
        self.frappe = Mock()
        self.frappe.PermissionError = PermissionError
        self.frappe.ValidationError = ValueError
        self.frappe.throw.side_effect = lambda message, kind=ValueError: self.refuse(message, kind)
        self.permissions = Mock(is_manager=Mock(return_value=True), allowed=Mock(return_value=True), assert_outlet=Mock())
        self.permissions.ITEM_STOCK_ADJUST = "stock_adjust"
        self.frappe.has_permission.return_value = True
        self.shift = Doc(name="REG-3", pos_profile="Till", status="Closing", closing_status="Failed", erpnext_days=[], check_permission=Mock())
        self.item = Doc(is_stock_item=1, has_serial_no=0, has_batch_no=0, has_variants=0, disabled=0, stock_uom="Kg", check_permission=Mock())
        self.warehouse = Doc(company="Shop", is_group=0, disabled=0, check_permission=Mock())
        self.policy = Doc(validate_selling_price=1, check_permission=Mock(), reload=Mock(), save=Mock())
        self.stock_policy = Doc(update_existing_price_list_rate=1, auto_insert_price_list_rate_if_missing=1,
            update_price_list_based_on="Rate", check_permission=Mock(), reload=Mock(), save=Mock())
        self.entry = Doc(name="REC-1", doctype="Stock Reconciliation", company="Shop", docstatus=0,
            posting_date="2026-12-02", posting_time="09:59:59", items=[Doc(item_code="PADDY", warehouse="Shelf", qty=10, valuation_rate=140)],
            check_permission=Mock(), insert=Mock(), add_comment=Mock(), submit=Mock())
        self.frappe.get_doc.side_effect = self.get_doc
        self.frappe.get_cached_value.side_effect = lambda dt, name, field: "Shop" if dt == "POS Profile" else "LKR"
        self.frappe.get_list.return_value = [Doc(name="INV-1", posting_date="2026-12-02", posting_time="10:00:00")]
        self.frappe.get_all.return_value = [Doc(parent="INV-1", item_code="PADDY", item_name="Paddy", warehouse="Shelf", base_net_rate=145, conversion_factor=1)]
        self.frappe.db.sql.return_value = [(1,)]
        self.frappe.db.exists.return_value = True
        self.stock = Mock(return_value=(10, 150))
        self.register = SimpleNamespace(CLOSING_LOCK="pos_closing", _release_lock=Mock())
        self.workflow = Mock(return_value=False)
        modules = {"erpnext.stock.utils": SimpleNamespace(get_stock_balance=self.stock),
                   "esafepos.api.register": self.register,
                   "esafepos.api.stock_app": SimpleNamespace(_has_workflow=self.workflow)}
        self.patches = patch.dict(sys.modules, modules)
        self.patches.start()
        self.addCleanup(self.patches.stop)
        import esafepos.api
        self.patch_attr = patch.object(esafepos.api, "register", self.register, create=True)
        self.patch_attr.start()
        self.addCleanup(self.patch_attr.stop)
        self.ns = dict(frappe=self.frappe, permissions=self.permissions, audit=Mock(), _=lambda x: x,
            cint=lambda x: int(x or 0), flt=lambda x: float(x or 0), math=math, timedelta=timedelta,
            get_datetime=lambda value: datetime.fromisoformat(str(value)), now_datetime=lambda: datetime(2026, 12, 3, 12))
        tree = ast.parse(Path(__file__).with_name("closing_repairs.py").read_text(encoding="utf-8"))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        for node in nodes:
            node.decorator_list = []
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "closing_repairs.py", "exec"), self.ns)

    @staticmethod
    def refuse(message, kind):
        raise kind(message)

    def get_doc(self, doctype, *args, **kwargs):
        if isinstance(doctype, dict):
            self.created = doctype
            return self.entry
        return {"POS Register Session": self.shift, "Item": self.item, "Warehouse": self.warehouse,
                "Selling Settings": self.policy, "Stock Settings": self.stock_policy, "Stock Reconciliation": self.entry}[doctype]

    def create(self, **changes):
        values = dict(session="REG-3", item_code="PADDY", warehouse="Shelf", posting_date="2026-12-02",
            posting_time="09:59:59", valuation_rate=140, expected_qty=10, expected_rate=150, reason="Correct supplier costing")
        values.update(changes)
        return self.ns["create_valuation_correction"](**values)

    def test_issues_collect_all_disabled_items_and_saved_errors(self):
        self.item.disabled = 1
        self.shift.closing_error = "Another closing failure"
        self.frappe.get_all.return_value = [Doc(item_code="A"), Doc(item_code="B")]
        result = self.ns["closing_issues"]("REG-3")
        self.assertEqual([r.get("item_code") for r in result["issues"]], ["A", "B"])
        self.assertEqual(result["saved_errors"], ["Another closing failure"])

    def test_repaired_item_is_not_reported_disabled_by_saved_error(self):
        self.shift.closing_error = "Item PADDY is disabled"
        result = self.ns["closing_issues"]("REG-3")
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["saved_errors"], ["Item PADDY is disabled"])
        self.assertEqual(self.shift.closing_error, "Item PADDY is disabled")

    def test_saved_day_errors_are_separate_and_deduplicated(self):
        self.shift.closing_error = "Old valuation failure"
        self.shift.erpnext_days = [Doc(closing_status="Failed", closing_error="Old valuation failure"),
                                   Doc(closing_status="Failed", closing_error="Earlier day issue")]
        result = self.ns["closing_issues"]("REG-3")
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["saved_errors"], ["Old valuation failure", "Earlier day issue"])

    def test_enable_rejects_items_outside_unposted_sales(self):
        self.item.disabled = 1
        with self.assertRaises(ValueError):
            self.ns["enable_closing_item"]("REG-3", "OTHER")

    def test_enable_requires_item_write_permission(self):
        self.item.disabled = 1
        self.item.check_permission.side_effect = lambda kind: self.refuse("Denied", PermissionError) if kind == "write" else None
        with self.assertRaises(PermissionError):
            self.ns["enable_closing_item"]("REG-3", "PADDY")
        self.assertEqual(self.item.disabled, 1)

    def test_bulk_enable_checks_all_permissions_before_saving(self):
        first = Doc(name="A", disabled=1, check_permission=Mock(), save=Mock())
        second = Doc(name="B", disabled=1, check_permission=Mock(side_effect=PermissionError), save=Mock())
        self.ns["closing_issues"] = Mock(return_value={"issues": [{"item_code": "A"}, {"item_code": "B"}]})
        self.frappe.get_doc.side_effect = [first, second]
        with self.assertRaises(PermissionError):
            self.ns["enable_all_closing_items"]("REG-3")
        first.save.assert_not_called()
        self.assertEqual(first.disabled, 1)

    def test_bulk_enable_updates_all_products_and_audits(self):
        self.item.name = "PADDY"
        self.item.disabled = 1
        self.item.save = Mock()
        self.ns["enable_all_closing_items"]("REG-3")
        self.assertEqual(self.item.disabled, 0)
        self.item.save.assert_called_once()
        self.ns["audit"].log.assert_called_once()

    def test_bulk_valuation_uses_seventy_percent_per_stock_unit(self):
        self.frappe.get_all.return_value[0].conversion_factor = 5
        result = self.ns["bulk_valuation_preview"]("REG-3")
        self.assertEqual(len(result["items"]), 1)
        self.assertAlmostEqual(result["items"][0]["proposed_rate"], 20.3)
        self.assertAlmostEqual(result["items"][0]["value_change"], -1297)
        self.entry.insert.assert_not_called()

    def test_bulk_valuation_keeps_valid_costs_and_includes_missing_cost(self):
        self.stock.return_value = (10, 100)
        self.assertEqual(self.ns["bulk_valuation_preview"]("REG-3")["items"], [])
        self.stock.return_value = (10, 0)
        self.assertAlmostEqual(self.ns["bulk_valuation_preview"]("REG-3")["items"][0]["proposed_rate"], 101.5)

    def test_bulk_valuation_reports_unsupported_and_nonpositive_stock(self):
        self.item.disabled = 1
        result = self.ns["bulk_valuation_preview"]("REG-3")
        self.assertEqual(len(result["skipped"]), 1)
        self.assertEqual(result["items"], [])
        self.item.disabled = 0
        self.stock.return_value = (0, 0)
        self.assertEqual(len(self.ns["bulk_valuation_preview"]("REG-3")["skipped"]), 1)

    def test_bulk_actions_require_manager_and_stock_access(self):
        self.permissions.is_manager.return_value = False
        for method in ("enable_all_closing_items", "bulk_valuation_preview"):
            with self.assertRaises(PermissionError):
                self.ns[method]("REG-3")
        self.permissions.is_manager.return_value = True
        self.permissions.allowed.return_value = False
        with self.assertRaises(PermissionError):
            self.ns["bulk_valuation_preview"]("REG-3")

    def test_policy_updates_native_singleton_and_audit(self):
        self.frappe.db.sql.return_value = [("validate_selling_price", "1")]
        self.assertEqual(self.ns["set_selling_price_policy"](0, 1)["enabled"], 0)
        self.policy.check_permission.assert_any_call("write")
        self.policy.save.assert_called_once()
        self.frappe.clear_cache.assert_called_once_with(doctype="Selling Settings")
        self.ns["audit"].log.assert_called_once()

    def test_policy_rejects_stale_values_and_invalid_boolean(self):
        self.frappe.db.sql.return_value = [("validate_selling_price", "1")]
        for values in ((0, 0), ("off", 1), (2, 1)):
            with self.assertRaises(ValueError):
                self.ns["set_selling_price_policy"](*values)
        self.policy.save.assert_not_called()

    def test_price_update_read_reports_native_setting_and_permissions(self):
        self.frappe.has_permission.return_value = False
        self.assertEqual(self.ns["price_update_policy"](), {"enabled": 1, "auto_insert_enabled": 1, "can_write": False})
        self.stock_policy.check_permission.assert_called_once_with("read")

    def test_turning_off_price_updates_preserves_other_stock_settings(self):
        self.frappe.db.sql.return_value = [("update_existing_price_list_rate", "1")]
        result = self.ns["set_price_update_policy"](0, 1)
        self.assertEqual(result["enabled"], 0)
        self.assertEqual(self.stock_policy.auto_insert_price_list_rate_if_missing, 1)
        self.assertEqual(self.stock_policy.update_price_list_based_on, "Rate")
        self.stock_policy.check_permission.assert_any_call("write")
        self.stock_policy.save.assert_called_once_with()
        self.frappe.clear_cache.assert_called_once_with(doctype="Stock Settings")
        self.ns["audit"].log.assert_called_once()

    def test_price_updates_reject_stale_and_invalid_values(self):
        self.frappe.db.sql.return_value = [("update_existing_price_list_rate", "1")]
        for values in ((0, 0), ("off", 1), (2, 1)):
            with self.assertRaises(ValueError):
                self.ns["set_price_update_policy"](*values)
        self.stock_policy.save.assert_not_called()

    def test_native_stock_settings_write_access_required(self):
        self.stock_policy.check_permission.side_effect = lambda kind: self.refuse("Denied", PermissionError) if kind == "write" else None
        with self.assertRaises(PermissionError):
            self.ns["set_price_update_policy"](0, 1)
        self.stock_policy.save.assert_not_called()

    def test_policy_and_stock_actions_require_manager(self):
        self.permissions.is_manager.return_value = False
        for method, args in (("selling_price_policy", ()), ("repair_context", ("REG-3",)),
                             ("set_selling_price_policy", (0, 1)), ("price_update_policy", ()),
                             ("set_price_update_policy", (0, 1)), ("submit_valuation_correction", ("REG-3", "REC-1"))):
            with self.assertRaises(PermissionError):
                self.ns[method](*args)
        self.frappe.get_doc.assert_not_called()

    def test_native_policy_write_permission_is_enforced(self):
        self.policy.check_permission.side_effect = lambda kind: self.refuse("Denied", PermissionError) if kind == "write" else None
        with self.assertRaises(PermissionError):
            self.ns["set_selling_price_policy"](0, 1)
        self.policy.save.assert_not_called()

    def test_outlet_denial_happens_before_invoice_lookup(self):
        self.permissions.assert_outlet.side_effect = PermissionError
        with self.assertRaises(PermissionError):
            self.ns["repair_context"]("REG-3")
        self.frappe.get_list.assert_not_called()

    def test_only_failed_close_or_failed_day_is_repairable(self):
        self.shift.status = "Closed"
        with self.assertRaises(ValueError):
            self.ns["repair_context"]("REG-3")
        self.shift.status = "Open"
        self.shift.erpnext_days = [Doc(closing_status="Failed")]
        self.assertEqual(self.ns["repair_context"]("REG-3")["status"], "Open")

    def test_preview_is_historical_and_unit_normalized(self):
        self.frappe.get_all.return_value[0].conversion_factor = 5
        result = self.ns["valuation_preview"]("REG-3", "PADDY", "Shelf")
        self.assertEqual(result["posting_time"], "09:59:59")
        self.assertEqual(result["selling_rate"], 29)
        self.stock.assert_called_once_with("PADDY", "Shelf", "2026-12-02", "09:59:59", with_valuation_rate=True)

    def test_other_items_and_future_dates_are_refused(self):
        for args in (("REG-3", "OTHER", "Shelf"), ("REG-3", "PADDY", "Shelf", "2026-12-02", "10:00:00")):
            with self.assertRaises(ValueError):
                self.ns["valuation_preview"](*args)
        self.stock.assert_not_called()

    def test_other_company_and_tracked_items_are_refused(self):
        self.warehouse.company = "Other"
        with self.assertRaises(PermissionError):
            self.create()
        self.warehouse.company = "Shop"
        for field in ("has_serial_no", "has_batch_no", "has_variants", "disabled"):
            setattr(self.item, field, 1)
            with self.assertRaises(ValueError):
                self.create()
            setattr(self.item, field, 0)
        self.entry.insert.assert_not_called()

    def test_stock_capability_and_native_create_access_are_required(self):
        self.permissions.allowed.return_value = False
        with self.assertRaises(PermissionError):
            self.create()
        self.permissions.allowed.return_value = True
        self.frappe.has_permission.return_value = False
        with self.assertRaises(PermissionError):
            self.create()
        self.entry.insert.assert_not_called()

    def test_draft_keeps_quantity_and_uses_native_insert(self):
        self.assertEqual(self.create()["name"], "REC-1")
        self.assertEqual(self.created["items"], [{"item_code": "PADDY", "warehouse": "Shelf", "qty": 10, "valuation_rate": 140}])
        self.assertEqual(self.created["company"], "Shop")
        self.assertEqual(self.created["set_posting_time"], 1)
        self.entry.insert.assert_called_once_with()
        self.entry.submit.assert_not_called()

    def test_invalid_rates_snapshots_reasons_and_unchanged_values_are_refused(self):
        for values in ({"valuation_rate": 0}, {"valuation_rate": -1}, {"valuation_rate": "nan"},
                       {"valuation_rate": "inf"}, {"valuation_rate": 150}, {"expected_qty": "nan"},
                       {"expected_rate": "inf"}, {"expected_qty": 11}, {"expected_rate": 149}, {"reason": " "}):
            with self.assertRaises(ValueError):
                self.create(**values)
        self.entry.insert.assert_not_called()

    def test_zero_or_negative_stock_requires_incoming_stock_review(self):
        for qty in (0, -2):
            self.stock.return_value = (qty, 150)
            with self.assertRaises(ValueError):
                self.create(expected_qty=qty)
        self.entry.insert.assert_not_called()

    def test_submission_commits_before_releasing_consolidation_lock(self):
        order = []
        self.entry.submit.side_effect = lambda: order.append("submit")
        self.frappe.db.commit.side_effect = lambda: order.append("commit")
        self.register._release_lock.side_effect = lambda: order.append("release")
        self.assertEqual(self.ns["submit_valuation_correction"]("REG-3", "REC-1")["docstatus"], 1)
        self.assertEqual(order, ["submit", "commit", "release"])

    def test_submitted_entry_retry_does_not_repost(self):
        self.entry.docstatus = 1
        self.assertEqual(self.ns["submit_valuation_correction"]("REG-3", "REC-1")["docstatus"], 1)
        self.entry.submit.assert_not_called()
        self.register._release_lock.assert_called_once()

    def test_busy_closing_workflow_changed_stock_and_unlinked_entries_refused(self):
        self.frappe.db.sql.return_value = [(0,)]
        with self.assertRaises(ValueError):
            self.ns["submit_valuation_correction"]("REG-3", "REC-1")
        self.frappe.db.sql.return_value = [(1,)]
        self.workflow.return_value = True
        with self.assertRaises(ValueError):
            self.ns["submit_valuation_correction"]("REG-3", "REC-1")
        self.workflow.return_value = False
        self.stock.return_value = (9, 150)
        with self.assertRaises(ValueError):
            self.ns["submit_valuation_correction"]("REG-3", "REC-1")
        self.stock.return_value = (10, 150)
        self.frappe.db.exists.return_value = False
        with self.assertRaises(PermissionError):
            self.ns["submit_valuation_correction"]("REG-3", "REC-1")
        self.entry.submit.assert_not_called()

    def test_native_submission_failure_rolls_back_and_preserves_retry(self):
        self.entry.submit.side_effect = ValueError("Stock period locked")
        with self.assertRaisesRegex(ValueError, "Stock period locked"):
            self.ns["submit_valuation_correction"]("REG-3", "REC-1")
        self.frappe.db.rollback.assert_called_once()
        self.frappe.db.commit.assert_not_called()
        self.register._release_lock.assert_called_once()


if __name__ == "__main__":
    unittest.main()

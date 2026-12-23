"""Native warehouse permission, company, and disabling safeguards."""
import ast
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class WarehouseTests(unittest.TestCase):
    def setUp(self):
        self.frappe = Mock()
        self.frappe.PermissionError = PermissionError
        self.frappe.throw.side_effect = lambda message, kind=ValueError: self.raise_error(message, kind)
        self.frappe.has_permission.return_value = True
        self.frappe.db.exists.return_value = False
        self.permissions = Mock()
        self.permissions.is_manager.return_value = True
        self.profile = SimpleNamespace(company="Shop")
        self.doc = SimpleNamespace(company="Shop", name="WH", disabled=0, is_group=0, modified="v1",
                                   check_permission=Mock(), save=Mock())
        self.frappe.get_doc.return_value = self.doc
        self.scope = Mock(return_value=(self.profile, ["WH"]))
        self.ns = {"frappe": self.frappe, "_": lambda text: text, "cint": int, "flt": float,
                   "permissions": self.permissions, "_scope": self.scope}
        tree = ast.parse(Path(__file__).with_name("inventory_warehouses.py").read_text(encoding="utf-8"))
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        for fn in functions:
            fn.decorator_list = []
        exec(compile(ast.Module(body=functions, type_ignores=[]), "inventory_warehouses.py", "exec"), self.ns)
        catalog = ModuleType("esafepos.api.catalog")
        self.pending = Mock(return_value={})
        catalog.pos_reserved_map = self.pending
        patcher = patch.dict(sys.modules, {"esafepos.api.catalog": catalog})
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def raise_error(message, kind):
        raise kind(message)

    def disable(self, **kwargs):
        args = {"pos_profile": "Till", "warehouse": "WH", "disabled": 1, "expected_modified": "v1"}
        args.update(kwargs)
        return self.ns["set_disabled"](**args)

    def test_disable_and_enable_use_native_save_and_preserve_history(self):
        self.assertEqual(self.disable()["disabled"], 1)
        self.doc.save.assert_called_once()
        self.doc.check_permission.assert_any_call("write")
        self.assertEqual(self.disable(disabled=0)["disabled"], 0)

    def test_company_and_manager_permissions(self):
        self.doc.company = "Other"
        with self.assertRaises(PermissionError):
            self.disable()
        self.doc.company = "Shop"
        self.permissions.is_manager.return_value = False
        with self.assertRaises(PermissionError):
            self.disable()
        self.permissions.is_manager.return_value = True
        self.frappe.has_permission.return_value = False
        with self.assertRaises(PermissionError):
            self.disable()
        self.doc.save.assert_not_called()

    def test_stale_groups_and_invalid_state_never_save(self):
        for kwargs in ({"expected_modified": "old"}, {"expected_modified": ""}, {"disabled": "bad"}):
            with self.assertRaises(ValueError):
                self.disable(**kwargs)
        self.doc.is_group = 1
        with self.assertRaises(ValueError):
            self.disable()
        self.doc.save.assert_not_called()

    def test_active_outlet_blocks_disabling(self):
        self.frappe.db.exists.side_effect = lambda dt, filters: dt == "POS Profile"
        with self.assertRaisesRegex(ValueError, "enabled POS outlet"):
            self.disable()
        self.doc.save.assert_not_called()

    def test_stock_reservations_and_orders_block_disabling(self):
        for field in ("actual_qty", "reserved_qty", "ordered_qty", "indented_qty", "planned_qty"):
            self.frappe.db.exists.side_effect = lambda dt, filters, target=field: dt == "Bin" and target in filters
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "Move stock"):
                self.disable()
        self.doc.save.assert_not_called()

    def test_open_shift_stock_blocks_disabling(self):
        self.pending.return_value = {"RICE": 2}
        with self.assertRaisesRegex(ValueError, "Close open POS"):
            self.disable()
        self.doc.save.assert_not_called()

    def test_list_includes_disabled_locations_with_native_company_filter(self):
        self.frappe.get_list.return_value = []
        self.ns["list_warehouses"]("Till")
        query = self.frappe.get_list.call_args.kwargs
        self.assertEqual(query["filters"], {"company": "Shop"})
        self.assertIn("disabled", query["fields"])

    def test_stock_details_reject_other_companies_and_invalid_pages(self):
        self.doc.company = "Other"
        with self.assertRaises(PermissionError):
            self.ns["warehouse_items"]("Till", "WH")
        self.doc.company = "Shop"
        for start in (-1, 50001, "bad"):
            with self.subTest(start=start), self.assertRaises(ValueError):
                self.ns["warehouse_items"]("Till", "WH", start=start)
        self.frappe.get_list.assert_not_called()


if __name__ == "__main__":
    unittest.main()

"""Mobile item-check boundaries without a running Frappe bench."""
import ast
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import Mock, patch


class Row(dict):
    def __getattr__(self, name):
        return self.get(name)


class DashboardItemTests(unittest.TestCase):
    def setUp(self):
        self.frappe = Mock()
        self.frappe.PermissionError = PermissionError
        self.frappe._dict = lambda **kw: Row(kw)
        self.frappe.throw.side_effect = self.throw
        self.frappe.has_permission.return_value = True
        self.frappe.get_cached_value.side_effect = lambda dt, name, field: "LKR" if dt == "Company" else "Retail"
        self.frappe.db.get_single_value.return_value = "Retail"
        self.items = [Row(name="RICE", item_name="Rice", stock_uom="Kg", is_stock_item=1, image="")]
        self.frappe.get_list.side_effect = lambda dt, **kw: self.items if dt == "Item" else [Row(name="WH")] if dt == "Warehouse" else [Row(name="Retail")]
        self.frappe.get_all.side_effect = lambda dt, **kw: [Row(parent="RICE")] if dt == "Item Barcode" else [Row(item_code="RICE", warehouse="WH", actual_qty=10, valuation_rate=45)]
        self.frappe.db.sql.side_effect = lambda sql, *a, **kw: [[1]] if "get_lock" in sql or "release_lock" in sql else [Row(item_code="RICE", qty=2)]
        modules = {key: ModuleType(key) for key in ("esafepos.api.register", "esafepos.erpnext_compat", "esafepos.api.catalog", "esafepos.api.inventory_dashboard")}
        modules["esafepos.api.register"].CLOSING_LOCK = "closing"
        modules["esafepos.erpnext_compat"].returns_held_until_posted = lambda: False
        modules["esafepos.api.catalog"]._POS_HELD_SQL = "pending {sales_only}"
        self.prices = Mock(return_value={"prices": {"RICE": 75}})
        modules["esafepos.api.inventory_dashboard"]._prices = self.prices
        patcher = patch.dict(sys.modules, modules)
        patcher.start(); self.addCleanup(patcher.stop)
        tree = ast.parse(Path(__file__).with_name("dashboard_items.py").read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "lookup")
        namespace = {"frappe": self.frappe, "_": lambda s: s, "flt": lambda x: float(x or 0), "PAGE_SIZE": 20}
        exec(compile(ast.Module(body=[function], type_ignores=[]), "dashboard_items.py", "exec"), namespace)
        self.lookup = namespace["lookup"]
        self.config = {"access": {"stock": True, "profit": True}, "companies": ["Shop"],
                       "profiles": [Row(name="Till", company="Shop", warehouse="WH")]}

    @staticmethod
    def throw(message, kind=ValueError):
        raise kind(message)

    def test_name_and_barcode_search_have_native_parent_permissions(self):
        result = self.lookup(self.config, "Shop", search="12345678")
        item = result["items"][0]
        self.assertEqual(item["selling_price"], 75)
        self.assertEqual(item["warehouses"][0], {"warehouse": "WH", "available_qty": 8, "cost_rate": 45})
        query = next(c.kwargs for c in self.frappe.get_list.call_args_list if c.args[0] == "Item")
        self.assertIn(["Item", "name", "in", ["RICE"]], query["or_filters"])
        self.assertEqual(query["filters"], {"disabled": 0, "has_variants": 0})

    def test_inventory_warehouse_scope_is_intersected_with_native_access(self):
        # Only native-readable warehouses may survive the inventory scope.
        result = self.lookup(self.config, pos_profile="Till", search="Rice", warehouse_scope=["WH", "Secret"])
        self.assertEqual(result["warehouses"], ["WH"])
        with self.assertRaises(PermissionError):
            self.lookup(self.config, pos_profile="Till", warehouse="Secret", warehouse_scope=["Secret"])

    def test_scope_and_section_denials_happen_before_item_reads(self):
        for kwargs in ({"company": "Other"}, {"pos_profile": "Denied"}, {"company": "Other", "pos_profile": "Till"}, {"company": "Shop", "warehouse": "Secret"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(PermissionError):
                self.lookup(self.config, search="Rice", **kwargs)
        self.frappe.get_all.assert_not_called()
        self.config["access"]["stock"] = False
        with self.assertRaises(PermissionError): self.lookup(self.config, "Shop", search="Rice")

    def test_cost_fields_are_neither_queried_nor_returned_without_access(self):
        self.config["access"]["profit"] = False
        result = self.lookup(self.config, "Shop", search="Rice")
        self.assertFalse(result["can_see_cost"])
        self.assertNotIn("cost_rate", result["items"][0]["warehouses"][0])
        query = next(c.kwargs for c in self.frappe.get_all.call_args_list if c.args[0] == "Bin")
        self.assertNotIn("valuation_rate", query["fields"])

    def test_missing_price_and_missing_valuation_are_not_fabricated_zero(self):
        self.prices.return_value = {"prices": {}}
        self.frappe.get_all.side_effect = lambda dt, **kw: []
        result = self.lookup(self.config, "Shop", search="Rice")
        self.assertIsNone(result["items"][0]["selling_price"])
        self.assertIsNone(result["items"][0]["warehouses"][0]["cost_rate"])
        self.assertEqual(result["items"][0]["warehouses"][0]["available_qty"], -2)

    def test_native_price_and_bin_permissions_are_independent(self):
        self.frappe.has_permission.side_effect = lambda dt, *args: dt != "Bin"
        self.assertFalse(self.lookup(self.config, "Shop", search="Rice")["can_see_cost"])
        self.prices.reset_mock()
        self.frappe.has_permission.side_effect = lambda dt, *args: dt not in ("Price List", "Item Price")
        result = self.lookup(self.config, "Shop", search="Rice")
        self.assertIsNone(result["items"][0]["selling_price"])
        self.prices.assert_not_called()

    def test_explicit_zero_selling_price_is_preserved(self):
        self.prices.return_value = {"prices": {"RICE": 0}}
        self.assertEqual(self.lookup(self.config, "Shop", search="Rice")["items"][0]["selling_price"], 0)
        self.assertTrue(self.prices.call_args.kwargs["include_zero"])

    def test_pagination_and_empty_search(self):
        self.assertEqual(self.lookup(self.config, "Shop")["items"], [])
        self.frappe.get_all.assert_not_called()
        self.items = [Row(name="ITEM-" + str(i), item_name="Item", stock_uom="Nos", is_stock_item=0, image="") for i in range(21)]
        result = self.lookup(self.config, "Shop", search="Item")
        self.assertTrue(result["has_more"]); self.assertEqual(result["next_start"], 20); self.assertEqual(len(result["items"]), 20)

    def test_pending_failure_releases_closing_lock(self):
        def sql(query, *args, **kwargs):
            if query.startswith("pending"): raise RuntimeError("stock unavailable")
            return [[1]]
        self.frappe.db.sql.side_effect = sql
        with self.assertRaises(RuntimeError): self.lookup(self.config, "Shop", search="Rice")
        self.assertIn("release_lock", self.frappe.db.sql.call_args.args[0])

    def test_invalid_price_list_and_query_boundaries(self):
        with self.assertRaises(PermissionError): self.lookup(self.config, "Shop", search="Rice", price_list="Secret")
        for args in ({"search": "a"}, {"search": "a" * 141}, {"search": "Rice", "start": -1}, {"search": "Rice", "start": "bad"}):
            with self.subTest(args=args), self.assertRaises(ValueError): self.lookup(self.config, "Shop", **args)


if __name__ == "__main__":
    unittest.main()

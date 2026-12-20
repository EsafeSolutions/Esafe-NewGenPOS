"""Standalone endpoint and conflict checks, without an installed Frappe bench."""
import ast
import hashlib
import pathlib
import sys
import types
import unittest
from unittest.mock import Mock, patch


class Row(dict):
    __getattr__ = dict.get


class FavoriteTests(unittest.TestCase):
    def setUp(self):
        self.rows = {}
        self.frappe = types.SimpleNamespace(
            _=lambda value: value, PermissionError=PermissionError,
            throw=Mock(side_effect=lambda message, exception=ValueError: self.raise_error(message, exception)),
            has_permission=Mock(return_value=True),
            get_cached_value=Mock(return_value="Shop"),
        )
        self.frappe.db = types.SimpleNamespace(
            table_exists=Mock(return_value=True), sql=Mock(side_effect=self.sql),
            set_value=Mock(side_effect=self.set_value),
        )
        self.item = types.SimpleNamespace(check_permission=Mock())
        self.frappe.get_doc = Mock(side_effect=self.get_doc)
        self.assert_outlet = Mock()
        self.namespace = {"frappe": self.frappe, "hashlib": hashlib,
                          "assert_outlet": self.assert_outlet,
                          "outlet_of": Mock(return_value={"outlet": "Shop::warehouse::Stores"})}
        path = pathlib.Path(__file__).resolve().parents[1] / "esafepos/api/favorites.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
        for node in functions:
            node.decorator_list = []
        exec(compile(ast.Module(body=functions, type_ignores=[]), str(path), "exec"), self.namespace)
        self.catalog = types.ModuleType("esafepos.api.catalog")
        self.catalog.get_items = Mock(return_value={"items": [{"item_code": "RICE"}]})
        self.modules = patch.dict(sys.modules, {"esafepos.api.catalog": self.catalog})
        self.modules.start()
        self.addCleanup(self.modules.stop)

    @staticmethod
    def raise_error(message, exception):
        raise exception(message)

    def get_doc(self, *args):
        if isinstance(args[0], dict):
            data = args[0]
            return types.SimpleNamespace(insert=lambda **kw: self.rows.update({data["name"]: Row(data)}))
        return self.item

    def sql(self, query, args, **kwargs):
        if "tabPOS Product Favorite" in query:
            return [self.rows[args[0]]] if args[0] in self.rows else []
        return []

    def set_value(self, doctype, name, values):
        self.rows[name].update(values)

    def set(self, active, revision=0):
        return self.namespace["set_favorite"]("Till", "RICE", active, revision)

    def test_outlet_access_is_enforced_before_any_write(self):
        self.assert_outlet.side_effect = PermissionError("Different outlet")
        with self.assertRaises(PermissionError):
            self.set(1)
        self.assertEqual(self.rows, {})
        self.frappe.db.sql.assert_not_called()

    def test_disabled_profile_is_rejected(self):
        self.namespace["outlet_of"].return_value = None
        with self.assertRaises(ValueError):
            self.set(1)

    def test_item_read_permission_is_required(self):
        self.item.check_permission.side_effect = PermissionError("Item denied")
        with self.assertRaises(PermissionError):
            self.set(1)
        self.assertEqual(self.rows, {})

    def test_profile_catalog_exclusion_is_rejected(self):
        self.catalog.get_items.return_value = {"items": []}
        with self.assertRaises(ValueError):
            self.set(1)

    def test_add_retry_after_response_loss_is_idempotent(self):
        first = self.set(1)
        retry = self.set(1)
        self.assertEqual(first["state"], retry["state"])
        self.assertFalse(retry["conflict"])
        self.assertEqual(retry["state"]["revision"], 1)

    def test_removal_keeps_tombstone_and_blocks_stale_resurrection(self):
        self.set(1)
        removed = self.set(0, 1)
        self.assertEqual(removed["state"]["revision"], 2)
        conflict = self.set(1, 1)
        self.assertTrue(conflict["conflict"])
        self.assertEqual(conflict["state"]["active"], 0)
        applied = self.set(1, 2)
        self.assertFalse(applied["conflict"])
        self.assertEqual(applied["state"]["revision"], 3)

    def test_outlet_keys_do_not_collide(self):
        self.assertNotEqual(self.namespace["_name"]("Store A", "RICE"),
                            self.namespace["_name"]("Store B", "RICE"))

    def test_missing_migration_has_actionable_error(self):
        self.frappe.db.table_exists.return_value = False
        with self.assertRaisesRegex(ValueError, "migration"):
            self.set(1)

    def test_invalid_state_cannot_be_written(self):
        with self.assertRaises(ValueError):
            self.set("yes")
        self.assertEqual(self.rows, {})

    def test_hydration_only_returns_readable_items(self):
        self.frappe.get_list = Mock(return_value=["RICE"])
        self.namespace["get_favorite_items"]("Till", ["RICE", "PRIVATE"])
        self.catalog.get_items.assert_called_once_with("Till", item_codes=["RICE"], limit=500)

    def test_hydration_rejects_oversized_request(self):
        with self.assertRaises(ValueError):
            self.namespace["get_favorite_items"]("Till", ["RICE"] * 501)


if __name__ == "__main__":
    unittest.main()

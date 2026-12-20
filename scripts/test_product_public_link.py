"""Exercise the real public-link endpoint with isolated Frappe boundaries."""
import ast
import pathlib
import sys
import types
import unittest
from unittest.mock import Mock, patch


class PublicProductLinkTests(unittest.TestCase):
    def setUp(self):
        source = pathlib.Path(__file__).resolve().parents[1] / "esafepos/api/catalog.py"
        function = next(row for row in ast.parse(source.read_text(encoding="utf-8")).body
                        if isinstance(row, ast.FunctionDef) and row.name == "product_public_link")
        function.decorator_list = []
        module = ast.parse("")
        module.body = [function]
        self.fields = {"disabled": 0, "show_in_website": 0, "route": "legacy/rice"}
        self.item = types.SimpleNamespace(get=self.fields.get, check_permission=Mock(),
                                          meta=types.SimpleNamespace(has_field=lambda key: True))
        self.frappe = types.SimpleNamespace(get_doc=Mock(return_value=self.item),
                                           db=types.SimpleNamespace(exists=Mock(return_value=True),
                                                                    get_value=Mock(return_value="products/rice")))
        self.permissions = types.ModuleType("esafepos.api.permissions")
        self.permissions.assert_outlet = Mock()
        self.utils = types.ModuleType("frappe.utils")
        self.utils.get_url = lambda route: "https://shop.example.test" + route
        namespace = {"frappe": self.frappe}
        exec(compile(module, str(source), "exec"), namespace)
        self.endpoint = namespace["product_public_link"]
        self.modules = patch.dict(sys.modules, {"esafepos.api.permissions": self.permissions,
                                                "frappe.utils": self.utils})
        self.modules.start()
        self.addCleanup(self.modules.stop)

    def test_only_published_website_route_is_returned(self):
        self.assertEqual(self.endpoint("RICE", "TILL"), {"url": "https://shop.example.test/products/rice"})
        self.permissions.assert_outlet.assert_called_once_with("TILL")
        self.item.check_permission.assert_called_once_with("read")
        self.frappe.db.get_value.assert_called_once_with("Website Item", {"item_code": "RICE", "published": 1}, "route")

    def test_private_and_disabled_products_have_no_public_link(self):
        self.frappe.db.get_value.return_value = None
        self.assertEqual(self.endpoint("RICE", "TILL"), {"url": ""})
        self.fields["disabled"] = 1
        self.frappe.db.get_value.reset_mock()
        self.assertEqual(self.endpoint("RICE", "TILL"), {"url": ""})
        self.frappe.db.get_value.assert_not_called()

    def test_outlet_and_item_read_rejections_propagate(self):
        self.permissions.assert_outlet.side_effect = PermissionError("outlet")
        with self.assertRaises(PermissionError):
            self.endpoint("RICE", "TILL")
        self.frappe.get_doc.assert_not_called()
        self.permissions.assert_outlet.side_effect = None
        self.item.check_permission.side_effect = PermissionError("item")
        with self.assertRaises(PermissionError):
            self.endpoint("RICE", "TILL")

    def test_legacy_item_must_already_be_public(self):
        self.frappe.db.exists.return_value = False
        self.assertEqual(self.endpoint("RICE", "TILL"), {"url": ""})
        self.fields["show_in_website"] = 1
        self.assertEqual(self.endpoint("RICE", "TILL"), {"url": "https://shop.example.test/legacy/rice"})


if __name__ == "__main__":
    unittest.main()

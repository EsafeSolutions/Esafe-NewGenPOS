"""Commercial item tools retain native prices, scope and promotion permissions."""
import ast
import math
from datetime import date
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


class ItemToolsTests(unittest.TestCase):
    def setUp(self):
        self.frappe = Mock()
        self.frappe.PermissionError = PermissionError
        self.frappe.throw.side_effect = self.throw
        self.frappe.has_permission.return_value = True
        self.profile = SimpleNamespace(name="Till", company="Shop")
        self.item = SimpleNamespace(name="RICE", stock_uom="Kg", disabled=0, has_variants=0, check_permission=Mock())
        self.price_list = SimpleNamespace(name="Buying", enabled=1, buying=1, selling=0, currency="LKR", check_permission=Mock())
        self.doc = Mock(name="native_doc")
        self.doc.name = "DOC-1"
        self.doc.modified = "v2"
        self.doc.has_permission.return_value = True
        self.created = None
        self.frappe.get_doc.side_effect = self.get_doc
        self.frappe.get_list.return_value = []
        self.ns = {"frappe": self.frappe, "_": lambda text: text, "math": math,
                   "_scope": Mock(return_value=(self.profile, ["WH"])), "_can_edit_prices": Mock(return_value=True),
                   "getdate": lambda value: date.fromisoformat(str(value)), "nowdate": lambda: "2026-12-23"}
        tree = ast.parse(Path(__file__).with_name("inventory_item_tools.py").read_text(encoding="utf-8"))
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        for fn in functions:
            fn.decorator_list = []
        exec(compile(ast.Module(body=functions, type_ignores=[]), "inventory_item_tools.py", "exec"), self.ns)

    @staticmethod
    def throw(message, kind=ValueError):
        raise kind(message)

    def get_doc(self, kind, name=None):
        if isinstance(kind, dict):
            self.created = kind
            return self.doc
        return {"Item": self.item, "Price List": self.price_list, "Item Price": self.doc, "POS Promotion": self.doc}[kind]

    def save(self, **kwargs):
        args = dict(pos_profile="Till", item_code="RICE", price_list="Buying", rate=40)
        args.update(kwargs)
        return self.ns["save_buying_price"](**args)

    def discount(self, **kwargs):
        args = dict(pos_profile="Till", item_code="RICE", title="Rice offer", discount_type="Percentage", discount_value=10)
        args.update(kwargs)
        return self.ns["add_discount"](**args)

    def test_buying_price_creates_native_generic_stock_unit_price(self):
        self.save(rate=0)
        self.assertEqual(self.created["price_list_rate"], 0)
        self.assertEqual(self.created["uom"], "Kg")
        self.assertEqual(self.created["buying"], 1)
        self.assertEqual(self.created["selling"], 0)
        self.assertNotIn("valuation_rate", self.created)
        self.doc.check_permission.assert_called_with("create")
        self.doc.insert.assert_called_once()

    def test_buying_price_checks_capability_and_native_permission(self):
        self.ns["_can_edit_prices"].return_value = False
        with self.assertRaises(PermissionError):
            self.save()
        self.doc.insert.assert_not_called()

    def test_buying_price_rejects_invalid_rate_and_mixed_selling_lists(self):
        for rate in (-1, "nan", "inf", "wrong"):
            with self.subTest(rate=rate), self.assertRaises(ValueError):
                self.save(rate=rate)
        self.price_list.selling = 1
        with self.assertRaises(ValueError):
            self.save()
        self.doc.insert.assert_not_called()

    def test_standing_query_excludes_supplier_batch_and_dated_prices(self):
        self.ns["_buying_price"](self.item, "Buying")
        query = self.frappe.get_list.call_args.kwargs
        for key in ("supplier", "customer", "batch_no", "valid_upto"):
            self.assertEqual(query["filters"][key], ["is", "not set"])
        self.assertIn(["uom", "=", "Kg"], query["or_filters"])

    def test_duplicate_and_stale_prices_never_save(self):
        self.frappe.get_list.return_value = [SimpleNamespace(name="PRICE-1", valid_from=None), SimpleNamespace(name="PRICE-2", valid_from=None)]
        with self.assertRaisesRegex(ValueError, "Multiple"):
            self.save()
        self.frappe.get_list.return_value = [SimpleNamespace(name="PRICE-1", valid_from=None)]
        with self.assertRaisesRegex(ValueError, "changed"):
            self.save(expected_modified="old")
        self.doc.save.assert_not_called()

    def test_updating_price_requires_native_write(self):
        self.frappe.get_list.return_value = [SimpleNamespace(name="PRICE-1", valid_from=None)]
        self.save(expected_modified="v2")
        self.doc.check_permission.assert_any_call("write")
        self.assertEqual(self.doc.price_list_rate, 40)
        self.doc.save.assert_called_once()

    def test_future_buying_prices_are_preserved_and_latest_current_is_selected(self):
        self.frappe.get_list.return_value = [SimpleNamespace(name="future", valid_from="2027-01-01"),
                                           SimpleNamespace(name="current", valid_from="2026-12-01"),
                                           SimpleNamespace(name="old", valid_from=None)]
        self.ns["_buying_price"](self.item, "Buying")
        self.frappe.get_doc.assert_called_with("Item Price", "current")

    def test_simple_rule_requires_exact_item_company_and_outlet(self):
        rule = SimpleNamespace(company="Shop", promotion_type="Simple Discount", apply_on_all=0,
                               requires_coupon=0, customer_eligibility="All Customers",
                               items=[SimpleNamespace(applies_to="Item", item_code="RICE", role="Buy")],
                               pos_profiles=[SimpleNamespace(pos_profile="Till")])
        rule.get = lambda key: getattr(rule, key, None)
        self.assertTrue(self.ns["_simple_rule"](rule, self.profile, self.item))
        for key, wrong in (("company", "Other"), ("apply_on_all", 1), ("requires_coupon", 1),
                           ("pos_profiles", [SimpleNamespace(pos_profile="Other")])):
            previous = getattr(rule, key)
            setattr(rule, key, wrong)
            self.assertFalse(self.ns["_simple_rule"](rule, self.profile, self.item))
            setattr(rule, key, previous)

    def test_discount_is_native_single_item_outlet_company_rule(self):
        self.discount(start_date="2026-12-23", end_date="2026-12-30")
        self.assertEqual(self.created["doctype"], "POS Promotion")
        self.assertEqual(self.created["company"], "Shop")
        self.assertEqual(self.created["pos_profiles"], [{"pos_profile": "Till"}])
        self.assertEqual(self.created["items"], [{"applies_to": "Item", "item_code": "RICE", "role": "Buy"}])
        self.assertEqual(self.created["requires_coupon"], 0)
        self.assertEqual(self.created["apply_on_all"], 0)
        self.assertEqual(self.created["stackable"], 0)
        self.doc.check_permission.assert_called_with("create")

    def test_discount_invalid_values_and_creation_permission(self):
        for kwargs in ({"discount_type": "Unknown"}, {"discount_value": 101}, {"discount_value": "nan"}, {"discount_value": -1}, {"title": ""}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.discount(**kwargs)
        self.frappe.has_permission.return_value = False
        with self.assertRaises(PermissionError):
            self.discount()
        self.doc.insert.assert_not_called()

    def test_status_change_rejects_unrelated_or_stale_rules(self):
        self.ns["_simple_rule"] = Mock(return_value=False)
        args = dict(pos_profile="Till", item_code="RICE", name="PROMO", status="Inactive", expected_modified="v2")
        with self.assertRaises(PermissionError):
            self.ns["set_discount_status"](**args)
        self.ns["_simple_rule"].return_value = True
        args["expected_modified"] = "old"
        with self.assertRaises(ValueError):
            self.ns["set_discount_status"](**args)
        self.doc.save.assert_not_called()


if __name__ == "__main__":
    unittest.main()

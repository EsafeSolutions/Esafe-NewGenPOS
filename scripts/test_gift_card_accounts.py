"""Gift-card account provisioning and redemption without a live ERP site."""
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
frappe = types.ModuleType("frappe")
frappe._ = lambda value: value
frappe.db = Mock()
frappe.get_doc = Mock()
frappe.get_all = Mock(return_value=[])
frappe.get_cached_value = Mock(return_value="O")
frappe.throw = lambda message: (_ for _ in ()).throw(ValueError(message))
utils = types.ModuleType("frappe.utils")
utils.flt = lambda value: float(value or 0)
utils.getdate = utils.now_datetime = utils.nowdate = Mock()
sys.modules["frappe"] = frappe
sys.modules["frappe.utils"] = utils
internal = types.ModuleType("esafepos.internal_accounts")
internal.fill_required_custom_fields = Mock()
sys.modules[internal.__name__] = internal
credit = types.ModuleType("esafepos.credit_sales")
credit._create_payment_account = Mock(return_value="Gift Card Clearing - O")
credit._valid_payment_account = Mock(return_value=True)
credit._dimensions = Mock(return_value={"branch": "Shop"})
credit._cost_center = Mock(return_value="Main - O")
credit.post = Mock()
sys.modules[credit.__name__] = credit
sales = types.ModuleType("esafepos.api.sales")
sales._doctype_of = lambda name: "POS Invoice"
sys.modules[sales.__name__] = sales
from esafepos import gift_cards


class GiftCardAccountsTests(unittest.TestCase):
    def setUp(self):
        frappe.get_doc.reset_mock()
        frappe.db.reset_mock()
        credit.post.reset_mock()
        credit._valid_payment_account.return_value = True

    def test_new_payment_method_uses_clearing_but_sale_keeps_liability(self):
        frappe.db.exists.side_effect = lambda dt, name: dt == "Item"
        with patch.object(gift_cards, "_account", return_value="Gift Cards - O"), patch.object(
            gift_cards, "payment_account", return_value="Gift Card Clearing - O"
        ), patch.object(gift_cards, "_setting", return_value=None):
            self.assertEqual(gift_cards.ensure_setup("Outlet"), "Gift Cards - O")
        payload = frappe.get_doc.call_args.args[0]
        self.assertEqual(payload["accounts"][0]["default_account"], "Gift Card Clearing - O")
        frappe.get_doc.return_value.insert.assert_called_with(ignore_permissions=True)

    def test_existing_liability_mapping_is_repaired(self):
        frappe.db.exists.return_value = True
        row = types.SimpleNamespace(company="Outlet", default_account="Gift Cards - O")
        mop = Mock(accounts=[row])
        frappe.get_doc.return_value = mop
        with patch.object(gift_cards, "_account", return_value="Gift Cards - O"), patch.object(
            gift_cards, "payment_account", return_value="Gift Card Clearing - O"
        ), patch.object(gift_cards, "_setting", return_value=None):
            gift_cards.ensure_setup("Outlet")
        self.assertEqual(row.default_account, "Gift Card Clearing - O")
        mop.save.assert_called_once_with(ignore_permissions=True)

    def test_invalid_existing_clearing_account_is_rejected(self):
        frappe.db.exists.return_value = True
        credit._valid_payment_account.return_value = False
        with self.assertRaises(ValueError):
            gift_cards.payment_account("Outlet")

    def test_redemption_debits_liability_and_clears_payment(self):
        invoice = types.SimpleNamespace(posting_date="2026-12-03")
        frappe.get_doc.side_effect = lambda *args: invoice if isinstance(args[0], str) else args[0]
        with patch.object(gift_cards, "_account", return_value="Gift Cards - O"), patch.object(
            gift_cards, "payment_account", return_value="Gift Card Clearing - O"
        ):
            gift_cards._book_redemption("POS-1", "Outlet", 250)
        entry = credit.post.call_args.args[0]
        debit, credit_line = entry["accounts"]
        self.assertEqual((debit["account"], debit["debit_in_account_currency"]), ("Gift Cards - O", 250))
        self.assertEqual((credit_line["account"], credit_line["credit_in_account_currency"]), ("Gift Card Clearing - O", 250))
        self.assertEqual(debit["branch"], "Shop")
        self.assertEqual(entry["posting_date"], invoice.posting_date)


if __name__ == "__main__":
    unittest.main()

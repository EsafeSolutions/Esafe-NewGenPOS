"""Return wallet ownership and exchange provisioning without a Frappe bench."""
import ast
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import sys


class ReturnCreditTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(Path(__file__).with_name("sales.py").read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_store_credit_recipient")
        self.frappe = Mock()
        self.frappe.throw.side_effect = ValueError
        self.frappe.get_doc.return_value.disabled = 0
        credit = SimpleNamespace(walk_ins=lambda: {"ESAFE POS Walk-in", "Outlet default"})
        namespace = dict(frappe=self.frappe, credit_sales=credit, cint=int,
                         walk_in=SimpleNamespace(RECEIPT_CUSTOMER_FIELD="linked"), _=lambda s: s)
        exec(compile(ast.Module(body=[node], type_ignores=[]), "sales.py", "exec"), namespace)
        self.resolve = namespace["_store_credit_recipient"]

    def invoice(self, customer="ESAFE POS Walk-in", linked=None):
        return SimpleNamespace(customer=customer, get=lambda key: linked)

    def test_walk_in_requires_named_recipient(self):
        with self.assertRaises(ValueError):
            self.resolve(self.invoice())
        with self.assertRaises(ValueError):
            self.resolve(self.invoice(), "Outlet default")

    def test_walk_in_can_credit_selected_customer(self):
        self.assertEqual(self.resolve(self.invoice(), "Alice"), "Alice")
        self.frappe.get_doc.return_value.check_permission.assert_called_once_with("read")

    def test_linked_receipt_credits_linked_customer(self):
        self.assertEqual(self.resolve(self.invoice(linked="Alice")), "Alice")
        with self.assertRaises(ValueError):
            self.resolve(self.invoice(linked="Alice"), "Bob")

    def test_named_invoice_cannot_redirect_credit(self):
        self.assertEqual(self.resolve(self.invoice("Alice")), "Alice")
        with self.assertRaises(ValueError):
            self.resolve(self.invoice("Alice"), "Bob")

    def test_disabled_customer_is_refused(self):
        self.frappe.get_doc.return_value.disabled = 1
        with self.assertRaises(ValueError):
            self.resolve(self.invoice(), "Alice")


class ExchangeAccountTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).parents[1] / "exchanges.py"
        self.frappe = Mock()
        self.frappe.get_cached_value.side_effect = lambda dt, company, field: "WA" if field == "abbr" else "LKR"
        self.frappe.throw.side_effect = ValueError
        self.valid = Mock(return_value=False)
        credit = SimpleNamespace(_bank_parent=lambda company: "Bank Assets", _valid_payment_account=self.valid)
        self.modules = patch.dict(sys.modules, {"esafepos.credit_sales": credit,
            "esafepos.internal_accounts": SimpleNamespace(fill_required_custom_fields=Mock())})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        tree = ast.parse(source.read_text(encoding="utf-8"))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
        self.ns = dict(frappe=self.frappe, _=lambda s: s, ACCOUNT_NAME="POS Exchange Clearing", MODE_OF_PAYMENT="Exchange")
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(source), "exec"), self.ns)

    def test_legacy_liability_uses_new_bank_ledger(self):
        self.frappe.db.exists.side_effect = lambda dt, name: name == "POS Exchange Clearing - WA"
        self.frappe.get_doc.return_value.insert.return_value.name = "POS Exchange Payment Clearing - WA"
        self.assertEqual(self.ns["_get_or_create_account"]("Shop"), "POS Exchange Payment Clearing - WA")
        fields = self.frappe.get_doc.call_args[0][0]
        self.assertEqual(fields["account_type"], "Bank")
        self.assertEqual(fields["root_type"], "Asset")
        self.assertEqual(fields["account_currency"], "LKR")

    def test_invalid_replacement_ledger_is_refused(self):
        self.frappe.db.exists.return_value = True
        with self.assertRaises(ValueError):
            self.ns["_get_or_create_account"]("Shop")

    def test_existing_payment_mapping_is_repaired(self):
        self.ns["_get_or_create_account"] = lambda company: "New clearing"
        row = SimpleNamespace(company="Shop", default_account="Old liability")
        mop = Mock(accounts=[row])
        self.frappe.get_doc.return_value = mop
        self.assertEqual(self.ns["ensure_setup"]("Shop"), "New clearing")
        self.assertEqual(row.default_account, "New clearing")
        mop.save.assert_called_once_with(ignore_permissions=True)

    def test_other_company_legacy_mapping_cannot_block_current_outlet(self):
        self.ns["_get_or_create_account"] = Mock(side_effect=lambda company: "Clearing - " + company)
        other = SimpleNamespace(company="Other", default_account="POS Exchange Clearing - OI")
        current = SimpleNamespace(company="Shop", default_account="Clearing - Shop")
        custom = SimpleNamespace(company="Custom", default_account="Custom bank")
        mop = Mock(accounts=[other, current, custom])
        self.frappe.get_doc.return_value = mop
        self.valid.side_effect = lambda account, company: account in ("Clearing - Shop", "Custom bank")
        self.assertEqual(self.ns["ensure_setup"]("Shop"), "Clearing - Shop")
        self.assertEqual(other.default_account, "Clearing - Other")
        self.assertEqual(custom.default_account, "Custom bank")
        self.ns["_get_or_create_account"].assert_called_once_with("Other")
        mop.save.assert_called_once_with(ignore_permissions=True)

    def test_valid_custom_mapping_is_reused_without_provisioning_or_save(self):
        self.ns["_get_or_create_account"] = Mock()
        self.valid.return_value = True
        mop = Mock(accounts=[SimpleNamespace(company="Shop", default_account="Custom bank")])
        self.frappe.get_doc.return_value = mop
        self.assertEqual(self.ns["ensure_setup"]("Shop"), "Custom bank")
        self.ns["_get_or_create_account"].assert_not_called()
        mop.save.assert_not_called()


if __name__ == "__main__":
    unittest.main()

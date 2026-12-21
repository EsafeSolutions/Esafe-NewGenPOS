"""Return and credit allocation boundaries; native posting is a site check."""
import ast
import importlib
import json
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from esafepos.api.test_b2b import Doc
from esafepos.api import test_b2b as b2b_fixtures


class ReturnTests(unittest.TestCase):
    def setUp(self):
        self.edge = b2b_fixtures.EndpointTests()
        self.edge.setUp()
        self.addCleanup(self.edge.tearDown)
        self.f, self.perms = self.edge.frappe, self.edge.permission
        self.perms.can_return, self.perms.can_exceed_return_window = Mock(return_value=True), Mock(return_value=False)
        self.api = importlib.reload(importlib.import_module("esafepos.api.b2b_returns"))
        self.source = Doc(doctype="Sales Invoice", name="INV-1", docstatus=1, company="Company", customer="C", currency="LKR",
            party_account_currency="LKR", debit_to="Debtors", esafepos_b2b_profile="Outlet", posting_date="2026-11-20", update_stock=1,
            items=[Doc(name="LINE-1", item_code="FEED", item_name="Feed pack", qty=10, conversion_factor=50, rate=100, uom="Pack", warehouse="Stores"),
                   Doc(name="LINE-2", item_code="FEED", item_name="Feed loose", qty=10, conversion_factor=1, rate=2, uom="Kg", warehouse="Stores")], taxes=[])
        self.docs = {self.source.name: self.source}
        self.api.document = Mock(side_effect=lambda profile, kind, name, **kwargs: self.docs[name])
        self.api.lock_customer, self.api.previous, self.api.audit = Mock(), Mock(return_value=None), Mock()
        self.f.get_cached_doc = Mock(side_effect=lambda kind, *args: Doc(restrict_returns_to_window=0) if kind == "EsafePOS Settings" else Doc(item_group="Feed", _user_tags="perishable,feed"))
        self.f.get_cached_value = Mock(return_value="LKR")
        self.prior = []
        self.f.db.sql.side_effect = lambda query, *args, **kw: self.prior if "select i.sales_invoice_item" in query else []
        self.restrictions, self.approvals = ModuleType("esafepos.return_restrictions"), ModuleType("esafepos.api.approval_requests")
        self.restrictions.assert_returnable = Mock()
        self.approvals.validate_return, self.approvals.consume = Mock(return_value="Manager"), Mock()
        modules = patch.dict(sys.modules, {"esafepos.return_restrictions": self.restrictions, "esafepos.api.approval_requests": self.approvals})
        modules.start(); self.addCleanup(modules.stop)
        mapper = patch("esafepos.erpnext_compat.make_return_doc", side_effect=self.mapped)
        self.mapper = mapper.start(); self.addCleanup(mapper.stop)
        self.payload = {"items": [{"name": "LINE-1", "qty": 2}], "posting_date": "2026-11-27", "reason": "Damaged packaging"}

    def mapped(self, kind, name):
        return Doc(doctype=kind, name=None, docstatus=0, company="Company", customer="C", currency="LKR", debit_to="Debtors", is_return=1, return_against=name,
            update_stock=1, items=[Doc(item_code=row.item_code, item_name=row.item_name, qty=-row.qty, conversion_factor=row.conversion_factor,
                rate=row.rate, uom=row.uom, warehouse="Default returns warehouse", sales_invoice_item=row.name) for row in self.source.items],
            taxes=[Doc(**tax.as_dict()) for tax in self.source.taxes], payments=[Doc(amount=-500)], advances=[Doc(allocated_amount=500)])

    def build(self, changes=None):
        return self.api._build("Outlet", self.source.name, dict(self.payload, **(changes or {})))

    def test_partial_return_preserves_row_unit_price_warehouse_and_creates_no_cash(self):
        doc = self.build()
        self.assertEqual(len(doc.items), 1)
        self.assertEqual((doc.items[0].sales_invoice_item, doc.items[0].qty, doc.items[0].stock_qty), ("LINE-1", -2, -100))
        self.assertEqual((doc.items[0].rate, doc.items[0].uom, doc.items[0].warehouse), (100, "Pack", "Stores"))
        self.assertEqual((doc.grand_total, doc.update_outstanding_for_self, doc.is_pos, doc.update_stock), (-200, 1, 0, 1))
        self.assertEqual((doc.payments, doc.advances, doc.paid_amount, doc.write_off_amount), ([], [], 0, 0))
        doc.insert.assert_not_called(); doc.submit.assert_not_called()

    def test_submitted_returns_consume_original_rows_in_stock_units(self):
        self.prior = [Doc(sales_invoice_item="LINE-1", item_code="FEED", qty=-1, conversion_factor=50)]
        self.assertEqual(self.api._remaining(self.source), {"LINE-1": 9, "LINE-2": 10})
        self.prior = [Doc(item_code="FEED", qty=-1, uom="Kg", conversion_factor=1)]
        self.assertEqual(self.api._remaining(self.source)["LINE-1"], 10)
        self.assertEqual(self.api._remaining(self.source)["LINE-2"], 9)
        self.prior[0].uom = None
        with self.assertRaisesRegex(ValueError,"unambiguous original"):self.api._remaining(self.source)

    def test_nan_zero_negative_duplicate_unknown_and_over_return_quantities_are_rejected(self):
        cases = [[{"name":"LINE-1","qty":qty}] for qty in (0, -1, "NaN", "Infinity", 11)]
        cases += [[{"name":"UNKNOWN","qty":1}], [{"name":"LINE-1","qty":1},{"name":"LINE-1","qty":1}], []]
        for items in cases:
            with self.subTest(items=items), self.assertRaises(ValueError): self.build({"items":items})

    def test_dates_and_reason_are_required_and_bounded(self):
        for changes in ({"posting_date":"2026-11-19"},{"posting_date":"2026-11-28"},{"reason":""},{"reason":"x"*1001}):
            with self.subTest(changes=changes), self.assertRaises(ValueError): self.build(changes)

    def test_native_read_return_permission_and_version_are_enforced(self):
        self.perms.can_return.return_value = False
        with self.assertRaises(PermissionError): self.build()
        self.perms.can_return.return_value = True
        self.f.get_meta.return_value.has_field = lambda field: field != "update_outstanding_for_self"
        with self.assertRaisesRegex(ValueError, "14 or newer"): self.build()
        self.f.get_meta.return_value.has_field = lambda field: True
        self.api.document.side_effect = PermissionError("native read refused")
        with self.assertRaises(PermissionError): self.build()

    def test_draft_pos_consolidated_return_foreign_and_other_outlet_sources_are_refused(self):
        for changes in ({"docstatus":0},{"is_return":1},{"is_pos":1},{"is_consolidated":1},{"currency":"USD"},{"party_account_currency":"USD"},{"esafepos_b2b_profile":"Other"}):
            before={key:self.source.get(key) for key in changes}
            for key,value in changes.items(): self.source.set(key,value)
            with self.subTest(changes=changes), self.assertRaises(ValueError): self.build()
            for key,value in before.items(): self.source.set(key,value)

    def test_return_window_and_product_rules_require_valid_approval(self):
        self.f.get_cached_doc.side_effect=lambda kind,*args: Doc(restrict_returns_to_window=1, return_window_days=1) if kind=="EsafePOS Settings" else Doc(_user_tags="perishable,feed")
        with self.assertRaisesRegex(ValueError,"return window"): self.build()
        doc = self.build({"approval_request":"APPROVED-RETURN"})
        self.approvals.validate_return.assert_called_with("APPROVED-RETURN", self.source.name)
        self.assertEqual(doc.esafepos_b2b_approval, "APPROVED-RETURN")
        self.assertEqual(self.restrictions.assert_returnable.call_args.args[0][0]["tags"], ["perishable","feed"])
        self.assertTrue(self.restrictions.assert_returnable.call_args.kwargs["approved"])
        self.restrictions.assert_returnable.side_effect = ValueError("Never return this item")
        with self.assertRaisesRegex(ValueError,"Never return"): self.build({"approval_request":"APPROVED-RETURN"})

    def test_actual_taxes_and_fixed_invoice_discounts_are_proportional(self):
        self.source.discount_amount = 102
        self.source.taxes = [Doc(charge_type="Actual",tax_amount=51)]
        doc = self.build()
        self.assertAlmostEqual(doc.discount_amount, -20)
        self.assertAlmostEqual(doc.taxes[0].tax_amount, -10)

    def test_separate_delivery_invoice_does_not_move_stock_in_credit_note(self):
        self.source.update_stock = 0
        self.source.items[0].delivery_note = "DN-1"
        self.assertEqual(self.build().update_stock, 0)
        info = self.api.returnable_items("Outlet", self.source.name)
        self.assertEqual(info["delivery_notes"], ["DN-1"])

    def test_partial_tracked_return_passes_explicit_serial_and_batch_to_native_validation(self):
        doc = self.build({"items":[{"name":"LINE-1","qty":1,"serial_no":"SERIAL-1","batch_no":"BATCH-1"}]})
        self.assertEqual((doc.items[0].serial_no,doc.items[0].batch_no,doc.items[0].use_serial_batch_fields), ("SERIAL-1","BATCH-1",1))
        self.assertIsNone(doc.items[0].serial_and_batch_bundle)

    def test_save_is_a_draft_and_response_retry_returns_the_same_note(self):
        self.api._build = Mock(return_value=self.build())
        result = self.api.save_return("Outlet",self.source.name,self.payload,200,"return-request-identity")
        doc=self.api._build.return_value
        doc.insert.assert_called_once();doc.submit.assert_not_called()
        self.assertEqual(result["docstatus"],0)
        self.api.previous.return_value=doc
        self.api.save_return("Outlet",self.source.name,self.payload,200,"return-request-identity")
        doc.insert.assert_called_once()

    def test_changed_reviewed_amount_is_refused_before_save(self):
        with self.assertRaisesRegex(ValueError,"credit amount changed"):
            self.api.save_return("Outlet",self.source.name,self.payload,199,"return-request-identity")

    def test_zero_value_item_can_be_returned_but_positive_credit_total_is_invalid(self):
        self.source.items[0].rate = 0
        doc = self.build()
        self.api._review_total(doc, 0)
        doc.grand_total = 10
        with self.assertRaises(ValueError):self.api._review_total(doc, 10)

    def draft(self):
        doc=self.build();doc.name="CN-1";doc.modified="v1";doc.esafepos_b2b_key="key";self.docs[doc.name]=doc
        return doc

    def test_submit_rechecks_returns_made_since_draft_was_saved(self):
        doc=self.draft()
        self.prior=[Doc(sales_invoice_item="LINE-1",item_code="FEED",qty=-9,conversion_factor=50)]
        with self.assertRaisesRegex(ValueError,"remaining original"):
            self.api.submit_return("Outlet",doc.name,"v1",200)
        doc.submit.assert_not_called()

    def test_new_return_drops_mapped_redemption_and_customer_program_defaults(self):
        mapped = self.mapped("Sales Invoice", self.source.name)
        mapped.loyalty_program = "New customer program"
        mapped.redeem_loyalty_points = 1
        mapped.loyalty_points, mapped.loyalty_amount = 10, 10
        self.mapper.side_effect = None
        self.mapper.return_value = mapped
        doc = self.build()
        self.assertIsNone(doc.loyalty_program)
        self.assertEqual((doc.redeem_loyalty_points, doc.loyalty_points, doc.loyalty_amount), (0, 0, 0))

    def test_existing_draft_is_repaired_before_native_submit(self):
        doc = self.draft()
        doc.redeem_loyalty_points = 1
        doc.loyalty_points, doc.loyalty_amount = 20, 20
        doc.loyalty_redemption_account = "Old expense"
        doc.loyalty_redemption_cost_center = "Old center"

        def native_submit():
            self.assertIsNone(doc.loyalty_program)
            self.assertEqual((doc.redeem_loyalty_points, doc.loyalty_points, doc.loyalty_amount), (0, 0, 0))
            self.assertIsNone(doc.loyalty_redemption_account)
            self.assertIsNone(doc.loyalty_redemption_cost_center)
            doc.docstatus = 1

        doc.submit.side_effect = native_submit
        self.api.submit_return("Outlet", doc.name, "v1", 200)
        self.assertEqual((doc.grand_total, doc.update_outstanding_for_self), (-200, 1))

    def test_desk_prevalidation_uses_original_program_without_enrolling_old_sale(self):
        doc = self.draft()
        for program in (None, "Original Rewards"):
            self.source.loyalty_program = program
            doc.loyalty_program = "Customer's current program"
            doc.redeem_loyalty_points = 1
            self.api.prepare_return_loyalty(doc)
            self.assertEqual(doc.loyalty_program, program)
            self.assertEqual(doc.redeem_loyalty_points, 0)
        self.source.loyalty_program = "Original Rewards"
        self.assertEqual(self.build().loyalty_program, "Original Rewards")

    def test_loyalty_preparation_does_not_change_unrelated_native_invoices(self):
        doc = Doc(is_return=1, loyalty_program="Native", redeem_loyalty_points=1, loyalty_amount=10)
        self.api.prepare_return_loyalty(doc)
        self.assertEqual((doc.loyalty_program, doc.redeem_loyalty_points, doc.loyalty_amount), ("Native", 1, 10))
        self.api.document.assert_not_called()

    def test_native_desk_hook_cannot_change_source_party_unit_price_or_stock_policy(self):
        doc=self.draft()
        for field,value in (("customer","OTHER"),("company","Other"),("update_stock",0),("update_outstanding_for_self",0)):
            old=doc.get(field);doc.set(field,value)
            with self.subTest(field=field), self.assertRaises(ValueError):self.api.validate_return(doc)
            doc.set(field,old)
        doc.items[0].rate=101
        with self.assertRaisesRegex(ValueError,"discounted rate"):self.api.validate_return(doc)

    def test_return_conversion_warehouse_and_handling_outlet_are_preserved(self):
        doc=self.draft()
        doc.items[0].conversion_factor=1
        with self.assertRaisesRegex(ValueError,"conversion factor"):self.api.validate_return(doc)
        doc.items[0].conversion_factor=50;doc.items[0].warehouse="Other warehouse"
        with self.assertRaisesRegex(ValueError,"return warehouse"):self.api.validate_return(doc)
        with self.assertRaisesRegex(ValueError,"credit note outlet"):
            self.api.submit_return("Other outlet",doc.name,"v1",200)

    def test_submit_has_native_permission_stale_and_duplicate_guards(self):
        doc=self.draft()
        with self.assertRaisesRegex(ValueError,"changed"):
            self.api.submit_return("Outlet",doc.name,"stale",200)
        result=self.api.submit_return("Outlet",doc.name,"v1",200)
        self.assertEqual(result["docstatus"],1)
        self.api.submit_return("Outlet",doc.name,"v1",200)
        doc.submit.assert_called_once()

    def test_approval_is_consumed_only_after_native_submission(self):
        doc=self.draft();doc.esafepos_b2b_approval="APPROVED-RETURN"
        self.api.validate_return(doc)
        self.approvals.consume.assert_not_called()
        self.api.consume_approval(doc)
        self.approvals.consume.assert_called_with("APPROVED-RETURN","Sales Invoice: CN-1")

    def test_unrelated_native_documents_are_not_affected_by_hooks(self):
        self.api.validate_return(Doc(doctype="Sales Invoice",is_return=0))
        self.api.validate_return(Doc(doctype="Sales Invoice",is_return=1))
        self.api.document.assert_not_called()

    def test_python37_grammar(self):
        ast.parse(Path(__file__).with_name("b2b_returns.py").read_text(encoding="utf-8"),feature_version=(3,7))

    def test_native_credit_note_print_uses_dedicated_format_and_native_permissions(self):
        printing = importlib.reload(importlib.import_module("esafepos.api.esafe_printing"))
        doc = self.draft()
        self.f.get_doc = Mock(return_value=doc)
        self.f.db.exists.return_value = True
        result, fmt = printing._print_document("Sales Invoice", doc.name)
        self.assertEqual(fmt, "ESAFE B2B Credit Note")
        doc.check_permission.assert_any_call("read")
        doc.check_permission.assert_any_call("print")


class CreditAllocationTests(unittest.TestCase):
    def setUp(self):
        self.edge=b2b_fixtures.EndpointTests();self.edge.setUp();self.addCleanup(self.edge.tearDown)
        self.api,self.f=self.edge.payments,self.edge.frappe
        self.credit=Doc(doctype="Sales Invoice",name="CN-1",is_return=1,docstatus=1,company="Company",customer="C",currency="LKR",debit_to="Debtors")
        self.targets=[Doc(name="INV-2",outstanding_amount=700,currency="LKR",debit_to="Debtors"),Doc(name="INV-3",outstanding_amount=500,currency="LKR",debit_to="Debtors")]
        self.available=Doc(reference_type="Sales Invoice",reference_name="CN-1",amount=1000,currency="LKR")
        self.rec=Doc(payments=[self.available],invoices=[Doc(invoice_type="Sales Invoice",invoice_number=row.name,outstanding_amount=row.outstanding_amount) for row in self.targets])
        self.rec.get_unreconciled_entries,self.rec.allocate_entries,self.rec.reconcile=Mock(),Mock(),Mock()
        self.f.get_doc=Mock(return_value=self.credit)
        for name,value in {"lock_customer":Mock(),"_prior":Mock(return_value=None),"document":Mock(return_value=self.credit),"_account":Mock(),"_open_invoices":Mock(return_value=self.targets),"_reconciliation":Mock(return_value=self.rec),"audit":Mock(),"_receipt":lambda doc:doc}.items():
            patcher=patch.object(self.api,name,value);patcher.start();self.addCleanup(patcher.stop)
        recorder=patch.object(self.api,"_record",side_effect=lambda kind,value:Doc(doctype=kind,name="ALLOCATION-1",**value));recorder.start();self.addCleanup(recorder.stop)

    def apply(self,amount=600,selections=None):
        return self.api.apply_credit_note("Outlet","C","CN-1",selections or [{"name":"INV-2","amount":amount}],"credit-request-identity")

    def test_partial_credit_uses_native_reconciliation_and_records_non_cash_receipt(self):
        receipt=self.apply()
        self.rec.reconcile.assert_called_once()
        args=self.rec.allocate_entries.call_args.args[0]
        self.assertEqual(args["payments"][0]["amount"],600)
        self.assertEqual(args["invoices"][0]["outstanding_amount"],600)
        self.assertEqual(self.rec.receivable_payable_account,"Debtors")
        self.assertEqual(json.loads(receipt.rows)[0]["method"],"Credit note")
        self.assertEqual(receipt.collection_context,"Credit note allocation")

    def test_cross_customer_company_currency_pos_and_non_credit_sources_are_refused(self):
        for field,value in (("customer","OTHER"),("company","Other"),("currency","USD"),("is_pos",1),("is_return",0),("docstatus",2)):
            old=self.credit.get(field);self.credit.set(field,value)
            with self.subTest(field=field),self.assertRaises(ValueError):self.apply()
            self.credit.set(field,old)
        self.rec.reconcile.assert_not_called()

    def test_native_journal_permissions_are_required(self):
        self.f.has_permission.side_effect=lambda kind,action:kind!="Journal Entry"
        with self.assertRaises(PermissionError):self.apply()
        self.rec.reconcile.assert_not_called()

    def test_used_credit_and_over_credit_or_invoice_amount_are_refused(self):
        for amount in (1001,701):
            with self.subTest(amount=amount),self.assertRaises(ValueError):self.apply(amount)
        self.rec.payments=[]
        with self.assertRaisesRegex(ValueError,"no longer available"):self.apply()
        self.rec.reconcile.assert_not_called()

    def test_allocations_cannot_cross_receivable_accounts_or_use_unknown_invoices(self):
        self.targets[0].debit_to="Other receivable"
        with self.assertRaises(ValueError):self.apply()
        with self.assertRaises(ValueError):self.apply(selections=[{"name":"OTHER-CUSTOMER-INVOICE","amount":600}])
        self.rec.reconcile.assert_not_called()

    def test_retry_never_reconciles_twice(self):
        original=self.apply()
        self.api._prior.return_value=original
        self.assertIs(self.apply(),original)
        self.rec.reconcile.assert_called_once()


if __name__ == "__main__":unittest.main()

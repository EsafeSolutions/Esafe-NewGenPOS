"""B2B sharing permissions, signed-link boundaries and actual document HTML.

Native document/PDF I/O is injected; these tests do not post money or send messages.
"""
import ast
import base64
import json
from pathlib import Path
import re
import runpy
import sys
import time
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from esafepos.api.test_b2b import Doc


class B2BSharingTests(unittest.TestCase):
    def setUp(self):
        self.flags = {}
        self.profile = Doc(name="Cashier 2", company="Weerakoon Agro")
        self.invoice = Doc(doctype="Sales Invoice", name="ACC-SINV-2026-00008", docstatus=1, status="Unpaid",
            company=self.profile.company, customer="CUST-001", currency="LKR", esafepos_b2b_profile=self.profile.name,
            posting_date="2026-11-28", due_date="2026-12-28", debit_to="Debtors - WA", party_account_currency="LKR",
            net_total=253750, grand_total=253750, rounded_total=253750, total_taxes_and_charges=0, outstanding_amount=203750,
            po_no="PO-0021", terms="Payment within 30 days", remarks="Thank you for your business.",
            items=[Doc(item_code="00001", item_name="[Super Feed] Layer Pallet", description="Animal feed", uom="Kg", qty=25,
                       price_list_rate=8500, rate=8450, discount_amount=50, discount_percentage=0.588, amount=211250),
                   Doc(item_code="00003", item_name="[Super Feed] Grower", uom="Kg", qty=5, price_list_rate=8500,
                       rate=8500, discount_amount=0, discount_percentage=0, amount=42500)], taxes=[])
        self.payment = Doc(doctype="Payment Entry", name="ACC-PAY-2026-00018", docstatus=1, company=self.profile.company,
            party_type="Customer", party="CUST-001", payment_type="Receive", posting_date="2026-11-28",
            esafepos_b2b_profile=self.profile.name, paid_from_account_currency="LKR", paid_amount=50000,
            mode_of_payment="Bank Transfer", reference_no="TRF-250", reference_date="2026-11-28",
            references=[Doc(reference_doctype="Sales Invoice", reference_name=self.invoice.name, allocated_amount=50000)])
        self.cheque = Doc(doctype="EsafePOS Customer Cheque", name="CHQ-001", company=self.profile.company,
            customer="CUST-001", status="Received", amount=20000, reference_no="CQ-2891", cheque_date="2026-12-02", bank="Commercial Bank")
        self.settlement = Doc(doctype="EsafePOS B2B Settlement", name="B2B-PAY-00021", docstatus=0, company=self.profile.company,
            customer="CUST-001", currency="LKR", pos_profile=self.profile.name, posting_date="2026-11-28", amount=70000,
            rows=json.dumps([{"payment": self.payment.name}, {"cheque": self.cheque.name, "allocations": [{"doctype": "Sales Invoice", "name": self.invoice.name, "amount": 20000}]}]))
        self.docs = {(doc.doctype, doc.name): doc for doc in (self.invoice, self.payment, self.cheque, self.settlement)}
        f = ModuleType("frappe")
        f._ = lambda value: value
        f.whitelist = lambda **kw: lambda fn: fn
        f.PermissionError = PermissionError
        f.throw = lambda message, error=ValueError: (_ for _ in ()).throw(error(message))
        f.get_doc = Mock(side_effect=lambda kind, name: self.docs[(kind, name)])
        f.get_cached_value = Mock(side_effect=self.cached)
        f.local = Doc(response=Doc())
        f.db = Mock()
        f.db.exists.side_effect = lambda kind, name: (kind, name) in self.docs
        f.db.table_exists.return_value = True
        f.db.get_value.side_effect = lambda kind, name, field: self.docs.get((kind, name), Doc()).get(field)
        f.db.get_single_value.return_value = 0
        f.db.sql.side_effect = lambda query, args: [[20000 if "Customer Cheque" in query else 68000]]
        utils = ModuleType("frappe.utils")
        utils.cint = lambda value=0: int(value or 0)
        utils.flt = lambda value=0: float(value or 0)
        utils.fmt_money = lambda value, currency=None: "{} {:,.2f}".format(currency, value)
        utils.get_url = lambda: "https://shop.example.test"
        utils.nowdate = lambda: "2026-11-28"
        utils.now_datetime = lambda: "2026-11-28 18:30:00"
        utils.strip_html = lambda value: re.sub(r"<[^>]*>", "", value)
        b2b = ModuleType("esafepos.api.b2b")
        b2b.context = Mock(return_value=(self.profile, "LKR"))
        b2b.customer_doc = Mock(return_value=Doc(name="CUST-001"))
        b2b.document = Mock(side_effect=lambda profile, kind, name: f.get_doc(kind, name))
        payments = ModuleType("esafepos.api.b2b_payments")
        payments._pay_context = Mock(return_value=(self.profile, "LKR"))
        payments.settlement_receipt = Mock()
        permissions = ModuleType("esafepos.api.permissions")
        permissions.assert_outlet = Mock()
        features = ModuleType("esafepos.features")
        features.enabled = lambda key: self.flags.get(key, True)
        digital = ModuleType("esafepos.digital_receipts")
        digital._secret = lambda: b"b2b-test-key-never-used-on-a-site"
        digital._safe_logo = lambda value: value or None
        settings = ModuleType("esafepos.api.settings")
        settings.effective_receipt = Mock(return_value={"receipt_header": "Sales and distribution", "receipt_footer": "Thank you", "receipt_address": "Colombo, Sri Lanka"})
        credit = ModuleType("esafepos.credit_sales")
        credit.owed = Mock(return_value=321750)
        messaging = ModuleType("esafepos.api.messaging")
        messaging.config = Mock(return_value={"enabled": 1, "whatsapp_enabled": 1, "image_enabled": 1, "country_code": "94"})
        pdf = ModuleType("frappe.utils.pdf")
        pdf.get_pdf = Mock(return_value=b"%PDF-1.4\nfixture\n%%EOF")
        response = ModuleType("frappe.utils.response")
        response.build_response = Mock(side_effect=lambda kind: Doc(headers={}))
        self.render = self.template_renderer()
        f.render_template = Mock(side_effect=lambda template, values: self.render(template, values))
        modules = patch.dict(sys.modules, {"frappe": f, "frappe.utils": utils, "frappe.utils.pdf": pdf, "frappe.utils.response": response, "esafepos.api.b2b": b2b,
            "esafepos.api.b2b_payments": payments, "esafepos.api.permissions": permissions, "esafepos.features": features,
            "esafepos.digital_receipts": digital, "esafepos.api.settings": settings, "esafepos.credit_sales": credit, "esafepos.api.messaging": messaging})
        modules.start()
        self.addCleanup(modules.stop)
        self.f, self.b2b, self.payments, self.permissions, self.credit, self.messaging, self.pdf = f, b2b, payments, permissions, credit, messaging, pdf
        self.api = runpy.run_path(str(Path(__file__).with_name("b2b_sharing.py")))

    @staticmethod
    def template_renderer():
        from jinja2 import Environment, FileSystemLoader, StrictUndefined
        env = Environment(loader=FileSystemLoader(str(Path(__file__).parents[1])), autoescape=True, undefined=StrictUndefined)
        env.globals["_"] = lambda text: text
        return lambda name, values: env.get_template(name).render(**values)

    def cached(self, kind, name, field):
        return {("POS Profile", "company"): self.profile.company, ("Company", "default_currency"): "LKR",
                ("Customer", "customer_name"): "Weerakoon Farm Supplies", ("Customer", "mobile_no"): "0771234567",
                ("Account", "account_currency"): "LKR"}.get((kind, field))

    def prepare(self, doc=None):
        doc = doc or self.invoice
        return self.api["prepare"](self.profile.name, doc.doctype, doc.name)

    def args(self, doc=None, balance=True):
        return self.api["_link_args"](doc or self.invoice, self.profile.name, balance)

    def public(self, args=None):
        return self.api["public_document"](**(args or self.args()))

    def test_prepare_uses_native_scoped_document_and_print_permissions(self):
        result = self.prepare()
        self.b2b.context.assert_called_with(self.profile.name)
        self.b2b.document.assert_called_with(self.profile.name, self.invoice.doctype, self.invoice.name)
        self.invoice.check_permission.assert_called_with("print")
        self.b2b.customer_doc.assert_called_with("CUST-001")
        self.assertIn("/b2b-invoice?", result["url"])
        self.assertIn("Customer outstanding: LKR 321,750.00", result["message"])
        self.assertIn("Invoice outstanding: LKR 203,750.00", result["message"])

    def test_native_document_permission_failure_is_not_bypassed(self):
        self.b2b.document.side_effect = PermissionError("document refused")
        with self.assertRaises(PermissionError): self.prepare()

    def test_print_permission_failure_blocks_pdf_and_link(self):
        self.invoice.check_permission.side_effect = PermissionError("print refused")
        for endpoint in ("prepare", "export_pdf"):
            with self.subTest(endpoint=endpoint), self.assertRaises(PermissionError):
                self.api[endpoint](self.profile.name, self.invoice.doctype, self.invoice.name)
        self.pdf.get_pdf.assert_not_called()

    def test_payment_receipt_reuses_payment_capability_and_outlet_gates(self):
        self.prepare(self.payment)
        self.payments._pay_context.assert_called_with(self.profile.name)
        self.permissions.assert_outlet.assert_called_with(self.profile.name)
        self.payment.check_permission.assert_any_call("read")
        self.payment.check_permission.assert_any_call("print")
        self.payment.company = "Another company"
        with self.assertRaises(PermissionError): self.prepare(self.payment)

    def test_payment_must_be_submitted_customer_receive(self):
        for changes in ({"party_type": "Supplier"}, {"payment_type": "Pay"}, {"docstatus": 0}, {"docstatus": 2}):
            before = {key: self.payment.get(key) for key in changes}
            for key, value in changes.items(): self.payment.set(key, value)
            with self.subTest(changes=changes), self.assertRaises((PermissionError, ValueError)): self.prepare(self.payment)
            for key, value in before.items(): self.payment.set(key, value)

    def test_grouped_receipt_reuses_native_envelope_scope(self):
        self.prepare(self.settlement)
        self.payments.settlement_receipt.assert_called_with(self.profile.name, self.settlement.name)
        self.payments.settlement_receipt.side_effect = PermissionError("wrong outlet")
        with self.assertRaises(PermissionError): self.prepare(self.settlement)

    def test_cancelled_pos_and_unlisted_documents_cannot_be_shared(self):
        self.invoice.docstatus = 2
        with self.assertRaises(ValueError): self.prepare()
        self.invoice.docstatus, self.invoice.is_pos = 1, 1
        with self.assertRaises(ValueError): self.prepare()
        with self.assertRaises(PermissionError): self.api["prepare"](self.profile.name, "Journal Entry", "JE")

    def test_draft_obeys_native_print_setting_and_has_no_customer_link(self):
        self.invoice.docstatus = 0
        with self.assertRaises(ValueError): self.prepare()
        self.f.db.get_single_value.return_value = 1
        result = self.prepare()
        self.assertIsNone(result["url"])
        self.assertTrue(result["document"]["draft"])
        self.assertIn("DRAFT", result["html"])
        self.assertIn("DRAFT", result["message"])

    def test_valid_link_does_not_require_guest_desk_permissions(self):
        args = self.args()
        self.invoice.check_permission.side_effect = PermissionError("Guest")
        value = self.public(args)
        self.assertEqual(value["customer"], "CUST-001")
        self.b2b.context.assert_not_called()

    def test_token_tampering_is_rejected_before_balances_are_read(self):
        args = self.args()
        for changes in ({"t": "P"}, {"i": "OTHER"}, {"p": "Other outlet"}, {"e": args["e"]+1}, {"b": 0},
                        {"s": "forged"}, {"s": "සිංහල"}, {"e": "bad"}, {"b": "true"}, {"t": "X"}, {"s": None}):
            with self.subTest(changes=changes), self.assertRaises(self.api["InvalidB2BLink"]): self.public(dict(args, **changes))
        self.credit.owed.assert_not_called()

    def test_token_expiry_and_missing_document_are_rejected(self):
        args = self.args()
        with patch("time.time", return_value=args["e"]+1), self.assertRaises(self.api["InvalidB2BLink"]): self.public(args)
        self.docs.pop((self.invoice.doctype, self.invoice.name))
        with self.assertRaises(self.api["InvalidB2BLink"]): self.public(args)

    def test_signed_links_are_bound_to_current_customer_company_and_origin(self):
        args = self.args()
        for field, value in (("customer", "OTHER"), ("company", "Other company"), ("esafepos_b2b_profile", "Other outlet")):
            old = self.invoice.get(field)
            self.invoice.set(field, value)
            with self.subTest(field=field), self.assertRaises(self.api["InvalidB2BLink"]): self.public(args)
            self.invoice.set(field, old)

    def test_cancellation_draft_conversion_or_module_off_invalidates_link(self):
        args = self.args()
        for state in (0, 2):
            self.invoice.docstatus = state
            with self.assertRaises(self.api["InvalidB2BLink"]): self.public(args)
        self.invoice.docstatus = 1
        self.flags["enable_regular_invoices"] = False
        with self.assertRaises(self.api["InvalidB2BLink"]): self.public(args)

    def test_public_balance_is_fresh_and_bound_to_customer_company(self):
        args = self.args()
        first = self.public(args)
        self.credit.owed.return_value = 271750
        self.invoice.outstanding_amount = 153750
        second = self.public(args)
        self.assertEqual(first["account"]["outstanding"] - second["account"]["outstanding"], 50000)
        self.assertEqual(second["invoice_outstanding"], 153750)
        self.credit.owed.assert_called_with("CUST-001", self.profile.company)
        overdue_query, params = self.f.db.sql.call_args_list[0].args
        self.assertEqual(params["customer"], "CUST-001")
        self.assertEqual(params["company"], self.profile.company)
        self.assertIn("account_currency", overdue_query)
        self.assertIn("conversion_rate", overdue_query)

    def test_negative_balance_is_customer_credit_and_pending_cheques_stay_separate(self):
        self.credit.owed.return_value = -1200
        account = self.prepare()["document"]["account"]
        self.assertEqual((account["outstanding"], account["credit"], account["pending_cheques"]), (0, 1200, 20000))

    def test_disabled_balance_and_explicit_document_only_link_disclose_no_totals(self):
        self.assertIsNone(self.public(self.args(balance=False))["account"])
        self.credit.owed.assert_not_called()
        self.flags["enable_customer_balances"] = False
        result = self.prepare()
        self.assertIsNone(result["document"]["account"])
        self.assertNotIn("Customer outstanding:", result["message"])

    def test_account_query_errors_do_not_become_a_false_zero(self):
        self.credit.owed.side_effect = RuntimeError("database down")
        with self.assertRaises(RuntimeError): self.prepare()

    def test_rounding_and_foreign_party_account_currency_are_preserved(self):
        self.invoice.currency = "USD"
        self.invoice.grand_total, self.invoice.rounded_total, self.invoice.rounding_adjustment = 153.54, 154, .46
        result = self.prepare()
        self.assertEqual(result["document"]["total"], 154)
        self.assertIn("Total: USD 154.00", result["message"])
        self.assertIn("Invoice outstanding: LKR 203,750.00", result["message"])
        self.assertIn("LKR 203,750.00", result["html"])
        self.invoice.disable_rounded_total = 1
        result = self.prepare()
        self.assertEqual(result["document"]["total"], 153.54)
        self.assertEqual(result["document"]["rounding"], 0)

    def test_actual_template_includes_lines_discounts_totals_and_escaped_customer(self):
        original = self.f.get_cached_value.side_effect
        self.f.get_cached_value.side_effect = lambda kind, name, field: '<img src=x onerror="alert(1)">' if field == "customer_name" else original(kind, name, field)
        self.invoice.remarks = '<b>Safe note</b><script>alert(1)</script>'
        result = self.prepare()
        self.assertIn("[Super Feed] Grower", result["html"])
        self.assertIn("Discount / unit", result["html"])
        self.assertIn("LKR 253,750.00", result["html"])
        self.assertIn("LKR 321,750.00", result["html"])
        self.assertNotIn('<img src=x', result["html"])
        self.assertIn("&lt;img", result["html"])
        self.assertNotIn("<script>", result["html"])
        self.assertNotIn("debit_to", json.dumps(result["document"]))
        self.assertNotIn("Stores - WA", result["html"])

    def test_addresses_tax_ids_and_discounted_tax_use_native_values(self):
        self.invoice.address_display = "<p>Farm Road<br>Colombo</p>"
        self.invoice.shipping_address, self.invoice.tax_id = "Delivery warehouse", "TAX-778"
        self.invoice.discount_amount, self.invoice.grand_total, self.invoice.rounded_total = 1000, 252750, 252750
        self.invoice.taxes = [Doc(description="VAT", tax_amount=1200, tax_amount_after_discount_amount=1000)]
        result = self.prepare()
        self.assertEqual(result["document"]["taxes"][0]["amount"], 1000)
        self.assertEqual(result["document"]["additional_discount"], 1000)
        self.assertIn("Farm Road\nColombo", result["html"])
        self.assertIn("Delivery warehouse", result["html"])
        self.assertIn("TAX-778", result["html"])
        self.assertIn("Additional discount", result["html"])
        self.assertIn("LKR 252,750.00", result["html"])

    def test_receipt_separates_posted_money_pending_cheques_and_cancelled_payments(self):
        result = self.prepare(self.settlement)
        value = result["document"]
        self.assertEqual((value["total"], value["posted_total"], value["pending_total"]), (70000, 50000, 20000))
        self.assertIn("CQ-2891", result["html"])
        self.assertIn("2026-12-02", result["html"])
        self.assertIn("Commercial Bank", result["html"])
        self.assertIn("Awaiting clearance", result["html"])
        self.assertFalse(value["draft"])
        self.payment.docstatus = 2
        result = self.prepare(self.settlement)
        self.assertEqual(result["document"]["posted_total"], 0)
        self.assertIn("Cancelled", result["html"])
        self.cheque.status = "Cancelled"
        self.assertIsNone(self.prepare(self.settlement)["url"])

    def test_cheque_clearance_is_reflected_on_existing_customer_link(self):
        args = self.args(self.settlement)
        self.cheque.status = "Cleared"
        result = self.public(args)
        self.assertEqual((result["posted_total"], result["pending_total"]), (70000, 0))
        self.payment.docstatus = 2
        self.cheque.status = "Bounced"
        with self.assertRaises(self.api["InvalidB2BLink"]): self.public(args)

    def test_cross_customer_receipt_reference_is_refused(self):
        self.payment.party = "OTHER"
        with self.assertRaises(PermissionError): self.prepare(self.settlement)
        self.payment.party, self.cheque.customer = "CUST-001", "OTHER"
        with self.assertRaises(PermissionError): self.prepare(self.settlement)

    def test_foreign_allocations_are_filtered_out_of_receipt(self):
        self.invoice.customer = "OTHER"
        result = self.prepare(self.payment)
        self.assertEqual(result["document"]["payments"][0]["allocations"], [])
        self.assertNotIn(self.invoice.name, result["html"])

    def test_cancelled_existing_advance_does_not_appear_as_applied(self):
        self.settlement.rows = json.dumps([{"source_doctype": "Payment Entry", "source": self.payment.name, "amount": 1000}])
        self.assertEqual(self.prepare(self.settlement)["document"]["advance_applied"], 1000)
        self.payment.docstatus = 2
        result = self.prepare(self.settlement)
        self.assertEqual(result["document"]["advance_applied"], 0)
        self.assertIn("Source cancelled", result["html"])
        self.assertIsNone(result["url"])

    def test_pdf_reauthorizes_and_renders_the_same_customer_template(self):
        result = self.api["export_pdf"](self.profile.name, self.invoice.doctype, self.invoice.name)
        self.assertTrue(base64.b64decode(result["data"]).startswith(b"%PDF-"))
        self.assertEqual(result["filename"], self.invoice.name + ".pdf")
        html, opts = self.pdf.get_pdf.call_args.args
        self.assertEqual(html, result["details"]["html"])
        self.assertEqual(opts["page-size"], "A4")
        self.invoice.check_permission.assert_called_with("print")

    def test_empty_or_oversize_pdf_is_not_returned_as_a_success(self):
        for content in (b"", b"%PDF-" + b"x" * (10 * 1024 * 1024), b"not a PDF", "not bytes"):
            self.pdf.get_pdf.return_value = content
            with self.assertRaises(ValueError): self.api["export_pdf"](self.profile.name, self.invoice.doctype, self.invoice.name)

    def test_public_pdf_requires_signature_and_has_private_download_headers(self):
        args = self.args()
        response = self.api["public_pdf"](**args)
        self.assertTrue(self.f.local.response.filecontent.startswith(b"%PDF-"))
        self.assertEqual(response.headers["Cache-Control"], "no-store, private")
        self.pdf.get_pdf.reset_mock()
        with self.assertRaises(PermissionError): self.api["public_pdf"](**dict(args, s="forged"))
        self.pdf.get_pdf.assert_not_called()

    def test_real_public_template_includes_pdf_and_generic_invalid_state(self):
        value = self.public()
        html = self.api["_render"](value, "/api/method/signed-pdf?s=secret", public=True)
        self.assertIn("Download PDF", html)
        self.assertIn("no-referrer", html)
        invalid = self.render("templates/print_formats/b2b_share.html", {"valid": False, "public": True})
        self.assertIn("Customer document unavailable", invalid)
        self.assertNotIn(self.invoice.name, invalid)

    def test_actual_website_controller_and_include_render_valid_and_invalid_links(self):
        sharing = ModuleType("esafepos.api.b2b_sharing")
        sharing.__dict__.update(self.api)
        with patch.dict(sys.modules, {"esafepos.api.b2b_sharing": sharing}):
            page = runpy.run_path(str(Path(__file__).parents[1] / "www/b2b_invoice.py"))
        self.f.form_dict = self.args()
        context = page["get_context"](Doc())
        self.assertTrue(context.valid)
        self.assertEqual(context.no_cache, 1)
        self.assertIn("public_pdf?", context.pdf_url)
        html = self.render("www/b2b_invoice.html", context.as_dict())
        self.assertIn("Download PDF", html)
        self.assertIn(self.invoice.name, html)
        self.f.form_dict["s"] = "forged"
        context = page["get_context"](Doc())
        self.assertFalse(context.valid)
        html = self.render("www/b2b_invoice.html", context.as_dict())
        self.assertNotIn(self.invoice.name, html)
        self.assertIn("Customer document unavailable", html)

    def test_all_native_b2b_document_kinds_render_without_optional_field_errors(self):
        for kind in ("Quotation", "Sales Order", "Delivery Note"):
            self.invoice.doctype = kind
            self.invoice.quotation_to, self.invoice.party_name = "Customer", "CUST-001"
            self.docs[(kind, self.invoice.name)] = self.invoice
            with self.subTest(kind=kind): self.assertIn(kind, self.prepare()["html"])

    def test_existing_messaging_switches_are_respected(self):
        self.messaging.config.return_value = {"enabled": 0, "whatsapp_enabled": 1, "image_enabled": 0}
        result = self.prepare()
        self.assertFalse(result["whatsapp_enabled"])
        self.assertFalse(result["image_sharing_enabled"])

    def test_credit_note_and_credit_allocation_share_as_credit_not_cash(self):
        self.invoice.is_return, self.invoice.return_against, self.invoice.outstanding_amount = 1, "INV-ORIGINAL", -500
        result = self.prepare()
        self.assertEqual(result["document"]["title"], "Credit Note")
        self.assertIn("Credit available: LKR 500.00", result["message"])
        self.assertIn("INV-ORIGINAL", result["html"])
        self.settlement.rows = json.dumps([{"source_doctype":"Sales Invoice","source":self.invoice.name,"amount":200}])
        result = self.prepare(self.settlement)
        self.assertEqual(result["document"]["posted_total"], 0)
        self.assertEqual(result["document"]["advance_applied"], 200)
        self.assertIn("Credit allocation recorded", result["html"])
        self.assertIsNotNone(result["url"])

    def test_source_stays_python37_compatible(self):
        for source in (Path(__file__).with_name("b2b_sharing.py"), Path(__file__).parents[1] / "www/b2b_invoice.py"):
            ast.parse(source.read_text(encoding="utf-8"), feature_version=(3, 7))

    def browser_fixtures(self):
        """Actual API-rendered customer HTML for the Vue browser check."""
        invoice, receipt, payment = self.prepare(), self.prepare(self.settlement), self.prepare(self.payment)
        return {"invoice": invoice, "receipt": receipt, "payment": payment,
                "pdf": {"data": base64.b64encode(self.pdf.get_pdf.return_value).decode("ascii"), "filename": self.invoice.name + ".pdf", "details": invoice}}


if __name__ == "__main__":
    unittest.main()

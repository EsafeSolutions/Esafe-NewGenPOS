"""Native buying document boundaries without a live ERPNext bench."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import esafepos.api.test_buying as harness
from esafepos.buying_flow import stages


class Attr(dict):
    def __getattr__(self, name):
        return self.get(name)


def field(name, kind="Data", options="", **kwargs):
    return Attr(fieldname=name, fieldtype=kind, options=options, label=name, **kwargs)


class Meta:
    is_submittable = True
    def __init__(self, name, fields, denied=()):
        self.name, self.fields, self.denied = name, fields, set(denied)
    def get_field(self, name):
        return next((row for row in self.fields if row.fieldname == name), None)
    def has_field(self, name):
        return bool(self.get_field(name)) or name.startswith("esafepos_buying_")
    def get_permitted_fieldnames(self, **kwargs):
        return [row.fieldname for row in self.fields if row.fieldname not in self.denied]


class BuyingDocumentsTests(TestCase):
    def setUp(self):
        self.base = harness.BuyingTests()
        self.base.setUp()
        self.addCleanup(self.base.doCleanups)
        self.frappe = self.base.frappe
        self.frappe._dict = Attr
        self.frappe.DoesNotExistError = KeyError
        self.frappe.db.exists = Mock(return_value=True)
        self.frappe.scrub = lambda value: value.lower().replace(" ", "_")
        self.frappe.get_list.return_value = []
        self.metas = {
            "Purchase Order": Meta("Purchase Order", [field("company", "Link", "Company"), field("supplier", "Link", "Supplier"), field("transaction_date", "Date"), field("per_received", "Percent", read_only=1), field("per_billed", "Percent", read_only=1), field("grand_total", "Currency", read_only=1), field("items", "Table", "Purchase Order Item"), field("private", permlevel=2)]),
            "Purchase Order Item": Meta("Purchase Order Item", [field("item_code", "Link", "Item"), field("qty", "Float"), field("purchase_order", "Link", "Purchase Order", hidden=1), field("material_request", "Link", "Material Request", hidden=1)]),
            "Purchase Invoice": Meta("Purchase Invoice", [field("company", "Link", "Company"), field("supplier", "Link", "Supplier"), field("posting_date", "Date"), field("status"), field("grand_total", "Currency", read_only=1), field("outstanding_amount", "Currency", read_only=1), field("items", "Table", "Purchase Invoice Item")]),
            "Purchase Invoice Item": Meta("Purchase Invoice Item", [field("item_code", "Link", "Item"), field("qty", "Float"), field("purchase_order", "Link", "Purchase Order"), field("purchase_receipt", "Link", "Purchase Receipt")]),
            "Payment Entry": Meta("Payment Entry", [field("company", "Link", "Company"), field("party_type"), field("party", "Link", "Supplier"), field("references", "Table", "Payment Entry Reference")]),
            "Payment Entry Reference": Meta("Payment Entry Reference", [field("reference_doctype"), field("reference_name", "Dynamic Link", "reference_doctype")]),
        }
        self.frappe.get_meta = Mock(side_effect=lambda name: self.metas.setdefault(name, Meta(name, [field("company", "Link", "Company")])))
        self.documents = {}
        self.frappe.get_doc = Mock(side_effect=self.get_doc)
        self.frappe.new_doc = Mock(side_effect=lambda kind: self.doc(kind, None))
        import esafepos.api
        p = patch.object(esafepos.api, "buying", self.base.api, create=True); p.start(); self.addCleanup(p.stop)
        spec = importlib.util.spec_from_file_location("buying_documents_test", Path(__file__).with_name("buying_documents.py"))
        self.api = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.api)
        self.order = self.doc("Purchase Order", "PO-1", company="Shop", supplier="SUP", docstatus=1, per_received=50, per_billed=40, grand_total=1000)
        self.invoice = self.doc("Purchase Invoice", "PI-1", company="Shop", supplier="SUP", docstatus=1, grand_total=400, outstanding_amount=200)
        self.invoice.items = [self.doc("Purchase Invoice Item", "PI-ROW", item_code="RICE", qty=4, purchase_order="PO-1")]
        self.documents.update({("Purchase Order", "PO-1"): self.order, ("Purchase Invoice", "PI-1"): self.invoice})

    def doc(self, kind, name, **kwargs):
        values = dict(doctype=kind, name=name, modified="2026-12-19 10:00:00", docstatus=0, meta=self.frappe.get_meta(kind))
        values.update(kwargs)
        doc = harness.Document(**values)
        doc.is_new = Mock(return_value=not bool(name))
        doc.save = Mock(); doc.cancel = Mock()
        return doc

    def get_doc(self, kind, name=None):
        if isinstance(kind, dict):
            return self.doc(kind["doctype"], None)
        if (kind, name) in self.documents:
            return self.documents[(kind, name)]
        if kind == "Supplier":
            return self.base.supplier
        if kind == "Item":
            return self.doc("Item", name)
        raise KeyError((kind, name))

    def test_document_company_and_supplier_payment_scope(self):
        self.order.company = "Other"
        with self.assertRaises(PermissionError):
            self.api.get_document("Till", "Purchase Order", "PO-1")
        payment = self.doc("Payment Entry", "PE-1", company="Shop", party_type="Customer")
        with self.assertRaises(PermissionError):
            self.api._scope(payment, self.base.profile)

    def test_only_purchase_requests_and_blanket_orders_are_in_buying(self):
        for kind, key, value in (("Material Request", "material_request_type", "Manufacture"), ("Blanket Order", "blanket_order_type", "Selling")):
            doc = self.doc(kind, "DOC", company="Shop", **{key: value})
            with self.assertRaises(PermissionError):
                self.api._scope(doc, self.base.profile)

    def test_unallowlisted_doctypes_and_native_permissions_are_required(self):
        with self.assertRaises(PermissionError):
            self.api._kind("User")
        self.frappe.has_permission.return_value = False
        with self.assertRaises(PermissionError):
            self.api._kind("Purchase Order")

    def test_schema_excludes_hidden_and_unpermitted_fields(self):
        self.metas["Purchase Order"].denied.add("private")
        fields = self.api._fields(self.metas["Purchase Order"])
        self.assertNotIn("private", [row["name"] for row in fields])
        child = next(row for row in fields if row["name"] == "items")
        self.assertNotIn("material_request", [row["name"] for row in child["fields"]])
        self.assertTrue(next(row for row in fields if row["name"] == "company")["readonly"])

    def test_editor_rejects_unknown_flags_readonly_totals_and_company_changes(self):
        fields = self.api._fields(self.order.meta)
        for values in ({"flags": {"ignore_permissions": 1}}, {"grand_total": 1}, {"company": "Other"}):
            with self.assertRaises(ValueError):
                self.api._patch(self.base.profile, self.order, values, fields)

    def test_editor_rejects_non_finite_values_and_foreign_links(self):
        row = self.invoice.items[0]
        fields = self.api._fields(row.meta, "Purchase Invoice")
        for qty in ("nan", "inf", "invalid"):
            with self.assertRaises(ValueError):
                self.api._patch(self.base.profile, row, {"qty": qty}, fields)
        foreign = self.doc("Purchase Receipt", "PR-OTHER", company="Other")
        self.documents[("Purchase Receipt", "PR-OTHER")] = foreign
        with self.assertRaises(PermissionError):
            self.api._link(self.base.profile, "Purchase Receipt", "PR-OTHER")

    def test_mapped_row_keys_preserve_hidden_source_references(self):
        row = self.doc("Purchase Order Item", "new-one", item_code="RICE", qty=2, material_request="MR-1")
        self.order.items = [row]
        key = self.api._row_key(row)
        self.api._patch(self.base.profile, self.order, {"items": [{"name": "new-different", "_row_key": key, "item_code": "RICE", "qty": 1}]}, self.api._fields(self.order.meta))
        self.assertEqual(self.order.items[0].material_request, "MR-1")
        self.assertEqual(self.order.items[0].qty, 1)

    def test_duplicate_and_foreign_child_rows_are_refused(self):
        row = self.doc("Purchase Order Item", "ROW", item_code="RICE", qty=2)
        self.order.items = [row]
        for values in ([{"name": "OTHER", "qty": 1}], [{"name": "ROW", "qty": 1}] * 2):
            with self.assertRaises(ValueError):
                self.api._patch(self.base.profile, self.order, {"items": values}, self.api._fields(self.order.meta))

    def test_listing_keeps_company_status_date_filters_and_pagination(self):
        self.frappe.get_list.return_value = [Attr(name="PI-" + str(i), docstatus=1, grand_total=10, outstanding_amount=5) for i in range(51)]
        result = self.api.list_documents("Till", "Purchase Invoice", search="rice", status="Submitted", from_date="2026-12-01", to_date="2026-12-19", start=50)
        self.assertEqual(len(result["rows"]), 50)
        self.assertTrue(result["has_more"])
        args = self.frappe.get_list.call_args.kwargs
        self.assertEqual(args["filters"]["company"], "Shop")
        self.assertEqual(args["filters"]["docstatus"], 1)
        self.assertEqual(args["limit_start"], 50)
        self.assertEqual(args["filters"]["posting_date"][0], "between")

    def test_workflow_replaces_direct_submit_and_cancel(self):
        self.order.docstatus = 0
        self.base.stock._has_workflow.return_value = True
        module = SimpleNamespace(get_transitions=lambda doc: [{"action": "Approve"}])
        with patch.dict(sys.modules, {"frappe.model.workflow": module}):
            actions = self.api._actions(self.order)
        self.assertFalse(actions["submit"])
        self.assertFalse(actions["cancel"])
        self.assertEqual(actions["workflow"], ["Approve"])

    def test_next_actions_only_offer_supported_permitted_submitted_sources(self):
        self.assertEqual(set(self.api._actions(self.order)["next"]), {"Purchase Receipt", "Purchase Invoice"})
        self.order.docstatus = 0
        self.assertEqual(self.api._actions(self.order)["next"], [])

    def test_stale_draft_cannot_be_overwritten(self):
        self.order.docstatus = 0
        with self.assertRaisesRegex(ValueError, "changed"):
            self.api.save_document("Till", "Purchase Order", {}, "request", name="PO-1", modified="old")
        self.order.save.assert_not_called()

    def test_creation_retry_returns_original_document(self):
        with patch.object(self.api, "_previous", return_value=self.order):
            result = self.api.save_document("Till", "Purchase Order", {}, "request")
        self.assertEqual(result["document"]["name"], "PO-1")
        self.frappe.new_doc.assert_not_called()

    def test_action_retry_does_not_submit_twice(self):
        identity, fingerprint = self.api._identity("Purchase Order", "request", {"profile": "Till", "name": "PO-1", "action": "Submit", "modified": self.order.modified})
        self.order.esafepos_buying_last_key = identity
        self.order.esafepos_buying_last_hash = fingerprint
        self.api.document_action("Till", "Purchase Order", "PO-1", "Submit", self.order.modified, "request")
        self.order.submit.assert_not_called()

    def test_real_links_build_graph_and_unrelated_documents_are_not_joined(self):
        def listing(kind, **kwargs):
            filters = kwargs.get("filters", [])
            linked = any(isinstance(row, list) and len(row) == 4 and row[1] == "purchase_order" and row[3] == "PO-1" for row in filters) if isinstance(filters, list) else False
            return [Attr(name="PI-1")] if kind == "Purchase Invoice" and linked else []
        self.frappe.get_list.side_effect = listing
        graph = self.api.document_flow("Till", "Purchase Order", "PO-1")
        self.assertEqual({row["name"] for row in graph["nodes"]}, {"PO-1", "PI-1"})
        self.assertTrue(any(edge["from"] == "Purchase Order:PO-1" and edge["to"] == "Purchase Invoice:PI-1" for edge in graph["connections"]))
        self.assertLess(graph["percent"], 100)

    def test_cross_company_connected_documents_are_omitted(self):
        self.order.company = "Other"
        graph = self.api.document_flow("Till", "Purchase Invoice", "PI-1")
        self.assertNotIn("PO-1", [row["name"] for row in graph["nodes"]])

    def test_preview_recalculates_draft_without_saving_or_submitting(self):
        self.order.docstatus = 0
        with patch.object(self.api, "_recalculate") as recalculate:
            result = self.api.preview_document("Till", "Purchase Order", {}, name="PO-1", modified=self.order.modified)
        self.assertEqual(result["document"]["name"], "PO-1")
        recalculate.assert_called_once()
        self.order.save.assert_not_called()
        self.order.submit.assert_not_called()

    def test_landed_cost_recalculation_uses_native_receipt_item_fetch(self):
        doc = self.doc("Landed Cost Voucher", "LCV-1", company="Shop")
        self.api._recalculate(doc, pull_receipts=True)
        self.assertEqual(doc.run_method.call_args_list[0].args, ("get_items_from_purchase_receipts",))
        doc.save.assert_not_called()

    def test_same_mapped_source_row_cannot_be_reused_with_different_client_names(self):
        row = self.doc("Purchase Order Item", "new-one", item_code="RICE", qty=2, material_request="MR-1")
        self.order.items = [row]
        key = self.api._row_key(row)
        with self.assertRaisesRegex(ValueError, "twice"):
            self.api._patch(self.base.profile, self.order, {"items": [
                {"name": "new-a", "_row_key": key, "qty": 1}, {"name": "new-b", "_row_key": key, "qty": 1}]}, self.api._fields(self.order.meta))

    def test_source_conversion_is_rebuilt_by_native_mapper_before_save(self):
        module = SimpleNamespace(make_purchase_receipt=Mock(return_value=self.doc("Purchase Receipt", None, company="Shop")))
        with patch.dict(sys.modules, {"erpnext.buying.doctype.purchase_order.purchase_order": module}):
            doc = self.api._template(self.base.profile, "LKR", "Purchase Receipt", source={"doctype": "Purchase Order", "name": "PO-1"})
        self.assertEqual(doc.doctype, "Purchase Receipt")
        module.make_purchase_receipt.assert_called_once()
        self.order.docstatus = 0
        with self.assertRaises(ValueError):
            self.api._template(self.base.profile, "LKR", "Purchase Receipt", source={"doctype": "Purchase Order", "name": "PO-1"})

    def test_flow_hides_permitted_documents_financial_fields_when_field_access_denies_them(self):
        self.metas["Purchase Invoice"].denied.update(("grand_total", "outstanding_amount"))
        graph = self.api.document_flow("Till", "Purchase Invoice", "PI-1")
        node = next(row for row in graph["nodes"] if row["name"] == "PI-1")
        self.assertIsNone(node["total"])
        self.assertIsNone(node["outstanding"])

    def test_payment_amounts_use_their_account_currency_and_landed_cost_totals_are_visible(self):
        payment = self.doc("Payment Entry", "PE", company="Shop", paid_amount=50, paid_from_account_currency="USD")
        summary = self.api._summary(payment)
        self.assertEqual(summary["currency"], "USD")
        self.assertEqual(summary["total"], 50)
        landed = self.doc("Landed Cost Voucher", "LCV", company="Shop", total_taxes_and_charges=125)
        self.assertEqual(self.api._summary(landed)["total"], 125)

    def test_old_document_schema_requires_migration_before_mutation(self):
        original = self.order.meta.has_field
        self.order.meta.has_field = lambda name: False if name.startswith("esafepos_buying_last_") else original(name)
        with self.assertRaisesRegex(ValueError, "migration"):
            self.api._identity("Purchase Order", "request", {})
        self.order.save.assert_not_called()

    def test_link_search_cannot_query_arbitrary_field_or_foreign_company(self):
        with self.assertRaises(PermissionError):
            self.api.search_link("Till", "Purchase Order", "unknown", "x")
        self.api.search_link("Till", "Purchase Order", "company", "x")
        self.assertEqual(self.frappe.get_list.call_args.kwargs["filters"]["name"], "Shop")


class BuyingFlowTests(TestCase):
    def node(self, kind, **kwargs):
        return dict(id=kind + ":ONE", doctype=kind, docstatus=1, **kwargs)

    def test_order_submission_does_not_claim_receipt_or_payment_complete(self):
        result = stages([self.node("Purchase Order", received=0, billed=0)])
        self.assertEqual(result["percent"], 0)
        self.assertEqual(result["stages"][4]["state"], "unlinked")
        self.assertEqual(result["stages"][6]["state"], "unlinked")

    def test_partial_receipt_billing_and_payment_remain_partial(self):
        result = stages([self.node("Purchase Order", received=50, billed=40), self.node("Purchase Invoice", total=400, outstanding=200)])
        self.assertEqual([result["stages"][i]["percent"] for i in (4, 5, 6)], [50, 40, 50])
        self.assertEqual(result["percent"], 46.7)

    def test_direct_stock_invoice_can_complete_without_optional_request_order(self):
        result = stages([self.node("Purchase Invoice", total=100, outstanding=0, update_stock=1)])
        self.assertEqual(result["percent"], 100)
        self.assertEqual(result["stages"][0]["state"], "unlinked")
        self.assertEqual(result["stages"][3]["state"], "unlinked")

    def test_supplier_advance_does_not_mean_invoice_settled(self):
        result = stages([self.node("Payment Entry", total=100)])
        self.assertEqual(result["stages"][6]["state"], "recorded")
        self.assertEqual(result["stages"][6]["percent"], 0)

    def test_cancelled_documents_and_returns_do_not_complete_progress(self):
        returned = self.node("Purchase Invoice", total=-100, outstanding=0, is_return=1)
        cancelled = self.node("Purchase Receipt"); cancelled["docstatus"] = 2
        self.assertEqual(stages([returned, cancelled])["percent"], 0)

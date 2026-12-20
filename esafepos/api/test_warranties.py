"""Warranty boundaries and retries without a live Frappe bench."""
import ast
from datetime import date, datetime, timedelta
import hashlib
from html import escape, unescape
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class Record(SimpleNamespace):
    def get(self, key, default=None):
        return getattr(self, key, default)

    def set(self, key, value):
        setattr(self, key, value)


def record(**values):
    return Record(check_permission=Mock(), has_permission=Mock(return_value=True), save=Mock(),
                  insert=Mock(), add_comment=Mock(), **values)


class WarrantyTests(unittest.TestCase):
    def setUp(self):
        self.frappe = Mock(PermissionError=PermissionError)
        self.frappe.whitelist.side_effect = lambda **kwargs: lambda fn: fn
        def fail(message, kind=ValueError):
            raise kind(message)
        self.frappe.throw.side_effect = fail
        self.frappe.session.user = "staff@example.com"
        self.frappe.has_permission.return_value = True
        self.frappe.get_meta.return_value.has_field.return_value = True
        self.permissions = Mock(WARRANTY="Manage warranty claims", assert_outlet=Mock())
        self.permissions.allowed.return_value = True
        self.profile = record(name="Till", company="Shop")
        self.item = record(name="PHONE", item_name="Phone", has_serial_no=1, warranty_period=365,
                           esafepos_supplier_warranty_days=730, esafepos_warranty_terms="Manufacturing faults")
        self.row = record(name="ROW-1", doctype="POS Invoice Item", item_code="PHONE", item_name="Phone", qty=1,
                          serial_no="SN-1", esafepos_warranty_recorded=1, esafepos_warranty_days=365,
                          esafepos_warranty_start_date="2026-12-01", esafepos_warranty_end_date="2027-12-01",
                          esafepos_warranty_terms="Manufacturing faults")
        self.sale = record(name="POS-1", doctype="POS Invoice", docstatus=1, company="Shop", customer="CUST-1",
                           posting_date="2026-12-01", pos_profile="Till", items=[self.row])
        self.serial = record(name="SN-1", item_code="PHONE", esafepos_supplier_warranty_recorded=1,
                             esafepos_warranty_supplier="SUP-1", esafepos_supplier_warranty_start="2026-11-01",
                             esafepos_supplier_warranty_end="2028-11-01")
        self.docs = {("POS Profile", "Till"): self.profile, ("Item", "PHONE"): self.item,
            ("POS Invoice", "POS-1"): self.sale, ("Serial No", "SN-1"): self.serial,
            ("Customer", "CUST-1"): record(name="CUST-1")}
        self.claims = []
        self.frappe.get_doc.side_effect = self.get_doc
        self.frappe.get_cached_doc.side_effect = self.get_doc
        self.frappe.get_all.return_value = []
        self.frappe.db.exists.side_effect = self.exists
        self.frappe.db.get_value.side_effect = self.get_value
        self.catalog = ModuleType("esafepos.api.catalog")
        self.catalog.warranty_field = lambda: "warranty_period"
        self.audit = ModuleType("esafepos.api.audit")
        self.audit.log = Mock()
        self.patcher = patch.dict(sys.modules, {"esafepos.api.catalog": self.catalog, "esafepos.api.audit": self.audit})
        self.patcher.start(); self.addCleanup(self.patcher.stop)
        self.ns = dict(frappe=self.frappe, permissions=self.permissions, _=lambda v: v, json=json,
            hashlib=hashlib, escape=escape, unescape=unescape, cint=lambda v: int(v or 0),
            getdate=lambda v: date.fromisoformat(str(v)), nowdate=lambda: "2026-12-14",
            now_datetime=lambda: datetime(2026, 12, 14, 12),
            add_days=lambda v, n: str(date.fromisoformat(str(v)) + timedelta(days=n)),
            strip_html=lambda v: v, SALE_TYPES=("POS Invoice", "Sales Invoice"),
            STAGES=("Received", "Diagnosing", "Awaiting supplier", "Repairing", "Ready for collection", "Closed", "Cancelled"),
            OUTCOMES=("Repaired", "Replaced", "Refunded", "Rejected"))
        tree = ast.parse(Path(__file__).with_name("warranties.py").read_text(encoding="utf-8"))
        nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "warranties.py", "exec"), self.ns)

    def get_doc(self, kind, name=None):
        if isinstance(kind, dict):
            doc = record(name="WC-" + str(len(self.claims) + 1), modified="revision-1", **kind)
            def insert():
                self.claims.append(doc)
                self.docs[("Warranty Claim", doc.name)] = doc
            doc.insert.side_effect = insert
            doc.save.side_effect = lambda: setattr(doc, "modified", "revision-2")
            return doc
        return self.docs[(kind, name)]

    def exists(self, kind, filters):
        if kind == "Warranty Claim" and isinstance(filters, dict):
            for claim in self.claims:
                if "serial_no" in filters and claim.serial_no == filters["serial_no"] and claim.status not in ("Closed", "Cancelled"):
                    return claim.name
        return False

    def get_value(self, kind, filters, field):
        if kind == "Warranty Claim":
            return next((doc.name for doc in self.claims if doc.esafepos_request_key == filters.get("esafepos_request_key")), None)

    def create(self, **overrides):
        args = dict(pos_profile="Till", source_type="POS Invoice", source_name="POS-1", source_row="ROW-1",
                    serial_no="SN-1", complaint="Screen failure", request_id="create-request-0001")
        args.update(overrides)
        return self.ns["create_claim"](**args)

    def update(self, claim, values, **overrides):
        args = dict(pos_profile="Till", name=claim.name, values=values, expected_modified=claim.modified,
                    request_id="update-request-0001")
        args.update(overrides)
        return self.ns["update_claim"](**args)

    def test_source_requires_submitted_sale_and_correct_company(self):
        for field, value in (("docstatus", 0), ("company", "Other"), ("is_return", 1)):
            original = self.sale.get(field)
            setattr(self.sale, field, value)
            with self.assertRaises((ValueError, PermissionError)):
                self.create()
            setattr(self.sale, field, original)

    def test_claim_requires_capability_and_native_permission(self):
        self.permissions.allowed.return_value = False
        with self.assertRaises(PermissionError): self.create()
        self.assertFalse(self.claims)

    def test_source_and_serial_permissions_are_enforced(self):
        self.sale.check_permission.side_effect = PermissionError
        with self.assertRaises(PermissionError): self.create()
        self.sale.check_permission.side_effect = None
        self.serial.check_permission.side_effect = PermissionError
        with self.assertRaises(PermissionError): self.create()

    def test_exact_row_and_serial_membership_are_required(self):
        for args in ({"source_row": "WRONG"}, {"serial_no": "WRONG"}):
            with self.assertRaises(ValueError): self.create(**args)

    def test_create_freezes_original_dates_and_supplier_terms(self):
        result = self.create()
        self.assertEqual(result["warranty_expiry_date"], "2027-12-01")
        self.assertEqual(result["esafepos_supplier_end"], "2028-11-01")
        self.assertEqual(result["esafepos_replacement_policy"], "New warranty from replacement sale date")
        self.assertEqual(self.claims[0].warranty_amc_status, "Under Warranty")

    def test_out_of_warranty_intake_does_not_grant_free_coverage(self):
        self.row.esafepos_warranty_end_date = "2026-12-13"
        self.create()
        self.assertEqual(self.claims[0].warranty_amc_status, "Out of Warranty")

    def test_retries_do_not_duplicate_claim_and_changed_payload_is_rejected(self):
        first = self.create()
        self.assertEqual(self.create()["name"], first["name"])
        self.assertEqual(len(self.claims), 1)
        with self.assertRaises(ValueError): self.create(complaint="Changed fault")

    def test_second_open_claim_for_same_serial_is_rejected(self):
        self.create()
        with self.assertRaises(ValueError): self.create(request_id="another-request-0001")

    def test_returned_unit_cannot_open_another_claim(self):
        returned = record(name="RET-1", items=[record(serial_no="SN-1")])
        self.docs[("POS Invoice", "RET-1")] = returned
        self.frappe.get_all.return_value = ["RET-1"]
        with self.assertRaises(ValueError): self.create()

    def test_supplier_metadata_is_hidden_without_supplier_read_access(self):
        self.frappe.has_permission.side_effect = lambda kind, *args, **kwargs: kind != "Supplier"
        result = self.create()
        self.assertIsNone(result["esafepos_supplier"])
        self.assertIsNone(result["esafepos_supplier_end"])
        self.assertEqual(self.claims[0].esafepos_supplier, "SUP-1")

    def test_operator_without_supplier_read_does_not_clear_hidden_reference(self):
        self.create(); claim = self.claims[0]
        claim.esafepos_supplier_reference = "PRIVATE-RMA"
        self.frappe.has_permission.side_effect = lambda kind, *args, **kwargs: kind != "Supplier"
        result = self.update(claim, {"stage": "Repairing", "supplier_reference": ""})
        self.assertEqual(claim.esafepos_supplier_reference, "PRIVATE-RMA")
        self.assertIsNone(result["esafepos_supplier_reference"])

    def test_update_requires_current_revision_and_writable_claim(self):
        self.create(); claim = self.claims[0]
        with self.assertRaises(ValueError): self.update(claim, {"stage": "Repairing"}, expected_modified="old")
        claim.check_permission.side_effect = PermissionError
        with self.assertRaises(PermissionError): self.update(claim, {"stage": "Repairing"})

    def test_progress_update_and_retry_are_idempotent(self):
        self.create(); claim = self.claims[0]
        values = {"stage": "Awaiting supplier", "supplier_reference": "RMA-1", "resolution_details": "Sent for inspection"}
        result = self.update(claim, values, expected_modified="revision-1")
        self.assertEqual(result["status"], "Work In Progress")
        self.update(claim, values, expected_modified="revision-1")
        claim.save.assert_called_once()
        with self.assertRaises(ValueError): self.update(claim, {"stage": "Repairing"}, expected_modified="revision-1")

    def test_close_and_cancel_require_resolution_notes(self):
        self.create(); claim = self.claims[0]
        for values in ({"stage": "Closed"}, {"stage": "Closed", "outcome": "Repaired"}, {"stage": "Cancelled"}):
            with self.assertRaises(ValueError): self.update(claim, values)

    def test_repair_closure_does_not_post_financial_or_stock_documents(self):
        self.create(); claim = self.claims[0]
        result = self.update(claim, {"stage": "Closed", "outcome": "Repaired", "resolution_details": "Replaced display"})
        self.assertEqual(result["status"], "Closed")
        self.assertEqual(result["resolved_by"], "staff@example.com")
        self.frappe.db.set_value.assert_not_called()
        with self.assertRaises(ValueError): self.update(claim, {"stage": "Repairing"}, request_id="another-update-0001")

    def replacement_documents(self):
        returned = record(name="RET-1", doctype="POS Invoice", docstatus=1, company="Shop", customer="CUST-1",
            is_return=1, return_against="POS-1", pos_profile="Till", items=[record(serial_no="SN-1")])
        row = record(name="REPL-ROW", doctype="Sales Invoice Item", item_code="PHONE", serial_no="SN-2",
            esafepos_warranty_recorded=1, esafepos_warranty_days=365)
        replacement = record(name="SI-2", doctype="Sales Invoice", docstatus=1, company="Shop", customer="CUST-1",
            posting_date="2026-12-14", esafepos_b2b_profile="Till", items=[row])
        self.docs.update({("POS Invoice", "RET-1"): returned, ("Sales Invoice", "SI-2"): replacement,
            ("Serial No", "SN-2"): record(name="SN-2", item_code="PHONE")})
        return returned, replacement

    def test_replacement_starts_new_full_warranty_on_replacement_sale_date(self):
        self.create(); claim = self.claims[0]
        self.replacement_documents()
        self.update(claim, {"stage": "Closed", "outcome": "Replaced", "resolution_details": "New unit supplied",
            "return_type": "POS Invoice", "return_name": "RET-1", "replacement_type": "Sales Invoice",
            "replacement_name": "SI-2", "replacement_serial": "SN-2"})
        written = self.frappe.db.set_value.call_args_list[0].args[2]
        self.assertEqual(written["esafepos_warranty_start_date"], "2026-12-14")
        self.assertEqual(written["esafepos_warranty_end_date"], "2027-12-14")
        self.assertEqual(claim.esafepos_warranty_start, "2026-12-01")
        self.assertEqual(claim.esafepos_replacement_serial, "SN-2")
        self.assertEqual(len(claim.esafepos_replacement_key), 64)

    def test_replacement_requires_exact_serial_return_and_same_customer_sale(self):
        self.create(); claim = self.claims[0]
        returned, replacement = self.replacement_documents()
        values = {"stage": "Closed", "outcome": "Replaced", "resolution_details": "New unit",
            "return_type": "POS Invoice", "return_name": "RET-1", "replacement_type": "Sales Invoice",
            "replacement_name": "SI-2", "replacement_serial": "SN-2"}
        returned.items[0].serial_no = "WRONG"
        with self.assertRaises(ValueError): self.update(claim, values)
        returned.items[0].serial_no = "SN-1"; replacement.customer = "WRONG"
        self.docs[("Customer", "WRONG")] = record(name="WRONG")
        with self.assertRaises(ValueError): self.update(claim, values)
        self.frappe.db.set_value.assert_not_called()

    def test_b2b_sales_use_the_same_claim_flow(self):
        self.sale.doctype = "Sales Invoice"; self.sale.name = "SI-1"
        self.docs[("Sales Invoice", "SI-1")] = self.sale
        result = self.create(source_type="Sales Invoice", source_name="SI-1")
        self.assertEqual(result["esafepos_source_type"], "Sales Invoice")

    def test_legacy_entitlements_are_labelled_as_estimates(self):
        self.row.esafepos_warranty_recorded = 0
        value = self.ns["_entitlement"](self.sale, self.row, "SN-1")
        self.assertTrue(value["historical_estimate"])

    def test_serials_preserve_spaces_and_support_bundles(self):
        self.assertEqual(self.ns["row_serials"](record(serial_no="SN 001\nSN 002")), {"SN 001", "SN 002"})
        self.docs[("Serial and Batch Bundle", "BUNDLE")] = record(entries=[record(serial_no="SN-3")])
        self.assertEqual(self.ns["row_serials"](record(serial_and_batch_bundle="BUNDLE")), {"SN-3"})

    def test_snapshots_ignore_client_values_and_inherit_pos_consolidation(self):
        row = record(name="NEW", doctype="Sales Invoice Item", item_code="PHONE", esafepos_warranty_recorded=1,
                     esafepos_warranty_days=99999)
        invoice = record(doctype="Sales Invoice", company="Shop", posting_date="2026-12-14", items=[row])
        self.ns["snapshot_sale"](invoice)
        self.assertEqual(row.esafepos_warranty_days, 365)
        row.pos_invoice = "POS-1"; row.pos_invoice_item = "ROW-1"
        self.ns["snapshot_sale"](invoice)
        self.assertEqual(row.esafepos_warranty_start_date, "2026-12-01")

    def test_supplier_terms_are_frozen_at_stock_receipt_and_not_reset(self):
        self.serial.esafepos_supplier_warranty_recorded = 0
        receipt = record(doctype="Purchase Receipt", posting_date="2026-12-14", supplier="SUP-1", items=[self.row])
        self.ns["capture_supplier_warranty"](receipt)
        values = self.frappe.db.set_value.call_args.args[2]
        self.assertEqual(values["esafepos_supplier_warranty_days"], 730)
        self.assertEqual(values["esafepos_supplier_warranty_end"], "2028-12-13")
        self.frappe.db.set_value.reset_mock(); self.serial.esafepos_supplier_warranty_recorded = 1
        self.ns["capture_supplier_warranty"](receipt)
        self.frappe.db.set_value.assert_not_called()

    def test_purchase_line_supplier_warranty_override_including_zero(self):
        self.serial.esafepos_supplier_warranty_recorded = 0
        self.row.esafepos_supplier_warranty_override = 1
        receipt = record(doctype="Purchase Invoice", update_stock=1, posting_date="2026-12-14", supplier="SUP-1", items=[self.row])
        for days in (90, 0):
            self.row.esafepos_supplier_warranty_days = days
            self.ns["capture_supplier_warranty"](receipt)
            values = self.frappe.db.set_value.call_args.args[2]
            self.assertEqual(values["esafepos_supplier_warranty_days"], days)
            self.assertEqual(values["esafepos_supplier_warranty_end"], "2027-03-14" if days else None)

    def test_non_stock_invoices_and_transfers_do_not_start_supplier_warranty(self):
        self.serial.esafepos_supplier_warranty_recorded = 0
        for doc in (record(doctype="Purchase Invoice", update_stock=0), record(doctype="Stock Entry", purpose="Material Transfer")):
            self.ns["capture_supplier_warranty"](doc)
        self.frappe.db.set_value.assert_not_called()

    def test_item_settings_validate_durations_and_sync_native_period(self):
        result = self.ns["save_item_settings"]("Till", "PHONE", 180, 365, "Parts only", 1)
        self.assertEqual(self.item.warranty_period, 180)
        self.assertEqual(result["supplier_warranty_days"], 365)
        for value in (-1, 1.5, "nan", "bad", 36501):
            with self.assertRaises(ValueError): self.ns["save_item_settings"]("Till", "PHONE", value)
        with self.assertRaises(ValueError): self.ns["save_item_settings"]("Till", "PHONE", 365, has_serial_no=0)

    def test_cross_outlet_claim_and_unsupported_update_fields_rejected(self):
        self.create(); claim = self.claims[0]
        with self.assertRaises(ValueError): self.update(claim, {"stage": "Repairing", "customer": "OTHER"})
        claim.esafepos_profile = "Other"
        with self.assertRaises(PermissionError): self.update(claim, {"stage": "Repairing"})

    def test_exact_invoice_lookup_is_permission_filtered_and_returns_units(self):
        self.frappe.get_list.side_effect = lambda kind, **kwargs: ["POS-1"] if kind == "POS Invoice" else []
        result = self.ns["lookup"]("Till", "POS-1", customer="CUST-1")
        self.assertEqual(result["items"][0]["serial_no"], "SN-1")
        for call in self.frappe.get_list.call_args_list:
            self.assertEqual(call.kwargs["filters"]["company"], "Shop")
            self.assertEqual(call.kwargs["filters"]["customer"], "CUST-1")

    def test_serial_lookup_uses_exact_membership_after_partial_candidate_search(self):
        self.frappe.db.exists.side_effect = lambda kind, value: kind == "Serial No"
        self.frappe.get_list.side_effect = lambda kind, **kwargs: ["POS-1"] if kind == "POS Invoice" and isinstance(kwargs["filters"], list) else []
        self.row.serial_no = "SN-10"
        self.assertEqual(self.ns["lookup"]("Till", "SN-1")["items"], [])
        self.row.serial_no = "SN-1"
        self.assertEqual(len(self.ns["lookup"]("Till", "SN-1")["items"]), 1)

    def test_lookup_rejects_empty_or_overlong_query(self):
        for query in ("", "x" * 141):
            with self.assertRaises(ValueError): self.ns["lookup"]("Till", query)

    def test_bundle_only_serial_lookup_is_filtered_through_parent_permissions(self):
        self.frappe.db.exists.side_effect = lambda kind, value: kind in ("Serial No", "DocType")
        self.frappe.get_all.side_effect = lambda kind, **kwargs: ["BUNDLE"] if kind == "Serial and Batch Entry" else ["POS-1"] if kind == "Serial and Batch Bundle" else []
        self.frappe.get_list.side_effect = lambda kind, **kwargs: ["POS-1"] if kind == "POS Invoice" and isinstance(kwargs["filters"], dict) and kwargs["filters"].get("name") == ["in", ["POS-1"]] else []
        self.assertEqual(self.ns["lookup"]("Till", "SN-1")["items"][0]["source_name"], "POS-1")

    def test_claim_list_scopes_profile_and_uses_source_permission(self):
        self.create()
        self.frappe.get_list.return_value = ["WC-1"]
        result = self.ns["list_claims"]("Till", customer="CUST-1", status="Received")
        self.assertEqual(result["items"][0]["name"], "WC-1")
        filters = self.frappe.get_list.call_args.kwargs["filters"]
        self.assertEqual(filters["esafepos_profile"], "Till")
        self.sale.check_permission.side_effect = PermissionError
        self.assertEqual(self.ns["list_claims"]("Till")["items"], [])

    def test_native_workflow_makes_claim_mutations_read_only(self):
        self.frappe.db.exists.side_effect = lambda kind, value: kind == "Workflow"
        self.assertFalse(self.ns["get_context"]("Till")["can_create"])
        with self.assertRaises(PermissionError): self.create()

    def test_delivery_backed_invoice_finds_serials_and_inherits_dates(self):
        delivered = record(name="DN-ROW", item_code="PHONE", serial_no="SN-1", esafepos_warranty_recorded=1,
            esafepos_warranty_days=365, esafepos_warranty_start_date="2026-12-01", esafepos_warranty_terms="Terms")
        self.docs[("Delivery Note", "DN-1")] = record(company="Shop", docstatus=1, items=[delivered])
        row = record(name="SI-ROW", doctype="Sales Invoice Item", item_code="PHONE", delivery_note="DN-1", dn_detail="DN-ROW")
        self.assertEqual(self.ns["row_serials"](row), {"SN-1"})
        invoice = record(doctype="Sales Invoice", company="Shop", posting_date="2026-12-14", items=[row])
        self.ns["snapshot_sale"](invoice)
        self.assertEqual(row.esafepos_warranty_start_date, "2026-12-01")

    def test_native_serial_dates_follow_sale_snapshot_not_current_item_policy(self):
        self.item.warranty_period = 1
        self.ns["sync_serial_warranty"](self.sale)
        values = self.frappe.db.set_value.call_args.args[2]
        self.assertEqual(values["warranty_period"], 365)
        self.assertEqual(values["warranty_expiry_date"], "2027-12-01")
        self.frappe.db.set_value.reset_mock(); self.sale.is_return = 1
        self.ns["sync_serial_warranty"](self.sale)
        self.frappe.db.set_value.assert_not_called()

    def test_setup_is_idempotent_and_uses_native_documents_only(self):
        existing = {}
        framework = Mock()
        framework.db.exists.side_effect = lambda kind, name: kind == "DocType"
        framework.get_meta.side_effect = lambda kind: Record(has_field=lambda name: name in existing.get(kind, set()))
        def remember(fields, **kwargs):
            for kind, rows in fields.items():
                existing.setdefault(kind, set()).update(row["fieldname"] for row in rows)
        create = Mock(side_effect=remember)
        tree = ast.parse(Path(__file__).parents[1].joinpath("warranty_setup.py").read_text(encoding="utf-8"))
        ns = dict(frappe=framework, create_custom_fields=create)
        exec(compile(ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef)], type_ignores=[]), "warranty_setup.py", "exec"), ns)
        ns["setup"]()
        fields = create.call_args.args[0]
        self.assertEqual({"Item", "Serial No", "Warranty Claim", "POS Invoice Item", "Sales Invoice Item", "Delivery Note Item", "Purchase Invoice Item"}, set(fields))
        claim_fields = {row["fieldname"]: row for row in fields["Warranty Claim"]}
        self.assertEqual(claim_fields["esafepos_request_key"]["unique"], 1)
        self.assertEqual(claim_fields["esafepos_replacement_key"]["unique"], 1)
        ns["setup"]()
        self.assertTrue(all(not rows for rows in create.call_args.args[0].values()))

    def test_submitted_return_and_refund_link_do_not_change_replacement_dates(self):
        self.create(); claim = self.claims[0]
        self.replacement_documents()
        self.update(claim, {"stage": "Closed", "outcome": "Refunded", "resolution_details": "Credit issued",
            "return_type": "POS Invoice", "return_name": "RET-1", "replacement_type": "Sales Invoice",
            "replacement_name": "SI-2", "replacement_serial": "SN-2"})
        self.assertIsNone(claim.esafepos_replacement_name)
        self.frappe.db.set_value.assert_not_called()

    def test_native_consolidated_credit_note_marks_pos_serial_returned(self):
        self.sale.consolidated_invoice = "MERGED-1"
        returned = record(items=[record(serial_no="SN-1")])
        self.docs[("Sales Invoice", "CN-1")] = returned
        self.frappe.get_all.side_effect = lambda kind, **kwargs: ["CN-1"] if kind == "Sales Invoice" else []
        self.assertTrue(self.ns["_returned"](self.sale, "SN-1"))


if __name__ == "__main__":
    unittest.main()

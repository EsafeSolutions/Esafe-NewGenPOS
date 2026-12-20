"""Add warranty snapshots to native documents; no separate stock ledger."""
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def setup():
    fields = {}
    fields["Item"] = [
        dict(fieldname="esafepos_supplier_warranty_days", label="Supplier Warranty Days", fieldtype="Int", default=0),
        dict(fieldname="esafepos_warranty_terms", label="Warranty Terms", fieldtype="Small Text"),
    ]
    for kind in ("POS Invoice Item", "Sales Invoice Item", "Delivery Note Item"):
        fields[kind] = [dict(row, read_only=1, allow_on_submit=1) for row in [
            dict(fieldname="esafepos_warranty_recorded", label="Warranty Snapshot Recorded", fieldtype="Check", no_copy=1),
            dict(fieldname="esafepos_warranty_days", label="Warranty Days", fieldtype="Int"),
            dict(fieldname="esafepos_warranty_start_date", label="Warranty Start", fieldtype="Date"),
            dict(fieldname="esafepos_warranty_end_date", label="Warranty End", fieldtype="Date"),
            dict(fieldname="esafepos_warranty_terms", label="Warranty Terms", fieldtype="Small Text"),
        ]]
    fields["Purchase Invoice Item"] = [
        dict(fieldname="esafepos_supplier_warranty_days", label="Supplier Warranty Days", fieldtype="Int"),
        dict(fieldname="esafepos_supplier_warranty_override", label="Supplier Warranty Override", fieldtype="Check"),
    ]
    fields["Serial No"] = [dict(row, read_only=1) for row in [
        dict(fieldname="esafepos_supplier_warranty_recorded", label="Supplier Warranty Recorded", fieldtype="Check"),
        dict(fieldname="esafepos_supplier_warranty_days", label="Supplier Warranty Days", fieldtype="Int"),
        dict(fieldname="esafepos_supplier_warranty_start", label="Supplier Warranty Start", fieldtype="Date"),
        dict(fieldname="esafepos_supplier_warranty_end", label="Supplier Warranty End", fieldtype="Date"),
        dict(fieldname="esafepos_warranty_supplier", label="Warranty Supplier", fieldtype="Link", options="Supplier"),
    ]]
    claim = [
        ("profile", "Handling Outlet", "Link", "POS Profile"),
        ("source_type", "Sale Type", "Select", "POS Invoice\nSales Invoice"),
        ("source_name", "Original Sale", "Dynamic Link", "esafepos_source_type"),
        ("source_row", "Original Sale Row", "Data", None),
        ("warranty_start", "Customer Warranty Start", "Date", None),
        ("warranty_estimated", "Historical Warranty Estimate", "Check", None),
        ("supplier", "Warranty Supplier", "Link", "Supplier"),
        ("supplier_start", "Supplier Warranty Start", "Date", None),
        ("supplier_end", "Supplier Warranty End", "Date", None),
        ("supplier_reference", "Supplier Claim Reference", "Data", None),
        ("service_stage", "Service Stage", "Select", "Received\nDiagnosing\nAwaiting supplier\nRepairing\nReady for collection\nClosed\nCancelled"),
        ("outcome", "Resolution Outcome", "Select", "\nRepaired\nReplaced\nRefunded\nRejected"),
        ("return_type", "Return Type", "Select", "\nPOS Invoice\nSales Invoice"),
        ("return_name", "Return Voucher", "Dynamic Link", "esafepos_return_type"),
        ("replacement_type", "Replacement Sale Type", "Select", "\nPOS Invoice\nSales Invoice"),
        ("replacement_name", "Replacement Sale", "Dynamic Link", "esafepos_replacement_type"),
        ("replacement_serial", "Replacement Serial", "Link", "Serial No"),
        ("replacement_policy", "Replacement Warranty Policy", "Data", None),
        ("replacement_key", "Replacement Unit Identity", "Data", None),
        ("request_key", "Warranty Request Identity", "Data", None),
        ("request_hash", "Warranty Request Hash", "Data", None),
        ("last_key", "Last Warranty Action", "Data", None),
        ("last_hash", "Last Warranty Action Hash", "Data", None),
    ]
    fields["Warranty Claim"] = [dict(fieldname="esafepos_" + name, label=label, fieldtype=kind,
        **({"options": options} if options else {}), read_only=1, no_copy=1,
        **({"unique": 1} if name in ("request_key", "replacement_key") else {})) for name, label, kind, options in claim]
    additions = {kind: [row for row in rows if not frappe.get_meta(kind).has_field(row["fieldname"])]
                 for kind, rows in fields.items() if frappe.db.exists("DocType", kind)}
    create_custom_fields(additions, update=True)

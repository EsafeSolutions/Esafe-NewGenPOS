"""Server-backed workstation preferences. Device possession never grants ERP access."""
import hashlib
import json
import math
import re
from datetime import datetime, timezone
from uuid import UUID, uuid4

import frappe
from frappe import _

DOCTYPE = "EsafePOS Device"
KINDS = ("display", "printers")


@frappe.whitelist(methods=["POST"])
def report_health(device_token, pos_profile, health):
    """Last known workstation evidence only; never authorizes a sale or print."""
    _access(pos_profile)
    if not pos_profile:
        frappe.throw(_("Select an outlet."))
    if isinstance(health, str):
        health = json.loads(health)
    if not isinstance(health, dict):
        frappe.throw(_("Invalid terminal report."))
    connection = health.get("printer", "disconnected")
    if connection not in ("connected", "disconnected", "connecting", "approving", "approval-required"):
        frappe.throw(_("Invalid printer connection state."))
    counts = {}
    for key in ("queued", "refused"):
        value = health.get(key, 0)
        if type(value) is not int or not 0 <= value <= 1000000:
            frappe.throw(_("Invalid terminal sales count."))
        counts[key] = value
    version = health.get("version", "")
    if not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        frappe.throw(_("Invalid terminal version."))
    doc = _device(device_token, locked=True)
    settings = json.loads(doc.settings or "{}")
    printers = health.get("printers", [])
    if not isinstance(printers, list) or len(printers) > 100:
        frappe.throw(_("Invalid terminal printer inventory."))
    safe_printers = []
    for printer in printers:
        if (not isinstance(printer, dict) or not isinstance(printer.get("id"), str)
                or not printer["id"] or len(printer["id"]) > 300
                or not isinstance(printer.get("name", ""), str) or len(printer.get("name", "")) > 300
                or type(printer.get("approved", False)) is not bool):
            frappe.throw(_("Invalid terminal printer inventory."))
        safe_printers.append({key: printer.get(key, False if key == "approved" else "") for key in ("id", "name", "approved")})
    settings["_terminal_health"] = dict(counts, profile=pos_profile,
        seen_at=datetime.now(timezone.utc).isoformat(), user=frappe.session.user,
        version=version, printer=connection, printers=safe_printers,
        remote_protocol=1 if health.get("remote_protocol") == 1 else 0,
        locked=health.get("locked") is True)
    from esafepos.api.terminal_management import pending_commands
    commands = pending_commands(settings, pos_profile)
    doc.settings = json.dumps(settings)
    doc.save(ignore_permissions=True)
    return {"ok": True, "commands": commands}


@frappe.whitelist()
def list_terminals(pos_profile, start=0):
    _access(pos_profile, manage=True)
    if not pos_profile:
        frappe.throw(_("Select an outlet."))
    start = max(0, min(50000, int(start)))
    rows = frappe.get_all(DOCTYPE, fields=["name", "label", "settings"],
                          order_by="name asc", start=start, page_length=200)
    result = []
    for row in rows:
        settings = json.loads(row.settings or "{}")
        health = settings.get("_terminal_health", {})
        if health.get("profile") != pos_profile and pos_profile not in settings:
            continue
        # Do not expose another outlet's last report or any identity/recovery secrets.
        visible = health if health.get("profile") == pos_profile else {}
        from esafepos.api.terminal_management import command_history
        result.append(dict(device_id=row.name, label=row.label, health=visible,
                           commands=command_history(settings, pos_profile)))
    return {"terminals": result, "next_start": start + 200 if len(rows) == 200 else None}


@frappe.whitelist(methods=["POST"])
def rename_terminal(pos_profile, device_id, label):
    _access(pos_profile, manage=True)
    if not pos_profile or not isinstance(label, str) or not label.strip() or len(label) > 100:
        frappe.throw(_("Enter an outlet and a terminal name within 100 characters."))
    doc = frappe.get_doc(DOCTYPE, device_id)
    settings = json.loads(doc.settings or "{}")
    if settings.get("_terminal_health", {}).get("profile") != pos_profile and pos_profile not in settings:
        frappe.throw(_("Terminal not found for this outlet."), frappe.PermissionError)
    doc.label = label.strip()
    doc.save(ignore_permissions=True)
    from esafepos.api import audit
    audit.log(audit.SETTINGS_CHANGE, pos_profile=pos_profile, detail="Terminal renamed: " + doc.name)
    return {"ok": True}


def _key(value):
    try:
        if str(UUID(value)) != value:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        frappe.throw(_("Invalid device identity or recovery code."))
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _access(pos_profile=None, manage=False):
    if frappe.session.user == "Guest" or not (
        frappe.has_permission("POS Invoice", "read") or frappe.has_permission("EsafePOS Settings", "write")
    ):
        frappe.throw(_("You do not have access to POS device settings."), frappe.PermissionError)
    if manage and not frappe.has_permission("EsafePOS Settings", "write"):
        frappe.throw(_("Only a settings manager can change saved device printers or recover a device."), frappe.PermissionError)
    if pos_profile:
        from esafepos.api import permissions
        permissions.assert_outlet(pos_profile)
        if manage:
            frappe.get_doc("POS Profile", pos_profile).check_permission("write")
    if not frappe.db.exists("DocType", DOCTYPE):
        frappe.throw(_("Run the site migration to enable saved device settings."))


def _device(device_token, locked=False):
    key = _key(device_token)
    name = frappe.db.get_value(DOCTYPE, {"device_key": key}, "name", for_update=locked)
    if not name:
        frappe.throw(_("Device not registered. Reconnect to register this browser."))
    return frappe.get_doc(DOCTYPE, name)


def _summary(doc):
    return {"device_id": doc.name, "label": doc.label, "workstation": doc.workstation_id,
            "print_workstation": doc.print_workstation_id,
            "has_recovery_code": bool(doc.recovery_hash)}


def _resolved_device(name):
    doc = frappe.get_doc(DOCTYPE, name)
    filters = {"print_workstation_id": doc.print_workstation_id, "name": ["!=", doc.name]}
    other = frappe.db.get_value(DOCTYPE, filters, "name")
    if other and other != doc.name:
        frappe.db.get_value("DocType", DOCTYPE, "name", for_update=True)
        frappe.db.get_value(DOCTYPE, doc.name, "name", for_update=True)
        doc.reload()
        filters["print_workstation_id"] = doc.print_workstation_id
        if frappe.db.get_value(DOCTYPE, filters, "name", for_update=True):
            doc.print_workstation_id = str(uuid4())
            doc.save(ignore_permissions=True)
    return _summary(doc)


@frappe.whitelist(methods=["POST"])
def resolve(device_token, workstation, print_workstation):
    _access()
    key = _key(device_token)
    if not isinstance(workstation, str) or not re.fullmatch(r"[A-Za-z0-9-]{16,80}", workstation):
        frappe.throw(_("Invalid workstation identity."))
    _key(print_workstation)
    name = frappe.db.get_value(DOCTYPE, {"device_key": key}, "name")
    if name:
        return _resolved_device(name)
    # Serialize first registrations until the request commits. This existing
    # metadata row also protects copied workstation IDs across different tokens.
    frappe.db.get_value("DocType", DOCTYPE, "name", for_update=True)
    existing = frappe.db.get_value(DOCTYPE, {"device_key": key},
                                   ["name", "label", "workstation_id", "print_workstation_id", "recovery_hash"],
                                   as_dict=True, for_update=True)
    if existing:
        return _summary(existing)
    if frappe.db.get_value(DOCTYPE, {"workstation_id": workstation}, "name", for_update=True):
        workstation = str(uuid4())
    if frappe.db.get_value(DOCTYPE, {"print_workstation_id": print_workstation}, "name", for_update=True):
        print_workstation = str(uuid4())
    doc = frappe.get_doc({"doctype": DOCTYPE, "device_key": key,
                          "label": "POS device", "workstation_id": workstation,
                          "print_workstation_id": print_workstation, "settings": "{}"})
    # A deterministic initial name serializes registration across workers.
    frappe.db.savepoint("device_registration")
    try:
        doc.insert(ignore_permissions=True, set_name=key)
    except (frappe.DuplicateEntryError, frappe.UniqueValidationError):
        frappe.db.rollback(save_point="device_registration")
        row = frappe.db.get_value(DOCTYPE, {"device_key": key},
                                  ["name", "label", "workstation_id", "print_workstation_id", "recovery_hash"],
                                  as_dict=True, for_update=True)
        return _summary(row)
    return _summary(doc)


@frappe.whitelist(methods=["POST"])
def load(device_token, pos_profile):
    if not pos_profile:
        frappe.throw(_("Select an outlet."))
    _access(pos_profile)
    doc = _device(device_token)
    preferences = json.loads(doc.settings or "{}").get(pos_profile, {})
    # Drawer policies remain authoritative in the existing POS Profile registry.
    if "printers" in preferences:
        from esafepos.drawer_config import registry
        preferences["printers"]["drawer"] = registry(frappe.get_doc("POS Profile", pos_profile)).get(doc.print_workstation_id)
    return {"device_id": doc.name, "print_workstation": doc.print_workstation_id, "pos_profile": pos_profile,
            "preferences": preferences, "can_save_printers": bool(frappe.has_permission("EsafePOS Settings", "write"))}


def assert_print_workstation(device_token, workstation):
    _access()
    if _device(device_token).print_workstation_id != workstation:
        frappe.throw(_("This printer setup belongs to another device. Sync this device's settings and approve its printers."), frappe.PermissionError)


def _preferences(kind, value):
    """Bound data only. Never accept keys, approvals, jobs, or print grants."""
    if isinstance(value, str):
        value = json.loads(value)
    if not isinstance(value, dict) or len(json.dumps(value).encode("utf-8")) > 65536:
        frappe.throw(_("Device settings must be an object smaller than 64 KB."))
    if kind == "display":
        allowed = ("defaultMode", "screen", "closedMessage", "messageTitle", "messageBody", "interval", "adverts", "social")
        if value.get("defaultMode", "adverts") not in ("live", "closed", "bank", "adverts", "social", "message"):
            frappe.throw(_("Invalid default display mode."))
        for field, limit in (("screen", 200), ("closedMessage", 500), ("messageTitle", 160), ("messageBody", 1500)):
            if field in value and (not isinstance(value[field], str) or len(value[field]) > limit):
                frappe.throw(_("Invalid display text."))
        interval = value.get("interval", 15)
        if type(interval) not in (int, float) or not math.isfinite(interval) or not 5 <= interval <= 300:
            frappe.throw(_("Choose a display interval from 5 to 300 seconds."))
        for field, limit in (("adverts", 20), ("social", 12)):
            rows = value.get(field, [])
            if not isinstance(rows, list) or len(rows) > limit or any(not isinstance(row, dict) for row in rows):
                frappe.throw(_("Invalid display playlist or social links."))
    elif kind == "printers":
        allowed = ("receipt", "labels", "document", "report", "options", "receiptLayout")
        for role in ("receipt", "labels", "document", "report"):
            if role in value and (not isinstance(value[role], str) or len(value[role]) > 300):
                frappe.throw(_("Invalid saved printer identity."))
        options = value.get("options", {})
        if not isinstance(options, dict):
            frappe.throw(_("Invalid printer options."))
        cleaned = {}
        for role in ("receipt", "document", "report"):
            selected = options.get(role, {})
            if not isinstance(selected, dict) or any(key not in ("orientation", "duplex", "color") for key in selected):
                frappe.throw(_("Invalid printer options."))
            if ("orientation" in selected and selected["orientation"] not in ("portrait", "landscape")
                    or "duplex" in selected and selected["duplex"] not in ("none", "long-edge", "short-edge")
                    or "color" in selected and type(selected["color"]) is not bool):
                frappe.throw(_("Invalid printer options."))
            cleaned[role] = selected
        if "options" in value:
            value = dict(value, options=cleaned)
        layouts = value.get("receiptLayout", {})
        if not isinstance(layouts, dict) or any(str(roll) not in ("58", "80") for roll in layouts):
            frappe.throw(_("Invalid receipt paper layout."))
        calibrated = {}
        for roll, layout in layouts.items():
            if not isinstance(layout, dict):
                frappe.throw(_("Invalid receipt paper layout."))
            if "calibrated" in layout and type(layout["calibrated"]) is not bool:
                frappe.throw(_("Invalid receipt paper layout."))
            # Match the browser: legacy unverified dimensions are not calibration.
            if not layout.get("calibrated"):
                continue
            paper = layout.get("paperWidth", 48 if str(roll) == "58" else 72)
            width = layout.get("printableWidth", paper)
            inset = layout.get("inset", 3)
            margins = layout.get("margins", {})
            if (any(type(v) not in (int, float) or not math.isfinite(v) for v in (paper, width, inset))
                    or not 10 <= width <= paper <= int(roll) or not 0 <= inset <= 10 or not isinstance(margins, dict)):
                frappe.throw(_("Invalid receipt paper layout."))
            sides = {side: margins.get(side, inset) for side in ("top", "right", "bottom", "left")}
            if (any(type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 20 for v in sides.values())
                    or width - sides["left"] - sides["right"] < 10
                    or "calibrated" in layout and type(layout["calibrated"]) is not bool):
                frappe.throw(_("Invalid receipt paper layout."))
            calibrated[roll] = dict(paperWidth=paper, printableWidth=width, margins=sides, calibrated=True)
        if "receiptLayout" in value:
            value = dict(value, receiptLayout=calibrated)
    else:
        frappe.throw(_("Unknown device preference type."))
    return {key: value[key] for key in allowed if key in value}


@frappe.whitelist(methods=["POST"])
def save(device_token, pos_profile, kind, value):
    if not pos_profile:
        frappe.throw(_("Select an outlet."))
    if kind not in KINDS:
        frappe.throw(_("Unknown device preference type."))
    _access(pos_profile, manage=kind == "printers")
    value = _preferences(kind, value)
    doc = _device(device_token, locked=True)
    settings = json.loads(doc.settings or "{}")
    if pos_profile not in settings and len(settings) >= 100:
        frappe.throw(_("Review retired outlet settings before adding another outlet to this device."))
    settings.setdefault(pos_profile, {})[kind] = value
    doc.settings = json.dumps(settings)
    doc.save(ignore_permissions=True)
    return {"ok": True}


@frappe.whitelist(methods=["POST"])
def recovery_code(device_token, label):
    _access(manage=True)
    if not isinstance(label, str) or not label.strip() or len(label) > 100:
        frappe.throw(_("Enter a device name within 100 characters."))
    doc = _device(device_token, locked=True)
    code = str(uuid4())
    doc.label = label.strip()
    doc.recovery_hash = _key(code)
    doc.save(ignore_permissions=True)
    return dict(_summary(doc), recovery_code=code)


@frappe.whitelist(methods=["POST"])
def recover(device_token, code, pos_profile):
    if not pos_profile:
        frappe.throw(_("Select an outlet."))
    _access(pos_profile, manage=True)
    name = frappe.db.get_value(DOCTYPE, {"recovery_hash": _key(code)}, "name", for_update=True)
    if not name:
        frappe.throw(_("Recovery code not found. Check the saved code."))
    doc = frappe.get_doc(DOCTYPE, name)
    # Only recover a profile with settings for an outlet the manager may edit.
    settings = json.loads(doc.settings or "{}")
    if pos_profile not in settings:
        frappe.throw(_("This device has no saved settings for the selected outlet."))
    # A fresh token invalidates the previous browser's access to this profile.
    key = _key(device_token)
    if frappe.db.exists(DOCTYPE, {"device_key": key}):
        frappe.throw(_("Use a fresh device identity to recover saved settings."))
    doc.device_key = key
    # Recovery moves preferences, not authority over another machine's drawer.
    # The recovered browser must approve printers and configure its own drawer.
    doc.print_workstation_id = str(uuid4())
    doc.recovery_hash = None
    doc.save(ignore_permissions=True)
    from esafepos.api import audit
    audit.log(audit.SETTINGS_CHANGE, pos_profile=pos_profile, detail="Device settings recovered: " + doc.name)
    return _summary(doc)

"""Audited, bounded POS commands. No shell, desktop takeover or native grants."""
import json
import os
import time
from datetime import datetime, timezone
from uuid import UUID, uuid4

import frappe
from frappe import _
from esafepos.api import device_settings as devices

ACTIONS = ("restart_pos", "lock_pos", "sync_sales", "reconnect_printer", "refresh_printers", "configure_printers")
STARTED = time.monotonic()


def _audit(profile, detail):
    from esafepos.api import audit
    audit.log(audit.SETTINGS_CHANGE, pos_profile=profile, detail=detail)


def _scoped(profile, device_id):
    devices._access(profile, manage=True)
    if not profile:
        frappe.throw(_("Select an outlet."))
    frappe.db.get_value(devices.DOCTYPE, device_id, "name", for_update=True)
    doc = frappe.get_doc(devices.DOCTYPE, device_id)
    settings = json.loads(doc.settings or "{}")
    if profile not in settings and settings.get("_terminal_health", {}).get("profile") != profile:
        frappe.throw(_("Terminal not found for this outlet."), frappe.PermissionError)
    return doc, settings


def _authorized(command):
    from esafepos.api import permissions
    user, profile = command["requested_by"], command["profile"]
    return (bool(frappe.has_permission("EsafePOS Settings", "write", user=user))
            and permissions.can_use_outlet(profile, user=user)
            and bool(frappe.has_permission("POS Profile", "write", doc=profile, user=user)))


def _expire(commands):
    for command in commands:
        if command["status"] in ("queued", "claimed") and command["expires_at"] <= time.time():
            command["status"] = "expired" if command["status"] == "queued" else "uncertain"
            command["result"] = "Expired before execution" if command["status"] == "expired" else "No final acknowledgement; inspect terminal before retrying"


def command_history(settings, profile):
    commands = settings.get("_terminal_commands", [])
    _expire(commands)
    return [{key: row[key] for key in ("id", "action", "status", "requested_by", "created_at", "expires_at", "result") if key in row}
            for row in commands if row["profile"] == profile][-20:]


def pending_commands(settings, profile):
    commands = settings.get("_terminal_commands", [])
    _expire(commands)
    return [{key: row[key] for key in ("id", "action", "profile", "expires_at")}
            for row in commands if row["profile"] == profile and row["status"] == "queued" and _authorized(row)][:1]


@frappe.whitelist(methods=["POST"])
def request_command(pos_profile, device_id, action, request_id, configuration=None):
    doc, settings = _scoped(pos_profile, device_id)
    if action not in ACTIONS:
        frappe.throw(_("Unsupported terminal action."))
    try:
        if str(UUID(request_id)) != request_id:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        frappe.throw(_("Invalid command identity."))
    configuration = json.loads(configuration) if isinstance(configuration, str) else configuration
    if action == "configure_printers":
        if not isinstance(configuration, dict) or any(key not in ("receipt", "labels", "document", "report", "options") for key in configuration):
            frappe.throw(_("Choose printer roles and supported driver options."))
        configuration = devices._preferences("printers", configuration)
        approved = {row["id"] for row in settings.get("_terminal_health", {}).get("printers", []) if row.get("approved")}
        if any(configuration.get(role) and configuration[role] not in approved for role in ("receipt", "labels", "document", "report")):
            frappe.throw(_("Approve each selected printer on the target terminal first."))
    elif configuration:
        frappe.throw(_("This action does not accept configuration."))
    commands = settings.setdefault("_terminal_commands", [])
    _expire(commands)
    for previous in commands:
        if previous["id"] == request_id:
            if (previous["action"] != action or previous["profile"] != pos_profile
                    or previous["requested_by"] != frappe.session.user or previous.get("configuration") != configuration):
                frappe.throw(_("Command identity already used for a different request."))
            return {"ok": True, "command_id": request_id}
    if sum(row["status"] in ("queued", "claimed") for row in commands) >= 10:
        frappe.throw(_("Resolve the pending terminal commands first."))
    commands.append(dict(id=request_id, action=action, configuration=configuration,
        profile=pos_profile, requested_by=frappe.session.user, status="queued", result="",
        created_at=datetime.now(timezone.utc).isoformat(), expires_at=time.time() + 600))
    settings["_terminal_commands"] = commands[-50:]
    doc.settings = json.dumps(settings)
    doc.save(ignore_permissions=True)
    _audit(pos_profile, "Remote POS command queued: " + action + " / " + doc.name + " / " + request_id)
    return {"ok": True, "command_id": request_id}


@frappe.whitelist(methods=["POST"])
def claim_command(device_token, pos_profile, command_id):
    devices._access(pos_profile)
    doc = devices._device(device_token, locked=True)
    settings = json.loads(doc.settings or "{}")
    if settings.get("_terminal_health", {}).get("profile") != pos_profile:
        frappe.throw(_("Terminal outlet changed."), frappe.PermissionError)
    commands = settings.get("_terminal_commands", [])
    _expire(commands)
    command = next((row for row in commands if row["id"] == command_id and row["profile"] == pos_profile), None)
    if not command or command["status"] != "queued" or not _authorized(command):
        return {"command": None}
    command["status"] = "claimed"
    command["claim_id"] = str(uuid4())
    doc.settings = json.dumps(settings)
    doc.save(ignore_permissions=True)
    _audit(pos_profile, "Remote POS command claimed: " + command_id + " / " + doc.name)
    return {"command": command}


@frappe.whitelist(methods=["POST"])
def acknowledge_command(device_token, pos_profile, command_id, claim_id, status, result=""):
    devices._access(pos_profile)
    if status not in ("completed", "failed") or not isinstance(result, str) or len(result) > 500:
        frappe.throw(_("Invalid command result."))
    doc = devices._device(device_token, locked=True)
    settings = json.loads(doc.settings or "{}")
    command = next((row for row in settings.get("_terminal_commands", []) if row["id"] == command_id and row["profile"] == pos_profile), None)
    if not command or command.get("claim_id") != claim_id or command["status"] not in ("claimed", "uncertain", status):
        frappe.throw(_("Command claim does not match this terminal."), frappe.PermissionError)
    # Repeated acknowledgements cannot change a completed command's outcome.
    if command["status"] == status:
        return {"ok": True}
    command["status"], command["result"] = status, result
    if status == "completed" and command["action"] == "configure_printers":
        printers = settings.setdefault(pos_profile, {}).setdefault("printers", {})
        if "receipt" in command["configuration"] and command["configuration"]["receipt"] != printers.get("receipt"):
            printers.pop("receiptLayout", None)
        for key, value in command["configuration"].items():
            if key == "options":
                for role, options in value.items():
                    printers.setdefault("options", {}).setdefault(role, {}).update(options)
            else:
                printers[key] = value
    doc.settings = json.dumps(settings)
    doc.save(ignore_permissions=True)
    _audit(pos_profile, "Remote POS command " + status + ": " + command_id + " / " + doc.name)
    return {"ok": True}


@frappe.whitelist(methods=["POST"])
def cancel_command(pos_profile, device_id, command_id):
    doc, settings = _scoped(pos_profile, device_id)
    command = next((row for row in settings.get("_terminal_commands", []) if row["id"] == command_id and row["profile"] == pos_profile), None)
    if not command or command["status"] != "queued":
        frappe.throw(_("Only an unclaimed command can be cancelled."))
    command["status"], command["result"] = "cancelled", "Cancelled by " + frappe.session.user
    doc.settings = json.dumps(settings)
    doc.save(ignore_permissions=True)
    _audit(pos_profile, "Remote POS command cancelled: " + command_id)
    return {"ok": True}


@frappe.whitelist()
def server_status(pos_profile):
    devices._access(pos_profile, manage=True)
    started = time.monotonic()
    frappe.db.sql("select 1")
    metrics = dict(available=True, checked_at=datetime.now(timezone.utc).isoformat(),
        database_ms=round((time.monotonic() - started) * 1000, 1),
        frappe_version=getattr(frappe, "__version__", "unknown"), cpu_count=os.cpu_count(),
        process_cpu_seconds=round(time.process_time(), 2), monitor_uptime_seconds=round(time.monotonic() - STARTED),
        cloud_quota=None, database_bytes=None, load_average=None, memory=None)
    try:
        metrics["load_average"] = list(os.getloadavg())
    except (AttributeError, OSError):
        pass
    try:
        import psutil
        memory = psutil.virtual_memory()
        metrics["memory"] = dict(total=memory.total, available=memory.available, percent=memory.percent,
                                 process_rss=psutil.Process().memory_info().rss)
    except Exception:
        pass
    try:
        frappe.db.savepoint("terminal_usage_metadata")
        if frappe.conf.get("db_type") == "postgres":
            metrics["database_bytes"] = frappe.db.sql("select pg_database_size(current_database())")[0][0]
        else:
            metrics["database_bytes"] = frappe.db.sql("select coalesce(sum(data_length + index_length),0) from information_schema.tables where table_schema = database()")[0][0]
    except Exception:
        # Hosting providers may deny size metadata. Never fabricate a quota.
        frappe.db.rollback(save_point="terminal_usage_metadata")
    return metrics

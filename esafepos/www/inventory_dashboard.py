"""Installable inventory app shell; every API enforces live permissions."""
from pathlib import Path
import frappe
from esafepos.www.pos import _hash_shell

no_cache = 1


def get_context(context):
    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/inventory-dashboard"
        raise frappe.Redirect
    from esafepos import __version__
    context.csrf_token = frappe.sessions.get_csrf_token()
    folder = Path(frappe.get_app_path("esafepos", "public", "pos"))
    try:
        files = []
        for name in ("inventory-dashboard.js", "inventory-dashboard.css", "inventory-dashboard.webmanifest", "inventory-dashboard-sw.js"):
            path = folder / name
            stat = path.stat()
            files.append((path, stat.st_mtime_ns, stat.st_size))
        context.inventory_revision = __version__ + "-" + _hash_shell(tuple(files))
    except OSError:
        context.inventory_revision = __version__
    return context

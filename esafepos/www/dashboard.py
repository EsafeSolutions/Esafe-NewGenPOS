"""Standalone dashboard shell; reports enforce access on every request."""
import frappe
from pathlib import Path
from esafepos.www.pos import _hash_shell

no_cache = 1


def get_context(context):
    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/dashboard"
        raise frappe.Redirect
    from esafepos import __version__
    folder = Path(frappe.get_app_path("esafepos", "public", "pos"))
    try:
        files = []
        for name in ("dashboard.js", "dashboard.css", "dashboard.webmanifest", "dashboard-sw.js"):
            path = folder / name
            stat = path.stat()
            files.append((path, stat.st_mtime_ns, stat.st_size))
        context.dashboard_revision = __version__ + "-" + _hash_shell(tuple(files))
    except OSError:
        context.dashboard_revision = __version__
    return context

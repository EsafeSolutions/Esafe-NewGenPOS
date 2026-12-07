# Copyright (c) 2026 Esafe (PVT) LTD
# SPDX-License-Identifier: AGPL-3.0-only
# "EsafePOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md.
"""Serve the till, sales and inventory workers at their fixed root URLs.

A service worker may only control pages at or below its OWN path, so a worker
served from /assets/esafepos/pos/ could never control /pos. It has to come from
the site root, and Frappe will not serve a .js file out of an app's www folder
(every version from v13 to v15 excludes js, css, json and friends from static
pages on purpose). A page renderer is the supported way in, so this one answers
only the three named worker files and leaves every other request alone.

The file itself is the one that ships with the bundle, so there is a single
copy: /assets/esafepos/pos/sw.js and /sw.js are the same bytes.

On Frappe v13 the page_renderer hook does not exist, so /sw.js is simply not
found there: the till keeps working exactly as it did, it just cannot open
without a connection.
"""

import os
from pathlib import Path

import frappe

PATH = "sw.js"


def _file(name="sw.js"):
    filename = name if name in ("dashboard-sw.js", "inventory-dashboard-sw.js") else "sw.js"
    return os.path.join(frappe.get_app_path("esafepos"), "public", "pos", filename)


class ServiceWorkerPage:
    def __init__(self, path=None, http_status_code=None):
        self.path = (path or "").strip("/")
        self.http_status_code = http_status_code

    def can_render(self):
        return self.path in (PATH, "dashboard-sw.js", "inventory-dashboard-sw.js") and os.path.isfile(_file(self.path))

    def render(self):
        from werkzeug.wrappers import Response

        # A fixed path inside the app (_file), never anything the request names.
        body = Path(_file(self.path)).read_bytes()
        response = Response(body, mimetype="text/javascript")
        # Registered from the root so it can take charge of /pos, and told to
        # stay there: it must never answer for the desk.
        response.headers["Service-Worker-Allowed"] = {
            "dashboard-sw.js": "/dashboard", "inventory-dashboard-sw.js": "/inventory-dashboard",
        }.get(self.path, "/pos")
        # The worker carries the shell revision in its URL, so the browser
        # asks for a new one on every changed build.
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

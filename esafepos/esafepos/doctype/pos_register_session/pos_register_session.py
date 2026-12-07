# Copyright (c) 2026 Esafe (PVT) LTD
# SPDX-License-Identifier: AGPL-3.0-only
# "ESAFEPOS" is a trademark of Esafe (PVT) LTD. See TRADEMARKS.md.
import frappe
from frappe import _
from frappe.model.document import Document


class POSRegisterSession(Document):
    def validate(self):
        # A live Open session or an unreleased Closing session blocks a new
        # drawer. A manager-released pending close retains its own posting but
        # can coexist with its successor. Share the API's admission guard.
        if self.status == "Open" and self.is_new():
            from esafepos.api.session import shift_scope
            from esafepos.api.register import _blocking_session_for_open
            existing = _blocking_session_for_open(self.pos_profile,
                (self.opened_by or frappe.session.user) if shift_scope() == "Per cashier" else None)
            if existing:
                if existing.status == "Closing":
                    frappe.throw(
                        _("Register {0} has a previous shift ({1}) whose closing is still finalising or has failed. Retry that closing before opening a new shift.").format(
                            self.pos_profile, existing.name
                        )
                    )
                frappe.throw(
                    _("Register {0} already has an open session ({1})").format(
                        self.pos_profile, existing.name
                    )
                )

    def on_cancel(self):
        if self.get("combined_drawer"):
            frappe.throw(_("Close linked shifts together from Combined cash drawer."))
        self._cancel_opening_entry()

    def on_trash(self):
        if self.get("combined_drawer"):
            frappe.throw(_("A linked drawer shift must be retained for reconciliation."))
        # Deleting a shift that handled cash would leave its movements and its
        # native opening entry dangling with no way to reconcile them.
        if self.get("cash_movements"):
            frappe.throw(
                _("Shift {0} recorded cash movements and can't be deleted. Cancel it instead.").format(self.name)
            )
        self._cancel_opening_entry()

    def _cancel_opening_entry(self):
        """Cancel the native POS Opening Entry this shift created, so cancelling
        or deleting the shift never leaves an orphan "Open" entry behind, that
        orphan is exactly what used to make the next cashier resume a dead
        shift."""
        name = self.get("pos_opening_entry")
        if not name or not frappe.db.exists("POS Opening Entry", name):
            return
        try:
            entry = frappe.get_doc("POS Opening Entry", name)
            if entry.docstatus == 1:
                entry.flags.ignore_permissions = True
                entry.cancel()
        except Exception:
            frappe.log_error(
                title="EsafePOS: could not cancel POS Opening Entry",
                message=frappe.get_traceback(),
            )

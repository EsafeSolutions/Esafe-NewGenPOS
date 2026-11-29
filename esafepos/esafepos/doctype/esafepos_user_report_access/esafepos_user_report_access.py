from frappe.model.document import Document


class EsafePOSUserReportAccess(Document):
    def validate(self):
        from esafepos.report_permissions import validate_policy

        validate_policy(self)

    def on_trash(self):
        from esafepos.report_permissions import require_manager
        from esafepos.api.user_access import _check_user

        require_manager()
        _check_user(self.user, require_enabled=False)

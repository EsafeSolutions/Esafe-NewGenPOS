"""Dashboard scope boundaries without a running Frappe bench."""
import ast
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.frappe = Mock()
        self.frappe.PermissionError = PermissionError
        self.frappe.throw.side_effect = self.throw
        self.modules = {}
        for name in ("esafepos.reports_access", "esafepos.api.permissions", "esafepos.api.reports", "esafepos.api.session"):
            self.modules[name] = ModuleType(name)
        self.access = self.modules["esafepos.reports_access"]
        self.access.registers = Mock(return_value=["Viewer"])
        self.permissions = self.modules["esafepos.api.permissions"]
        self.permissions.can_use_outlet = Mock(side_effect=lambda p: p != "Denied")
        self.permissions.allowed_companies = Mock(return_value=["Shop"])
        self.reports = self.modules["esafepos.api.reports"]
        self.reports.can_see_report = Mock(return_value=True)
        self.modules["esafepos.api.session"]._user_profiles = Mock(return_value=["Assigned", "Denied"])
        self.patch = patch.dict(sys.modules, self.modules)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        tree = ast.parse(Path(__file__).with_name("dashboard.py").read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef))
        function.decorator_list = []
        namespace = {"frappe": self.frappe, "_": lambda text: text, "nowdate": lambda: "2026-12-07"}
        exec(compile(ast.Module(body=[function], type_ignores=[]), "dashboard.py", "exec"), namespace)
        self.bootstrap = namespace["bootstrap"]
        self.frappe.get_all.return_value = [SimpleNamespace(name="Assigned", company="Shop"), SimpleNamespace(name="Other", company="Other company")]

    @staticmethod
    def throw(message, kind):
        raise kind(message)

    def test_denied_report_does_not_query_profiles(self):
        self.reports.can_see_report.return_value = False
        with self.assertRaises(PermissionError):
            self.bootstrap()
        self.frappe.get_all.assert_not_called()

    def test_scopes_respect_viewer_registers_outlet_and_company_permissions(self):
        result = self.bootstrap()
        self.assertEqual(result["today"], "2026-12-07")
        self.assertEqual(result["companies"], ["Shop"])
        self.assertEqual([p.name for p in result["profiles"]], ["Assigned"])
        self.assertEqual(self.frappe.get_all.call_args.kwargs["filters"], {"name": ["in", ["Assigned", "Viewer"]], "disabled": 0})

    def test_no_registers_never_requests_an_unscoped_list(self):
        self.access.registers.return_value = []
        self.modules["esafepos.api.session"]._user_profiles.return_value = []
        self.frappe.get_all.return_value = []
        self.assertEqual(self.bootstrap()["companies"], [])
        self.assertEqual(self.frappe.get_all.call_args.kwargs["filters"]["name"], ["in", [""]])


if __name__ == "__main__":
    unittest.main()

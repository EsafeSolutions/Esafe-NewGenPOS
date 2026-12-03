"""Focused permission and validation checks; no installed Frappe bench required."""
import ast
import datetime
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock


class TaskTests(unittest.TestCase):
    def setUp(self):
        tree = ast.parse(Path(__file__).with_name("tasks.py").read_text(encoding="utf-8"))
        nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
        for node in nodes:
            node.decorator_list = []
        self.frappe = Mock()
        self.frappe.session.user = "cashier"
        self.frappe.PermissionError = PermissionError
        self.frappe.throw.side_effect = lambda message, *args: (_ for _ in ()).throw(ValueError(message))
        self.frappe.parse_json.side_effect = lambda value: value
        self.permissions = Mock()
        self.permissions.is_manager.return_value = False
        self.profile = SimpleNamespace(name="Outlet A", company="Company A")
        self.ns = dict(frappe=self.frappe, permissions=self.permissions, enabled=lambda key: True,
                       TASK="EsafePOS Task", FIELDS=["name", "modified"],
                       get_datetime=lambda value: datetime.datetime.fromisoformat(str(value)),
                       nowdate=lambda: "2026-12-03", now_datetime=lambda: datetime.datetime(2026, 12, 3, 10),
                       add_days=lambda value, days: (datetime.date.fromisoformat(str(value)) + datetime.timedelta(days=days)).isoformat())
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "tasks.py", "exec"), self.ns)
        self.ns["context"] = lambda profile: self.profile

    def doc(self, owner="cashier", assigned="employee", profile="Outlet A"):
        doc = Mock()
        doc.pos_profile, doc.owner, doc.assigned_user = profile, owner, assigned
        doc.modified = "2026-12-03 10:00:00"
        doc.is_new.return_value = False
        doc.employee = "EMP-1"
        self.frappe.get_doc.return_value = doc
        return doc

    def test_other_user_cannot_access_task(self):
        with self.assertRaises(ValueError):
            self.ns["task_access"](self.doc(owner="someone", assigned="other"), self.profile)

    def test_outlet_boundary_applies_to_manager(self):
        self.permissions.is_manager.return_value = True
        with self.assertRaises(ValueError):
            self.ns["task_access"](self.doc(profile="Other"), self.profile)

    def test_assignee_can_complete_without_reassigning(self):
        doc = self.doc(owner="creator", assigned="cashier")
        self.ns["save_task"]("Outlet A", {"name": "T1", "modified": doc.modified,
            "status": "Completed", "employee": "EMP-OTHER", "title": "Changed title"})
        self.assertEqual(doc.status, "Completed")
        self.assertEqual(doc.employee, "EMP-1")
        doc.save.assert_called_once_with(ignore_permissions=True)

    def test_stale_edit_rejected(self):
        doc = self.doc()
        with self.assertRaisesRegex(ValueError, "changed"):
            self.ns["save_task"]("Outlet A", {"name": "T1", "modified": "stale"})
        doc.save.assert_not_called()

    def test_reminder_after_due_date_rejected(self):
        doc = self.doc()
        with self.assertRaisesRegex(ValueError, "on or before"):
            self.ns["save_task"]("Outlet A", {"name": "T1", "modified": doc.modified,
                "title": "Deposit cheque", "due_date": "2026-12-03", "remind_at": "2026-12-04 09:00:00"})
        doc.save.assert_not_called()

    def test_employee_from_other_company_rejected(self):
        doc = self.doc()
        employee = SimpleNamespace(company="Other", status="Active", check_permission=Mock())
        self.frappe.get_doc.side_effect = lambda kind, name: doc if kind == "EsafePOS Task" else employee
        with self.assertRaisesRegex(ValueError, "this company"):
            self.ns["save_task"]("Outlet A", {"name": "T1", "modified": doc.modified,
                "title": "Follow up", "due_date": "2026-12-03", "remind_at": "2026-12-03 09:00:00", "employee": "EMP-OTHER"})
        doc.save.assert_not_called()

    def test_disabled_assigned_login_rejected(self):
        doc = self.doc()
        employee = SimpleNamespace(company="Company A", status="Active", user_id="disabled", check_permission=Mock())
        self.frappe.get_doc.side_effect = lambda kind, name: doc if kind == "EsafePOS Task" else employee
        self.frappe.get_cached_value.return_value = 0
        with self.assertRaisesRegex(ValueError, "enabled"):
            self.ns["save_task"]("Outlet A", {"name": "T1", "modified": doc.modified,
                "title": "Follow up", "due_date": "2026-12-03", "remind_at": "2026-12-03 09:00:00", "employee": "EMP-OTHER"})

    def test_non_manager_list_is_creator_or_assignee_scoped(self):
        self.frappe.get_all.return_value = []
        self.ns["automatic_reminders"] = lambda profile: []
        self.ns["list_tasks"]("Outlet A")
        kwargs = self.frappe.get_all.call_args[1]
        self.assertEqual(kwargs["filters"]["pos_profile"], "Outlet A")
        self.assertEqual(kwargs["or_filters"], {"owner": "cashier", "assigned_user": "cashier"})
        active = self.frappe.get_all.call_args_list[0][1]
        self.assertEqual(active["filters"]["status"], ["in", ["Open", "In progress"]])
        self.assertEqual(kwargs["order_by"], "modified desc")

    def test_automatic_sources_have_live_status_and_outlet_filters(self):
        self.frappe.get_list.return_value = []
        self.ns["automatic_reminders"](self.profile)
        cheque, invoice = self.frappe.get_list.call_args_list
        self.assertEqual(cheque[1]["filters"]["pos_profile"], "Outlet A")
        self.assertNotIn("Cleared", cheque[1]["filters"]["status"][1])
        self.assertEqual(invoice[1]["filters"]["outstanding_amount"], [">", 0])
        self.assertEqual(invoice[1]["filters"]["esafepos_b2b_profile"], "Outlet A")


if __name__ == "__main__":
    unittest.main()

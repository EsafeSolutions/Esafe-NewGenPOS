"""Standalone authorization and state checks for operational shift release."""
import ast
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import Mock, patch


class ForceCloseTests(unittest.TestCase):
    def setUp(self):
        self.frappe = Mock()
        self.frappe.PermissionError = PermissionError
        def refuse(message, kind=ValueError):
            raise kind(message)
        self.frappe.throw.side_effect = refuse
        self.permissions = Mock()
        self.doc = Mock(status="Closing", closing_status="Failed", pos_profile="Till")
        self.doc.name = "REG-1"
        self.doc.get.side_effect = lambda key: {"pos_opening_entry": "OPEN-1", "erpnext_days": []}.get(key)
        self.opening = Mock(pos_profile="Till", docstatus=1)
        self.frappe.get_doc.side_effect = lambda dt, *a, **kw: self.doc if dt == "POS Register Session" else self.opening
        self.ns = dict(frappe=self.frappe, _=lambda s: s, _acquire_lock=Mock(return_value=True),
                       _release_lock=Mock(), _audit_register=Mock())
        tree = ast.parse(Path(__file__).with_name("register.py").read_text(encoding="utf-8"))
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "force_close_shift")
        node.decorator_list = []
        exec(compile(ast.Module(body=[node], type_ignores=[]), "register.py", "exec"), self.ns)
        import esafepos.api
        self.patch = patch.object(esafepos.api, "permissions", self.permissions, create=True)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.mods = patch.dict(sys.modules, {"frappe.utils": SimpleNamespace(escape_html=lambda s: s)})
        self.mods.start()
        self.addCleanup(self.mods.stop)

    def run_release(self, reason="Manager reviewed"):
        return self.ns["force_close_shift"]("REG-1", reason)

    def test_manager_required(self):
        self.permissions.is_manager.return_value = False
        with self.assertRaises(PermissionError):
            self.run_release()
        self.ns["_acquire_lock"].assert_not_called()

    def test_reason_required(self):
        with self.assertRaises(ValueError):
            self.run_release(" ")
        self.opening.db_set.assert_not_called()

    def test_only_failed_closing(self):
        self.doc.status = "Open"
        with self.assertRaises(ValueError):
            self.run_release()
        self.ns["_release_lock"].assert_called_once()
        self.opening.db_set.assert_not_called()

    def test_release_preserves_failed_session(self):
        self.assertTrue(self.run_release()["released"])
        self.opening.db_set.assert_called_once_with("status", "Closed")
        self.doc.db_set.assert_called_once_with("force_shift_released", 1)
        self.assertEqual(self.doc.status, "Closing")
        self.assertEqual(self.doc.closing_status, "Failed")
        self.doc.add_comment.assert_called_once()

    def test_busy_worker_blocks_release(self):
        self.ns["_acquire_lock"].return_value = False
        with self.assertRaises(ValueError):
            self.run_release()
        self.opening.db_set.assert_not_called()
        self.ns["_release_lock"].assert_not_called()


if __name__ == "__main__":
    unittest.main()

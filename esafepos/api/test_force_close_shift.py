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
        self.permissions.assert_outlet = Mock()
        self.doc = Mock(status="Closing", closing_status="Failed", pos_profile="Till")
        self.doc.name = "REG-1"
        self.doc.get.side_effect = lambda key: {"pos_opening_entry": "OPEN-1", "erpnext_days": []}.get(key)
        self.opening = Mock(pos_profile="Till", docstatus=1)
        self.frappe.get_doc.side_effect = lambda dt, *a, **kw: self.doc if dt == "POS Register Session" else self.opening
        self.ns = dict(frappe=self.frappe, _=lambda s: s, _acquire_lock=Mock(return_value=True),
                       _release_lock=Mock(), _audit_register=Mock(), _enqueue_consolidation=Mock())
        tree = ast.parse(Path(__file__).with_name("register.py").read_text(encoding="utf-8"))
        nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in ("force_close_shift", "_blocking_session_for_open")]
        for node in nodes:
            node.decorator_list = []
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "register.py", "exec"), self.ns)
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
        self.ns["_enqueue_consolidation"].assert_called_once_with("REG-1")

    def test_open_guard_prefers_live_session_and_preserves_cashier_scope(self):
        self.frappe.db.get_value.return_value = SimpleNamespace(name="NEW", status="Open")
        found = self.ns["_blocking_session_for_open"]("Till", "cashier")
        self.assertEqual(found.name, "NEW")
        self.frappe.db.get_value.assert_called_once()
        self.assertEqual(self.frappe.db.get_value.call_args.args[1], {"pos_profile": "Till", "status": "Open", "opened_by": "cashier"})

    def test_open_guard_excludes_released_pending_sessions(self):
        self.frappe.db.get_value.return_value = None
        self.assertIsNone(self.ns["_blocking_session_for_open"]("Till"))
        self.assertEqual(self.frappe.db.get_value.call_args.args[1], {"pos_profile": "Till", "status": "Closing", "force_shift_released": 0})

    def test_actual_doctype_validation_uses_release_aware_guard(self):
        path = Path(__file__).parents[1] / "esafepos/doctype/pos_register_session/pos_register_session.py"
        cls = next(n for n in ast.parse(path.read_text()).body if isinstance(n, ast.ClassDef))
        node = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "validate")
        ns = {"frappe": self.frappe, "_": lambda s: s}
        exec(compile(ast.Module(body=[node], type_ignores=[]), str(path), "exec"), ns)
        draft = SimpleNamespace(status="Open", is_new=lambda: True, pos_profile="Till", opened_by="cashier")
        guard = self.ns["_blocking_session_for_open"]
        with patch.dict(sys.modules, {"esafepos.api.session": SimpleNamespace(shift_scope=lambda: "Per register"),
                                      "esafepos.api.register": SimpleNamespace(_blocking_session_for_open=guard)}):
            self.frappe.db.get_value.return_value = None
            ns["validate"](draft)
            self.frappe.db.get_value.side_effect = [None, SimpleNamespace(name="OLD", status="Closing")]
            with self.assertRaises(ValueError):
                ns["validate"](draft)

    def test_item_and_opening_write_permissions_are_not_bypassed(self):
        self.opening.check_permission.side_effect = PermissionError
        with self.assertRaises(PermissionError):
            self.run_release()
        self.opening.db_set.assert_not_called()
        self.ns["_enqueue_consolidation"].assert_not_called()

    def test_queued_saved_closing_can_be_released_under_the_lock(self):
        self.doc.closing_status = "Queued"
        self.assertTrue(self.run_release()["released"])
        self.assertEqual(self.doc.closing_status, "Queued")
        self.ns["_enqueue_consolidation"].assert_called_once_with("REG-1")

    def test_repeated_release_is_idempotent(self):
        self.doc.get.side_effect = lambda key: 1 if key == "force_shift_released" else None
        self.assertTrue(self.run_release()["released"])
        self.opening.db_set.assert_not_called()
        self.doc.db_set.assert_not_called()
        self.ns["_enqueue_consolidation"].assert_not_called()

    def test_busy_worker_blocks_release(self):
        self.ns["_acquire_lock"].return_value = False
        with self.assertRaises(ValueError):
            self.run_release()
        self.opening.db_set.assert_not_called()
        self.ns["_release_lock"].assert_not_called()


if __name__ == "__main__":
    unittest.main()

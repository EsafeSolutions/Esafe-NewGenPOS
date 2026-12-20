"""Device API isolation, permissions and recovery; no live ERP writes."""
import importlib
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import Mock
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
fake = types.ModuleType("frappe")
fake._ = lambda value: value
fake.whitelist = lambda *args, **kwargs: lambda fn: fn
fake.PermissionError = PermissionError
fake.DuplicateEntryError = type("DuplicateEntryError", (Exception,), {})
fake.UniqueValidationError = type("UniqueValidationError", (Exception,), {})
fake.throw = lambda message, kind=ValueError: (_ for _ in ()).throw(kind(message))
fake.session = types.SimpleNamespace(user="cashier@example.com")
sys.modules["frappe"] = fake
permissions = types.ModuleType("esafepos.api.permissions")
permissions.assert_outlet = Mock()
sys.modules[permissions.__name__] = permissions
audit = types.ModuleType("esafepos.api.audit")
audit.SETTINGS_CHANGE = "Settings change"
audit.log = Mock()
sys.modules[audit.__name__] = audit
api = importlib.import_module("esafepos.api.device_settings")


class Doc(dict):
    def __getattr__(self, key):
        return self.get(key)

    def __setattr__(self, key, value):
        self[key] = value


class DeviceSettingsTests(unittest.TestCase):
    def setUp(self):
        self.token = str(uuid4())
        self.doc = Doc(name="device", label="Till computer", workstation_id=str(uuid4()),
                       print_workstation_id=str(uuid4()), device_key=api._key(self.token), recovery_hash=None,
                       settings=json.dumps({"Till A": {"display": {"defaultMode": "closed"}}, "Till B": {"display": {"screen": "B"}}}))
        self.doc.save = Mock()
        self.doc.reload = Mock()
        self.doc.insert = Mock()
        self.doc.check_permission = Mock()
        fake.session.user = "cashier@example.com"
        fake.has_permission = Mock(side_effect=lambda doctype, action: doctype == "POS Invoice")
        fake.db = Mock()
        fake.db.exists.return_value = True
        fake.db.get_value.return_value = "device"
        fake.get_doc = Mock(return_value=self.doc)
        permissions.assert_outlet.reset_mock(side_effect=True)
        audit.log.reset_mock()

    def manager(self):
        fake.has_permission.side_effect = None
        fake.has_permission.return_value = True

    def test_guest_and_no_pos_access_are_rejected(self):
        fake.session.user = "Guest"
        with self.assertRaises(PermissionError):
            api.load(self.token, "Till A")
        fake.session.user = "other"
        fake.has_permission.side_effect = None
        fake.has_permission.return_value = False
        with self.assertRaises(PermissionError):
            api.load(self.token, "Till A")
        fake.get_doc.assert_not_called()

    def test_outlet_is_checked_before_device_data_is_read(self):
        permissions.assert_outlet.side_effect = PermissionError("Wrong outlet")
        with self.assertRaises(PermissionError):
            api.load(self.token, "Till B")
        fake.get_doc.assert_not_called()

    def test_load_returns_only_selected_outlet(self):
        self.assertEqual(api.load(self.token, "Till A")["preferences"], {"display": {"defaultMode": "closed"}})

    def test_unknown_token_never_falls_back_to_another_device(self):
        fake.db.get_value.return_value = None
        with self.assertRaises(ValueError):
            api.load(self.token, "Till A")
        fake.get_doc.assert_not_called()

    def test_partial_save_preserves_other_outlets_and_preference_kinds(self):
        api.save(self.token, "Till A", "display", {"screen": "Customer monitor", "mode": "bank", "requestId": "temporary"})
        settings = json.loads(self.doc.settings)
        self.assertEqual(settings["Till A"], {"display": {"screen": "Customer monitor"}})
        self.assertEqual(settings["Till B"]["display"]["screen"], "B")
        self.assertTrue(fake.db.get_value.call_args.kwargs["for_update"])

    def test_cashier_cannot_save_printers_or_recover_or_generate_codes(self):
        for operation in (lambda: api.save(self.token, "Till A", "printers", {}),
                          lambda: api.recovery_code(self.token, "Computer"),
                          lambda: api.recover(self.token, str(uuid4()), "Till A")):
            with self.assertRaises(PermissionError):
                operation()
        self.doc.save.assert_not_called()

    def test_printer_save_checks_profile_write(self):
        self.manager()
        self.doc.check_permission.side_effect = PermissionError("Read only")
        with self.assertRaises(PermissionError):
            api.save(self.token, "Till A", "printers", {"receipt": "queue-id"})
        self.doc.save.assert_not_called()

    def test_settings_cannot_backup_jobs_grants_credentials_or_drawer_policy(self):
        self.manager()
        api.save(self.token, "Till A", "printers", {"receipt": "queue-id", "approved": True, "privateKey": "secret",
                 "print-grants": ["*"], "jobs": [{}], "drawer": {"enabled": True}})
        self.assertEqual(json.loads(self.doc.settings)["Till A"]["printers"], {"receipt": "queue-id"})

    def test_invalid_or_oversized_settings_are_rejected(self):
        for kind, value in (("jobs", {}), ("display", []), ("display", {"screen": "x" * 70000}),
                            ("display", {"interval": True}), ("display", {"adverts": [None]}),
                            ("printers", {"receipt": []}), ("printers", {"options": {"receipt": {"copies": 1000}}}),
                            ("printers", {"receiptLayout": {"80": {"paperWidth": 90, "calibrated": True}}})):
            with self.subTest(kind=kind, value=str(value)[:80]), self.assertRaises(ValueError):
                api._preferences(kind, value)

    def test_receipt_calibration_round_trips(self):
        value = {"receiptLayout": {"80": {"paperWidth": 80, "printableWidth": 76, "margins": {"left": 2, "right": 2}, "calibrated": True}}}
        self.assertTrue(api._preferences("printers", value)["receiptLayout"]["80"]["calibrated"])

    def test_legacy_unverified_dimensions_do_not_block_printer_backup(self):
        value = {"receipt": "queue", "receiptLayout": {"80": {"paperWidth": "broken", "printableWidth": 800}}}
        self.assertEqual(api._preferences("printers", value), {"receipt": "queue", "receiptLayout": {}})

    def test_concurrent_registration_uses_the_winning_workstation_ids(self):
        lookups = []
        def lookup(doctype, filters, fields="name", **kwargs):
            if isinstance(filters, dict) and "device_key" in filters:
                lookups.append(filters)
                return self.doc if len(lookups) == 3 else None
            return None
        fake.db.get_value.side_effect = lookup
        self.doc.insert.side_effect = fake.DuplicateEntryError()
        result = api.resolve(self.token, str(uuid4()), str(uuid4()))
        self.assertEqual(result["print_workstation"], self.doc.print_workstation_id)
        fake.db.rollback.assert_called_once_with(save_point="device_registration")

    def test_recovery_code_is_hashed_and_replaces_previous_code(self):
        self.manager()
        first = api.recovery_code(self.token, "Counter one")
        self.assertEqual(self.doc.recovery_hash, api._key(first["recovery_code"]))
        self.assertNotIn(first["recovery_code"], json.dumps({key: value for key, value in self.doc.items() if not isinstance(value, Mock)}))
        second = api.recovery_code(self.token, "Counter one")
        self.assertNotEqual(first["recovery_code"], second["recovery_code"])

    def test_recovery_rotates_token_consumes_code_and_preserves_workstations(self):
        self.manager()
        old_workstation = self.doc.workstation_id
        old_print_workstation = self.doc.print_workstation_id
        fresh = str(uuid4())
        fake.db.exists.side_effect = lambda doctype, filters=None: doctype == "DocType"
        result = api.recover(fresh, str(uuid4()), "Till A")
        self.assertEqual(self.doc.device_key, api._key(fresh))
        self.assertIsNone(self.doc.recovery_hash)
        self.assertEqual(result["workstation"], old_workstation)
        self.assertNotEqual(result["print_workstation"], old_print_workstation)
        self.assertNotIn("settings", result)
        audit.log.assert_called_once()

    def test_existing_device_keeps_ids_when_browser_ids_change(self):
        self.assertEqual(api.resolve(self.token, str(uuid4()), str(uuid4()))["workstation"], self.doc.workstation_id)
        self.doc.insert.assert_not_called()

    def test_new_device_token_is_stored_only_as_hash(self):
        fake.db.get_value.return_value = None
        api.resolve(self.token, str(uuid4()), str(uuid4()))
        values = fake.get_doc.call_args.args[0]
        self.assertEqual(values["device_key"], api._key(self.token))
        self.assertNotIn(self.token, json.dumps(values))

    def test_copied_workstation_ids_are_not_reused_for_a_new_device(self):
        def lookup(doctype, filters, fields="name", **kwargs):
            if isinstance(filters, dict) and ("workstation_id" in filters or "print_workstation_id" in filters):
                return "another-device"
            return None
        fake.db.get_value.side_effect = lookup
        api.resolve(self.token, self.doc.workstation_id, self.doc.print_workstation_id)
        values = fake.get_doc.call_args[0][0]
        self.assertNotEqual(values["workstation_id"], self.doc.workstation_id)
        self.assertNotEqual(values["print_workstation_id"], self.doc.print_workstation_id)

    def test_existing_duplicate_print_workstation_is_repaired(self):
        before = self.doc.print_workstation_id
        def lookup(doctype, filters, *args, **kwargs):
            if isinstance(filters, dict) and "print_workstation_id" in filters and "name" in filters:
                return "another-device"
            return "device"
        fake.db.get_value.side_effect = lookup
        result = api.resolve(self.token, self.doc.workstation_id, before)
        self.assertNotEqual(result["print_workstation"], before)
        self.doc.save.assert_called_once_with(ignore_permissions=True)

    def test_printing_rejects_another_devices_workstation_even_for_same_user(self):
        api.assert_print_workstation(self.token, self.doc.print_workstation_id)
        with self.assertRaises(PermissionError):
            api.assert_print_workstation(self.token, str(uuid4()))

    def test_same_user_and_outlet_keep_two_device_preferences_separate(self):
        self.manager()
        second_token = str(uuid4())
        second = Doc(name="second", label="Second computer", workstation_id=str(uuid4()),
                     print_workstation_id=str(uuid4()), recovery_hash=None, settings="{}")
        second.save = Mock()
        docs = {"device": self.doc, "second": second}
        fake.db.get_value.side_effect = lambda doctype, filters, *args, **kwargs: "second" if filters.get("device_key") == api._key(second_token) else "device"
        fake.get_doc.side_effect = lambda doctype, name: docs[name] if doctype == api.DOCTYPE else self.doc
        api.save(self.token, "Till A", "printers", {"receipt": "printer-A"})
        api.save(second_token, "Till A", "printers", {"receipt": "printer-B"})
        self.assertEqual(api.load(self.token, "Till A")["preferences"]["printers"]["receipt"], "printer-A")
        self.assertEqual(api.load(second_token, "Till A")["preferences"]["printers"]["receipt"], "printer-B")
        self.assertNotEqual(api.load(self.token, "Till A")["device_id"], api.load(second_token, "Till A")["device_id"])


class TerminalHealthTests(unittest.TestCase):
    setUp = DeviceSettingsTests.setUp
    def test_report_keeps_preferences_and_uses_authenticated_user(self):
        api.report_health(self.token, "Till A", {"version": "8.0.4", "queued": 3, "refused": 1, "printer": "connected", "user": "spoofed"})
        settings = json.loads(self.doc.settings)
        self.assertEqual(settings["Till A"]["display"]["defaultMode"], "closed")
        self.assertEqual(settings["_terminal_health"]["user"], fake.session.user)
        self.assertEqual(settings["_terminal_health"]["queued"], 3)
        self.assertTrue(settings["_terminal_health"]["seen_at"].endswith("+00:00"))

    def test_terminal_report_rejects_invalid_counts(self):
        for value in (-1, True, "3", 1000001):
            with self.assertRaises(Exception):
                api.report_health(self.token, "Till A", {"version": "8.0.4", "queued": value})
        self.doc.save.assert_not_called()

    def test_cashier_cannot_list_or_rename_terminals(self):
        with self.assertRaises(Exception):
            api.list_terminals("Till A")
        with self.assertRaises(Exception):
            api.rename_terminal("Till A", "device", "New name")
        self.doc.save.assert_not_called()

    def test_terminal_list_filters_outlets_and_secrets(self):
        fake.has_permission = Mock(return_value=True)
        fake.get_all = Mock(return_value=[
            Doc(name="one", label="First", settings=json.dumps({"Till A": {}, "_terminal_health": {"profile": "Till B", "user": "other"}})),
            Doc(name="two", label="Other outlet", settings=json.dumps({"Till B": {}}))])
        result = api.list_terminals("Till A")
        self.assertEqual(result["terminals"], [{"device_id": "one", "label": "First", "health": {}, "commands": []}])
        self.assertIsNone(result["next_start"])

    def test_rename_checks_outlet_and_does_not_change_identity(self):
        fake.has_permission = Mock(return_value=True)
        original = self.doc.device_key
        api.rename_terminal("Till A", "device", " Front counter ")
        self.assertEqual(self.doc.label, "Front counter")
        self.assertEqual(self.doc.device_key, original)
        with self.assertRaises(Exception):
            api.rename_terminal("Unrelated", "device", "Wrong outlet")


if __name__ == "__main__":
    unittest.main()

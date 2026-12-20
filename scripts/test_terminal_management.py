"""Remote administration boundaries using the existing isolated Frappe fixture."""
import json
import time
import unittest
import sys
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_device_settings as fixture
fake, permissions = fixture.fake, fixture.permissions
from esafepos.api import terminal_management as api


class TerminalManagementTests(unittest.TestCase):
    def setUp(self):
        fixture.DeviceSettingsTests.setUp(self)
        fake.session.user = "admin@example.com"
        fake.has_permission = Mock(return_value=True)
        permissions.can_use_outlet = Mock(return_value=True)
        settings = json.loads(self.doc.settings)
        settings["_terminal_health"] = {"profile": "Till A", "printers": [{"id": "approved", "approved": True}]}
        self.doc.settings = json.dumps(settings)

    def request(self, action="restart_pos", configuration=None, request_id=None):
        return api.request_command("Till A", "device", action, request_id or str(uuid4()), configuration)

    def test_command_is_idempotent_and_does_not_print(self):
        identity = str(uuid4())
        self.request(request_id=identity)
        self.request(request_id=identity)
        commands = json.loads(self.doc.settings)["_terminal_commands"]
        self.assertEqual(len(commands), 1)
        with self.assertRaises(Exception):
            self.request("lock_pos", request_id=identity)
        self.assertEqual(commands[0]["status"], "queued")

    def test_cashier_and_foreign_outlet_cannot_queue_commands(self):
        fake.has_permission = Mock(side_effect=lambda doctype, *args, **kwargs: doctype == "POS Invoice")
        with self.assertRaises(Exception):
            self.request()
        fake.has_permission = Mock(return_value=True)
        with self.assertRaises(Exception):
            api.request_command("Other outlet", "device", "restart_pos", str(uuid4()))

    def test_arbitrary_actions_and_unapproved_printers_refused(self):
        for action in ("shell", "reboot_windows", "remote_desktop"):
            with self.assertRaises(Exception):
                self.request(action)
        with self.assertRaises(Exception):
            self.request("configure_printers", {"receipt": "unapproved"})
        with self.assertRaises(Exception):
            self.request("configure_printers", {"drawer": {"enabled": True}})
        self.doc.save.assert_not_called()

    def test_claim_checks_admin_again_and_claims_once(self):
        identity = self.request()["command_id"]
        permissions.can_use_outlet.return_value = False
        self.assertIsNone(api.claim_command(self.token, "Till A", identity)["command"])
        permissions.can_use_outlet.return_value = True
        command = api.claim_command(self.token, "Till A", identity)["command"]
        self.assertIsNotNone(command["claim_id"])
        self.assertIsNone(api.claim_command(self.token, "Till A", identity)["command"])
        with self.assertRaises(Exception):
            api.acknowledge_command(self.token, "Till A", identity, "wrong-claim", "completed")
        api.acknowledge_command(self.token, "Till A", identity, command["claim_id"], "completed", "Reload requested")
        api.acknowledge_command(self.token, "Till A", identity, command["claim_id"], "completed", "Ignored duplicate")
        self.assertEqual(json.loads(self.doc.settings)["_terminal_commands"][0]["result"], "Reload requested")

    def test_expired_and_cancelled_commands_cannot_execute(self):
        identity = self.request()["command_id"]
        settings = json.loads(self.doc.settings)
        settings["_terminal_commands"][0]["expires_at"] = time.time() - 1
        self.doc.settings = json.dumps(settings)
        self.assertIsNone(api.claim_command(self.token, "Till A", identity)["command"])
        second = self.request("sync_sales")["command_id"]
        api.cancel_command("Till A", "device", second)
        self.assertIsNone(api.claim_command(self.token, "Till A", second)["command"])

    def test_printer_ack_merges_preferences_and_clears_old_calibration(self):
        settings = json.loads(self.doc.settings)
        settings["Till A"]["printers"] = {"receipt": "old", "document": "office", "receiptLayout": {"80": {}}, "options": {"receipt": {"color": False}}}
        self.doc.settings = json.dumps(settings)
        identity = self.request("configure_printers", {"receipt": "approved", "options": {"receipt": {"orientation": "portrait"}}})["command_id"]
        command = api.claim_command(self.token, "Till A", identity)["command"]
        api.acknowledge_command(self.token, "Till A", identity, command["claim_id"], "completed")
        printers = json.loads(self.doc.settings)["Till A"]["printers"]
        self.assertEqual(printers["receipt"], "approved")
        self.assertEqual(printers["document"], "office")
        self.assertFalse(printers["options"]["receipt"]["color"])
        self.assertNotIn("receiptLayout", printers)

    def test_history_does_not_expose_claims_or_configuration(self):
        identity = self.request()["command_id"]
        api.claim_command(self.token, "Till A", identity)
        history = api.command_history(json.loads(self.doc.settings), "Till A")
        self.assertNotIn("claim_id", history[0])
        self.assertNotIn("configuration", history[0])
        self.assertEqual(api.command_history(json.loads(self.doc.settings), "Other outlet"), [])

    def test_server_metrics_require_administrator(self):
        fake.has_permission = Mock(side_effect=lambda doctype, *args, **kwargs: doctype == "POS Invoice")
        with self.assertRaises(Exception):
            api.server_status("Till A")
        fake.has_permission = Mock(return_value=True)
        fake.conf = {"db_type": "mariadb"}
        fake.db.sql = Mock(side_effect=[[(1,)], [(123456,)]])
        metrics = api.server_status("Till A")
        self.assertTrue(metrics["available"])
        self.assertEqual(metrics["database_bytes"], 123456)
        self.assertIsNone(metrics["cloud_quota"])


if __name__ == "__main__":
    unittest.main()

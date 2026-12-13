"""Unit tests for server/router.py covering TC-03, TC-04, TC-05, and RBAC rules."""

from __future__ import annotations

import copy
import unittest

from common.validation import ErrorCode
from server.router import ActiveClientsSnapshot, RoutingResult, route_message


class TestRouter(unittest.TestCase):
    def setUp(self) -> None:
        self.snapshot: ActiveClientsSnapshot = {
            "c-admin": {"sender_name": "admin", "role": "administrator"},
            "c-mgr1": {"sender_name": "manager1", "role": "manager"},
            "c-mgr2": {"sender_name": "manager2", "role": "manager"},
            "c-view": {"sender_name": "viewer1", "role": "viewer"},
        }

    def test_tc03_broadcast_delivers_once_to_all_others_and_overrides_sender(self) -> None:
        msg = {
            "type": "message",
            "sender_id": "spoofed-id",
            "sender_name": "spoofed-name",
            "recipient_id": None,
            "message": "Merhaba ekip",
        }
        snapshot_before = copy.deepcopy(self.snapshot)
        msg_before = copy.deepcopy(msg)

        result = route_message("c-mgr1", msg, self.snapshot)

        self.assertIsInstance(result, RoutingResult)
        self.assertIsNone(result.error_for_sender)
        self.assertEqual(self.snapshot, snapshot_before)
        self.assertEqual(msg, msg_before)

        target_ids = [cid for cid, _ in result.deliveries]
        self.assertEqual(target_ids, ["c-admin", "c-mgr2", "c-view"])
        self.assertEqual(len(target_ids), len(set(target_ids)))

        for _, payload in result.deliveries:
            self.assertEqual(payload["type"], "message")
            self.assertEqual(payload["sender_id"], "c-mgr1")
            self.assertEqual(payload["sender_name"], "manager1")
            self.assertIsNone(payload["recipient_id"])
            self.assertEqual(payload["message"], "Merhaba ekip")
            self.assertTrue(payload["timestamp"])

    def test_broadcast_single_client_returns_empty_deliveries(self) -> None:
        solo_snapshot: ActiveClientsSnapshot = {
            "c-admin": {"sender_name": "admin", "role": "administrator"},
        }
        msg = {"type": "message", "recipient_id": None, "message": "Yalnizim"}

        result = route_message("c-admin", msg, solo_snapshot)

        self.assertEqual(result.deliveries, [])
        self.assertIsNone(result.error_for_sender)

    def test_tc04_unicast_delivers_only_to_target_client(self) -> None:
        msg = {
            "type": "message",
            "recipient_id": "c-mgr2",
            "message": "Ozel mesaj",
            "timestamp": "2026-12-12T14:00:00Z",
        }

        result = route_message("c-admin", msg, self.snapshot)

        self.assertIsNone(result.error_for_sender)
        self.assertEqual(len(result.deliveries), 1)
        target_id, payload = result.deliveries[0]
        self.assertEqual(target_id, "c-mgr2")
        self.assertEqual(payload["sender_id"], "c-admin")
        self.assertEqual(payload["sender_name"], "admin")
        self.assertEqual(payload["recipient_id"], "c-mgr2")
        self.assertEqual(payload["message"], "Ozel mesaj")
        self.assertEqual(payload["timestamp"], "2026-12-12T14:00:00Z")

    def test_tc05_offline_or_empty_recipient_returns_invalid_recipient_not_broadcast(self) -> None:
        for bad_recipient in ("c-offline", "", "   "):
            with self.subTest(recipient_id=bad_recipient):
                msg = {"type": "message", "recipient_id": bad_recipient, "message": "Selam"}
                result = route_message("c-admin", msg, self.snapshot)

                self.assertEqual(result.deliveries, [])
                self.assertIsNotNone(result.error_for_sender)
                assert result.error_for_sender is not None
                self.assertEqual(result.error_for_sender["code"], ErrorCode.INVALID_RECIPIENT)

    def test_unicast_to_self_returns_invalid_recipient(self) -> None:
        msg = {"type": "message", "recipient_id": "c-mgr1", "message": "Kendime"}
        result = route_message("c-mgr1", msg, self.snapshot)

        self.assertEqual(result.deliveries, [])
        self.assertIsNotNone(result.error_for_sender)
        assert result.error_for_sender is not None
        self.assertEqual(result.error_for_sender["code"], ErrorCode.INVALID_RECIPIENT)

    def test_unregistered_sender_returns_not_registered(self) -> None:
        msg = {"type": "message", "recipient_id": None, "message": "Kayitsiz"}
        result = route_message("c-unknown", msg, self.snapshot)

        self.assertEqual(result.deliveries, [])
        self.assertIsNotNone(result.error_for_sender)
        assert result.error_for_sender is not None
        self.assertEqual(result.error_for_sender["code"], ErrorCode.NOT_REGISTERED)

    def test_viewer_cannot_send_message_even_with_invalid_recipient(self) -> None:
        msg = {"type": "message", "recipient_id": "c-offline", "message": "Okuyucu mesaj"}
        result = route_message("c-view", msg, self.snapshot)

        self.assertEqual(result.deliveries, [])
        self.assertIsNotNone(result.error_for_sender)
        assert result.error_for_sender is not None
        self.assertEqual(result.error_for_sender["code"], ErrorCode.FORBIDDEN)

    def test_missing_recipient_id_key_returns_invalid_payload(self) -> None:
        msg = {"type": "message", "message": "Eksik recipient_id"}
        result = route_message("c-admin", msg, self.snapshot)

        self.assertEqual(result.deliveries, [])
        self.assertIsNotNone(result.error_for_sender)
        assert result.error_for_sender is not None
        self.assertEqual(result.error_for_sender["code"], ErrorCode.INVALID_PAYLOAD)


if __name__ == "__main__":
    unittest.main()


import queue
import unittest
from unittest.mock import patch

from client.network import ClientNetwork
from common.protocol import ProtocolError

class TestClientNetwork(unittest.TestCase):

    def test_initialization(self):
        network = ClientNetwork()

        self.assertIsNotNone(network.event_queue)
        self.assertIsNone(network.socket)
        self.assertIsNone(network.client_id)

    def test_connection_failure(self):
        events = queue.Queue()
        network = ClientNetwork(event_queue=events)

        with patch(
            "client.network.socket.create_connection",
            side_effect=ConnectionRefusedError("Connection refused"),
        ):
            result = network.connect("testuser", "testpassword")

        self.assertFalse(result)

        received_events = []
        while not events.empty():
            received_events.append(events.get())

        event_types = [event["type"] for event in received_events]

        self.assertIn("status", event_types)
        self.assertIn("local_error", event_types)

        states = [
            event.get("state")
            for event in received_events
            if event["type"] == "status"
        ]

        self.assertIn("connecting", states)
        self.assertIn("disconnected", states)

    def test_disconnect_without_connection(self):
        network = ClientNetwork()
        network.disconnect()

        self.assertIsNone(network.socket)

    def test_invalid_join_does_not_open_socket(self):
        network = ClientNetwork()

        with patch(
            "client.network.socket.create_connection"
        ) as mock_connect:
            result = network.connect("", "testpassword")

        self.assertFalse(result)
        mock_connect.assert_not_called()

    def test_send_kick(self):
        network = ClientNetwork()
        network.socket = object()
        network.client_id = "admin-1"

        with patch.object(network, "_send_payload") as mock_send:
            result = network.send_kick("user-2", "Test reason")

        self.assertTrue(result)

        payload = mock_send.call_args.args[0]

        self.assertEqual(payload["type"], "kick")
        self.assertEqual(payload["target_id"], "user-2")
        self.assertEqual(payload["reason"], "Test reason")

    def test_disconnect_clears_client_identity(self):
        network = ClientNetwork()
        network.client_id = "client-123"
        network.role = "admin"

        network.disconnect()

        self.assertIsNone(network.client_id)
        self.assertIsNone(network.role)
    def test_reconnect(self):
        network = ClientNetwork()

        with patch.object(network, "disconnect") as mock_disconnect:
            with patch.object(
                network, "connect", return_value=True
            ) as mock_connect:

                result = network.reconnect(
                    "testuser",
                    "testpassword",
                )

        self.assertTrue(result)
        mock_disconnect.assert_called_once()
        mock_connect.assert_called_once_with(
            username="testuser",
            password="testpassword",
            host=None,
            port=None,
        )
    def test_send_chat_protocol_error_keeps_connection(self):
        network = ClientNetwork()
        network.socket = object()
        network.client_id = "client-123"

        with patch(
            "client.network.build_chat_message",
            side_effect=ProtocolError(
                "INVALID_MESSAGE", "Invalid message"
            ),
        ):
            with patch.object(network, "disconnect") as mock_disconnect:
                result = network.send_chat_message("Hello")

        self.assertFalse(result)
        mock_disconnect.assert_not_called()

if __name__ == "__main__":
    unittest.main()


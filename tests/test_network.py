
import queue
import unittest
from unittest.mock import patch

from client.network import ClientNetwork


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


if __name__ == "__main__":
    unittest.main()



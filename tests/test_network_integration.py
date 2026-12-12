import json
import queue
import socketserver
import threading
import unittest
from datetime import datetime, timezone

from client.network import ClientNetwork
from common.protocol import encode_message


class TestTCPHandler(socketserver.BaseRequestHandler):
    def handle(self):
        with self.request.makefile("rb") as stream:
            join = json.loads(stream.readline())
            self.server.received.put(join)

            welcome = {
                "type": "welcome",
                "client_id": "test-client-1",
                "sender_name": "testuser",
                "role": "viewer",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            self.request.sendall(encode_message(welcome))

            chat = json.loads(stream.readline())
            self.server.received.put(chat)

            disconnect = json.loads(stream.readline())
            self.server.received.put(disconnect)


class TestNetworkIntegration(unittest.TestCase):
    def test_real_tcp_connection_and_messages(self):
        server = socketserver.ThreadingTCPServer(
            ("127.0.0.1", 0), TestTCPHandler
        )
        server.received = queue.Queue()

        server_thread = threading.Thread(
            target=server.serve_forever, daemon=True
        )
        server_thread.start()

        events = queue.Queue()
        network = ClientNetwork(
            host="127.0.0.1",
            port=server.server_address[1],
            event_queue=events,
        )

        try:
            self.assertTrue(
                network.connect("testuser", "testpassword")
            )

            welcome_received = False
            while not welcome_received:
                event = events.get(timeout=3)
                if event.get("type") == "welcome":
                    welcome_received = True

            self.assertEqual(network.client_id, "test-client-1")
            self.assertTrue(network.send_chat_message("Merhaba"))

            network.disconnect()

            join = server.received.get(timeout=3)
            chat = server.received.get(timeout=3)
            disconnect = server.received.get(timeout=3)

            self.assertEqual(join["type"], "join")
            self.assertEqual(chat["type"], "message")
            self.assertEqual(chat["message"], "Merhaba")
            self.assertEqual(disconnect["type"], "disconnect")

        finally:
            network.disconnect()
            server.shutdown()
            server.server_close()
            server_thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()

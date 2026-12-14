import time
import unittest

from common.protocol import build_join
from server.server import ChatServer
from tests.test_functional import Peer


class TestTC08ResourceCleanup(unittest.TestCase):

    def test_ten_disconnects_release_workers_and_sockets(self):
        server = ChatServer(host="127.0.0.1", port=0)
        server.start()
        self.addCleanup(server.stop)

        admin = Peer(server.address[1])
        self.addCleanup(admin.sock.close)
        admin.send(build_join("admin", "admin123"))

        welcome = admin.wait("welcome")
        self.assertIsNotNone(welcome)
        admin_id = welcome["client_id"]
        self.assertIsNotNone(admin.wait("user_list"))

        for cycle in range(10):
            peer = Peer(server.address[1])
            try:
                peer.send(build_join("manager1", "manager123"))
                welcome = peer.wait("welcome")
                self.assertIsNotNone(welcome)
                client_id = welcome["client_id"]
                self.assertIsNotNone(peer.wait("user_list"))

                with server._lock:
                    matches = [
                        (client, worker)
                        for client, worker in server._workers.items()
                        if client.client_id == client_id
                    ]

                self.assertEqual(len(matches), 1)
                client, worker = matches[0]
            finally:
                peer.sock.close()

            deadline = time.monotonic() + 5
            clean = False

            while time.monotonic() < deadline:
                with server._lock:
                    clean = (
                        set(server._active) == {admin_id}
                        and len(server._workers) == 1
                        and all(
                            item.client_id == admin_id
                            for item in server._workers
                        )
                    )

                if clean:
                    break
                time.sleep(0.02)

            self.assertTrue(
                clean,
                f"Cycle {cycle + 1}: stale client or worker detected"
            )

            worker.join(timeout=2)
            self.assertFalse(worker.is_alive())
            self.assertTrue(client.closed.is_set())
            self.assertEqual(client.sock.fileno(), -1)

        print("TC-08: all 10 cycles released client workers and sockets")

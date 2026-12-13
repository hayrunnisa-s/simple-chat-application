"""Member 3 — exercise the TCP server on a fresh loopback port per test."""

import socket
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from common.protocol import (
    build_chat_message,
    build_disconnect,
    build_join,
    build_kick,
    decode_line,
    encode_message,
)
from config import MAX_LINE_BYTES
from server.server import ChatServer


class Peer:
    """Read one newline-delimited response at a time, even on a combined recv."""

    def __init__(self, address):
        self.sock = socket.create_connection(address, timeout=3)
        self.reader = self.sock.makefile("rb")
        self.client_id = None

    def send(self, payload):
        self.sock.sendall(encode_message(payload))

    def close(self):
        self.reader.close()
        self.sock.close()


class TestChatServer(unittest.TestCase):
    def setUp(self):
        self.server = ChatServer(host="127.0.0.1", port=0)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.active = {}

    def connect(self):
        peer = Peer(self.server.address)
        self.addCleanup(peer.close)
        return peer

    def receive(self, peer, kind, **expected):
        line = peer.reader.readline(MAX_LINE_BYTES + 1)
        self.assertTrue(line.endswith(b"\n"), f"Expected a complete {kind} frame")
        event = decode_line(line)
        self.assertEqual(event["type"], kind)
        for key, value in expected.items():
            self.assertEqual(event[key], value, key)
        return event

    def check_users(self, peer):
        users = self.receive(peer, "user_list")["users"]
        self.assertCountEqual(users, list(self.active.values()))

    def login(self, account="admin", peer=None):
        peer = peer or self.connect()
        password, role = {
            "admin": ("admin123", "administrator"),
            "manager1": ("manager123", "manager"),
            "viewer1": ("viewer123", "viewer"),
        }[account]
        peer.send(build_join(account, password))
        welcome = self.receive(peer, "welcome", sender_name=account, role=role)
        peer.client_id = welcome["client_id"]
        self.assertNotIn(peer.client_id, self.active)
        self.active[peer.client_id] = {
            "client_id": peer.client_id, "sender_name": account, "role": role
        }
        self.check_users(peer)
        self.receive(peer, "system", event="joined", client_id=peer.client_id)
        return peer

    def observe_join(self, observer, new_peer):
        self.check_users(observer)
        self.receive(observer, "system", event="joined", client_id=new_peer.client_id)

    def observe_leave(self, observer, departed):
        events = [decode_line(observer.reader.readline(MAX_LINE_BYTES + 1)) for _ in range(2)]
        self.assertCountEqual([event["type"] for event in events], ["system", "user_list"])
        for event in events:
            if event["type"] == "system":
                self.assertEqual(event["event"], "left")
                self.assertEqual(event["client_id"], departed.client_id)
            else:
                self.assertCountEqual(event["users"], list(self.active.values()))

    def test_registration_and_duplicate_join(self):
        peer = self.connect()
        for request in (build_chat_message("Too early"), build_kick("client-2")):
            peer.send(request)
            self.receive(peer, "error", code="NOT_REGISTERED")
        self.assertEqual(self.server.snapshot(), {})
        self.login("manager1", peer)
        peer.send(build_join("admin", "admin123"))
        self.receive(peer, "error", code="INVALID_PAYLOAD")
        self.assertEqual(self.server.snapshot(), {
            peer.client_id: {"sender_name": "manager1", "role": "manager"}
        })
        peer.send(build_kick("client-2"))
        self.receive(peer, "error", code="FORBIDDEN")

    def test_auth_failure_closes_without_registration(self):
        for account in ("admin", "unknown"):
            with self.subTest(account=account):
                peer = self.connect()
                peer.send(build_join(account, "incorrect"))
                self.receive(peer, "error", code="AUTH_FAILED")
                self.assertEqual(peer.reader.read(1), b"")
                self.assertEqual(self.server.snapshot(), {})

    def test_invalid_password_format_allows_retry_but_invalid_name_closes(self):
        peer = self.connect()
        peer.sock.sendall(b'{"type":"join","sender_name":"admin","password":""}\n')
        self.receive(peer, "error", code="INVALID_PAYLOAD")
        peer.sock.sendall(b'{"type":"join","sender_name":" ","password":"abc"}\n')
        self.receive(peer, "error", code="INVALID_USERNAME")
        self.assertEqual(peer.reader.read(1), b"")

    def test_client_cannot_assign_its_own_role(self):
        peer = self.connect()
        # Bypass the client builder so the untrusted role reaches the server.
        peer.sock.sendall(
            b'{"type":"join","sender_name":"viewer1","password":"viewer123",'
            b'"role":"administrator"}\n'
        )
        self.receive(peer, "welcome", role="viewer")

    def test_recoverable_errors_then_valid_join_in_same_write(self):
        peer = self.connect()
        peer.sock.sendall(b'{broken\n\xff\n' + encode_message(build_join("admin", "admin123")))
        self.receive(peer, "error", code="MALFORMED_JSON")
        self.receive(peer, "error", code="INVALID_ENCODING")
        self.receive(peer, "welcome", role="administrator")

    def test_oversized_unterminated_frame_closes_connection(self):
        peer = self.connect()
        peer.sock.sendall(b"x" * MAX_LINE_BYTES)
        self.receive(peer, "error", code="FRAME_TOO_LARGE")
        self.assertEqual(peer.reader.read(1), b"")

    def test_delivery_identity_and_recipient_isolation(self):
        sender = self.login("manager1")
        receiver = self.login("viewer1")
        self.observe_join(sender, receiver)
        other = self.login()
        for peer in (sender, receiver):
            self.observe_join(peer, other)

        sender.sock.sendall(b'{"type":"message","message":"missing recipient"}\n')
        self.receive(sender, "error", code="INVALID_PAYLOAD")
        sender.send(build_chat_message("private", recipient_id=receiver.client_id,
                                       sender_name="admin", sender_id=other.client_id,
                                       message_id="m1"))
        self.receive(receiver, "message", message="private", sender_id=sender.client_id,
                     sender_name="manager1", recipient_id=receiver.client_id, message_id="m1")

        # FIFO markers reveal unintended deliveries without waiting for silence.
        sender.send(build_chat_message("Herkese merhaba", recipient_id=None))
        for peer in (receiver, other):
            self.receive(peer, "message", message="Herkese merhaba", recipient_id=None)
        sender.send(build_chat_message("self", recipient_id=sender.client_id))
        self.receive(sender, "error", code="INVALID_RECIPIENT")

    def test_viewer_cannot_send_or_kick_but_can_still_receive(self):
        admin = self.login()
        viewer = self.login("viewer1")
        self.observe_join(admin, viewer)
        for request in (build_chat_message("blocked"), build_kick(admin.client_id)):
            viewer.send(request)
            self.receive(viewer, "error", code="FORBIDDEN")
        admin.send(build_chat_message("still connected"))
        self.receive(viewer, "message", message="still connected")
        admin.send(build_kick(admin.client_id))
        self.receive(admin, "error", code="INVALID_RECIPIENT")

    def test_admin_kick_removes_only_target_once(self):
        admin = self.login()
        target = self.login("viewer1")
        self.observe_join(admin, target)
        observer = self.login("manager1")
        for peer in (admin, target):
            self.observe_join(peer, observer)
        admin.send(build_kick(target.client_id))
        self.receive(target, "system", event="kicked", client_id=target.client_id)
        self.assertEqual(target.reader.read(1), b"")
        del self.active[target.client_id]
        for peer in (admin, observer):
            self.observe_leave(peer, target)
        admin.send(build_kick(target.client_id))
        self.receive(admin, "error", code="INVALID_RECIPIENT")
        admin.send(build_chat_message("after kick"))
        self.receive(observer, "message", message="after kick")

    def test_eof_reconnect_and_graceful_disconnect(self):
        observer = self.login()
        first = self.login("manager1")
        self.observe_join(observer, first)
        first.close()  # EOF without a disconnect frame
        del self.active[first.client_id]
        self.observe_leave(observer, first)
        second = self.login("manager1")
        self.assertNotEqual(first.client_id, second.client_id)
        self.observe_join(observer, second)
        second.send(build_disconnect())
        self.assertEqual(second.reader.read(1), b"")
        del self.active[second.client_id]
        self.observe_leave(observer, second)
        self.assertEqual(set(self.server.snapshot()), {observer.client_id})

    def test_shutdown_closes_authenticated_and_pending_sockets(self):
        active = self.login()
        pending = self.connect()
        pending.send(build_chat_message("not joined"))
        self.receive(pending, "error", code="NOT_REGISTERED")
        self.server.stop()
        self.server.stop()
        self.assertEqual(self.server.snapshot(), {})
        for peer in (active, pending):
            line = peer.reader.readline(MAX_LINE_BYTES + 1)
            if line:
                event = decode_line(line)
                self.assertEqual((event["type"], event["event"]), ("system", "server_shutdown"))
                self.assertEqual(peer.reader.read(1), b"")

    def test_one_failed_send_does_not_interrupt_broadcast(self):
        sender = self.login()
        broken = self.login("viewer1")
        self.observe_join(sender, broken)
        healthy = self.login("manager1")
        for peer in (sender, broken):
            self.observe_join(peer, healthy)

        # Inject one deterministic send error instead of racing a TCP reset.
        with self.server._lock:
            failed_socket = self.server._active[broken.client_id].sock
        sendall = socket.socket.sendall

        def fail_one(sock, data, *args):
            if sock is failed_socket:
                raise BrokenPipeError("simulated failed recipient")
            return sendall(sock, data, *args)

        with patch.object(socket.socket, "sendall", fail_one):
            sender.send(build_chat_message("continue"))
            self.assertEqual(broken.reader.read(1), b"")
            del self.active[broken.client_id]
            self.observe_leave(sender, broken)
            # The publisher and the chat handler may acquire send_lock in either order.
            events = [decode_line(healthy.reader.readline(MAX_LINE_BYTES + 1))
                      for _ in range(3)]
        self.assertCountEqual([m["type"] for m in events], ["message", "system", "user_list"])
        self.assertEqual(next(m for m in events if m["type"] == "message")["message"], "continue")
        self.assertEqual(set(self.server.snapshot()), set(self.active))

    def test_concurrent_joins_preserve_handshake_and_final_list(self):
        peers = [self.connect() for _ in range(6)]
        barrier = threading.Barrier(len(peers), timeout=3)

        def sign_in(peer):
            barrier.wait()
            peer.send(build_join("manager1", "manager123"))
            welcome = self.receive(peer, "welcome")
            users = self.receive(peer, "user_list")["users"]
            self.receive(peer, "system", event="joined", client_id=welcome["client_id"])
            for count in range(len(users) + 1, len(peers) + 1):
                users = self.receive(peer, "user_list")["users"]
                self.assertEqual(len(users), count)
                self.receive(peer, "system", event="joined")
            return welcome["client_id"], {u["client_id"] for u in users}

        with ThreadPoolExecutor(max_workers=len(peers)) as pool:
            results = list(pool.map(sign_in, peers))
        ids = {client_id for client_id, _ in results}
        self.assertEqual(len(ids), len(peers))
        for _, final_list in results:
            self.assertEqual(final_list, ids)


if __name__ == "__main__":
    unittest.main()

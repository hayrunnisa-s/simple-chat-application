"""Member 7 - functional tests against a real server process (Issue #9).

Scenario ids FUNC-xx are provisional until the team fixes the TC numbering.
"""
import socket
import subprocess
import sys
import threading
import time
import unittest
import platform
from datetime import datetime
from pathlib import Path

from common.protocol import (
    build_chat_message,
    build_join,
    build_kick,
    decode_line,
    encode_message,
)
from config import MAX_LINE_BYTES

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs" / "test-evidence"
OBSERVED = []
ACCOUNTS = {
    "admin": "admin123",
    "manager1": "manager123",
    "manager2": "manager123",
    "viewer1": "viewer123",
}


class Peer:
    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=3)
        self.buf = b""
        self.eof = False
        self.client_id = self.name = self.role = None

    def send(self, payload):
        self.sock.sendall(encode_message(payload))

    def _pump(self, timeout):
        if self.eof:
            return
        self.sock.settimeout(max(timeout, 0.01))
        try:
            data = self.sock.recv(4096)
        except socket.timeout:
            return
        except OSError:
            self.eof = True
            return
        if data:
            self.buf += data
        else:
            self.eof = True

    def get(self, timeout=2.0):
        end = time.monotonic() + timeout
        while b"\n" not in self.buf:
            left = end - time.monotonic()
            if left <= 0 or self.eof:
                return None
            self._pump(left)
        line, self.buf = self.buf.split(b"\n", 1)
        return decode_line(line + b"\n")

    def wait(self, kind, timeout=3.0, **match):
        end = time.monotonic() + timeout
        while True:
            left = end - time.monotonic()
            if left <= 0:
                return None
            event = self.get(left)
            if event is None:
                return None
            if event.get("type") == kind and all(event.get(k) == v for k, v in match.items()):
                return event

    def drain(self, quiet=0.4):
        events = []
        while True:
            event = self.get(quiet)
            if event is None:
                return events
            events.append(event)

    def closed(self, timeout=3.0):
        end = time.monotonic() + timeout
        while not self.eof and end - time.monotonic() > 0:
            self.buf = b""
            self._pump(end - time.monotonic())
        return self.eof


class FunctionalBase(unittest.TestCase):
    def setUp(self):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        code = (
            "from server.server import ChatServer; "
            f"ChatServer(host='127.0.0.1', port={self.port}).serve_forever()"
        )
        self.proc = subprocess.Popen(
            [sys.executable, "-c", code], cwd=str(ROOT),
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self.peers = []
        for _ in range(50):
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        else:
            self.fail("server process did not start")
        self.addCleanup(self._cleanup)

    def _cleanup(self):
        for peer in self.peers:
            try:
                peer.sock.close()
            except OSError:
                pass
        self.proc.kill()
        self.proc.wait(timeout=5)

    def note(self, text):
        OBSERVED.append((self.id().split(".")[-1], text))

    def raw(self):
        peer = Peer(self.port)
        self.peers.append(peer)
        return peer

    def login(self, account):
        peer = self.raw()
        peer.send(build_join(account, ACCOUNTS[account]))
        welcome = peer.wait("welcome")
        self.assertIsNotNone(welcome, f"no welcome for {account}")
        peer.client_id = welcome["client_id"]
        peer.name = welcome["sender_name"]
        peer.role = welcome["role"]
        return peer

    def settle(self):
        for peer in self.peers:
            peer.drain(0.3)

    def message_text(self, peer):
        event = peer.wait("message")
        self.assertIsNotNone(event, "expected a message event")
        return event["message"]


class TestFunctional(FunctionalBase):
    def test_func01_login_roles(self):
        """FUNC-01 valid login for administrator, manager, viewer"""
        for account, role in (("admin", "administrator"), ("manager1", "manager"), ("viewer1", "viewer")):
            peer = self.login(account)
            self.assertEqual(peer.role, role)
            self.note(f"{account} -> welcome role={peer.role} client_id={peer.client_id}")

    def test_func02_auth_failed(self):
        """FUNC-02 wrong password / unknown user -> AUTH_FAILED and close"""
        for name, password in (("admin", "wrong-password"), ("nobody", "whatever1")):
            peer = self.raw()
            peer.send(build_join(name, password))
            error = peer.wait("error")
            self.assertIsNotNone(error)
            self.assertEqual(error["code"], "AUTH_FAILED")
            self.assertTrue(peer.closed(), "server must close the connection")
            self.note(f"{name}: error AUTH_FAILED, connection closed by server")

    def test_func03_broadcast(self):
        """FUNC-03 broadcast reaches all others, not the sender"""
        admin, manager, viewer = self.login("admin"), self.login("manager1"), self.login("viewer1")
        self.settle()
        manager.send(build_chat_message("hello all"))
        for peer in (admin, viewer):
            event = peer.wait("message")
            self.assertEqual(event["message"], "hello all")
            self.assertEqual(event["sender_name"], "manager1")
        echoed = [e for e in manager.drain(0.8) if e["type"] == "message"]
        self.assertEqual(echoed, [])
        self.note("admin and viewer1 received 'hello all' from manager1; sender received 0 copies")

    def test_func04_unicast_isolation(self):
        """FUNC-04 unicast reaches only the selected recipient"""
        admin, manager, viewer = self.login("admin"), self.login("manager1"), self.login("viewer1")
        self.settle()
        manager.send(build_chat_message("private", recipient_id=viewer.client_id))
        manager.send(build_chat_message("marker"))
        self.assertEqual(self.message_text(viewer), "private")
        self.assertEqual(self.message_text(viewer), "marker")
        self.assertEqual(self.message_text(admin), "marker")
        self.note("viewer1 got 'private' then 'marker'; admin got only 'marker'")

    def test_func05_invalid_recipient_no_broadcast(self):
        """FUNC-05 unknown / self unicast -> INVALID_RECIPIENT, no broadcast fallback"""
        admin, manager = self.login("admin"), self.login("manager1")
        self.settle()
        for target in ("client-999", manager.client_id):
            manager.send(build_chat_message("nobody", recipient_id=target))
            error = manager.wait("error")
            self.assertIsNotNone(error)
            self.assertEqual(error["code"], "INVALID_RECIPIENT")
        manager.send(build_chat_message("marker"))
        self.assertEqual(self.message_text(admin), "marker")
        self.note("unknown and self recipients -> INVALID_RECIPIENT; admin received only 'marker'")

    def test_func06_viewer_read_only(self):
        """FUNC-06 viewer cannot send (FORBIDDEN) but still receives"""
        admin, viewer = self.login("admin"), self.login("viewer1")
        self.settle()
        viewer.send(build_chat_message("let me talk"))
        error = viewer.wait("error")
        self.assertEqual(error["code"], "FORBIDDEN")
        admin.send(build_chat_message("announcement"))
        self.assertEqual(self.message_text(viewer), "announcement")
        self.note("viewer1 send -> FORBIDDEN; viewer1 still received admin broadcast")

    def test_func07_manager_cannot_kick(self):
        """FUNC-07 manager kick -> FORBIDDEN, target stays connected"""
        manager, viewer = self.login("manager1"), self.login("viewer1")
        self.settle()
        manager.send(build_kick(viewer.client_id))
        self.assertEqual(manager.wait("error")["code"], "FORBIDDEN")
        self.assertFalse(viewer.closed(0.8), "target must stay connected")
        self.note("manager1 kick -> FORBIDDEN; viewer1 still connected")

    def test_func08_admin_kick(self):
        """FUNC-08 admin kick removes only the target"""
        admin, manager, viewer = self.login("admin"), self.login("manager1"), self.login("viewer1")
        self.settle()
        admin.send(build_kick(viewer.client_id))
        self.assertTrue(viewer.closed(3), "kicked client must be disconnected")
        left = manager.wait("system", event="left", client_id=viewer.client_id)
        self.assertIsNotNone(left)
        self.assertFalse(manager.closed(0.5))
        self.note("viewer1 kicked and disconnected; manager1 saw 'left' and stayed connected")

    def test_func09_client_drops_during_broadcast(self):
        """FUNC-09 abrupt client disconnect, others keep communicating"""
        admin, manager, viewer = self.login("admin"), self.login("manager1"), self.login("viewer1")
        self.settle()
        viewer.sock.close()
        for peer in (admin, manager):
            self.assertIsNotNone(peer.wait("system", event="left", client_id=viewer.client_id))
        admin.send(build_chat_message("still here"))
        self.assertEqual(self.message_text(manager), "still here")
        self.note("viewer1 closed abruptly; admin/manager1 received 'left' and exchanged messages")

    def test_func10_server_killed(self):
        """FUNC-10 server process killed, clients detect connection loss"""
        admin, manager = self.login("admin"), self.login("manager1")
        self.settle()
        self.proc.kill()
        self.assertTrue(admin.closed(5))
        self.assertTrue(manager.closed(5))
        self.note("after server kill both clients reached EOF (connection lost)")

    def test_func11_repeated_connect_disconnect(self):
        """FUNC-11 10 connect/disconnect cycles leave the registry clean"""
        admin = self.login("admin")
        self.settle()
        for _ in range(10):
            self.login("manager1").sock.close()
        for _ in range(10):
            self.assertIsNotNone(admin.wait("system", event="left", timeout=5))
        viewer = self.login("viewer1")
        users = viewer.wait("user_list")["users"]
        names = sorted(u["sender_name"] for u in users)
        self.assertEqual(names, ["admin", "viewer1"])
        self.note(f"after 10 cycles user_list = {names}")

    def test_func12_concurrent_broadcasts(self):
        """FUNC-12 3 clients broadcast concurrently, no message lost"""
        peers = [self.login("admin"), self.login("manager1"), self.login("manager2")]
        self.settle()

        def blast(peer):
            for i in range(5):
                peer.send(build_chat_message(f"{peer.name}-{i}"))

        threads = [threading.Thread(target=blast, args=(p,)) for p in peers]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        for peer in peers:
            received = [peer.wait("message", timeout=5) for _ in range(10)]
            self.assertNotIn(None, received, f"{peer.name} missed messages")
            self.assertTrue(all(not e["message"].startswith(peer.name + "-") for e in received))
        self.note("each of 3 clients received exactly the 10 messages sent by the other two")

    def test_func13_unicast_target_disconnects(self):
        """FUNC-13 unicast to a disconnected target -> error, no broadcast"""
        admin, manager, viewer = self.login("admin"), self.login("manager1"), self.login("viewer1")
        self.settle()
        gone = viewer.client_id
        viewer.sock.close()
        self.assertIsNotNone(manager.wait("system", event="left", client_id=gone))
        manager.send(build_chat_message("too late", recipient_id=gone))
        self.assertEqual(manager.wait("error")["code"], "INVALID_RECIPIENT")
        manager.send(build_chat_message("marker"))
        self.assertEqual(self.message_text(admin), "marker")
        self.note("unicast to disconnected viewer1 -> INVALID_RECIPIENT; admin received only 'marker'")

    def test_func14_malformed_and_oversized(self):
        """FUNC-14 malformed JSON is recoverable, oversized frame closes the connection"""
        peer = self.raw()
        peer.sock.sendall(b"{broken\n")
        self.assertEqual(peer.wait("error")["code"], "MALFORMED_JSON")
        peer.send(build_join("admin", "admin123"))
        self.assertIsNotNone(peer.wait("welcome"))
        big = self.raw()
        big.sock.sendall(b"x" * (MAX_LINE_BYTES))
        self.assertEqual(big.wait("error")["code"], "FRAME_TOO_LARGE")
        self.assertTrue(big.closed())
        self.note("malformed JSON -> MALFORMED_JSON then login OK; oversized frame -> FRAME_TOO_LARGE + closed")


def tearDownModule():
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    lines = [
        "Functional test observations (Member 7, Issue #9)",
        f"Date: {datetime.now().isoformat(timespec='seconds')}",
        f"Python: {platform.python_version()} | OS: {platform.platform()}",
        "Server: separate process, TCP 127.0.0.1",
        "",
    ]
    lines += [f"{name}: {text}" for name, text in sorted(OBSERVED)]
    (EVIDENCE / "functional_observed_member7.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()

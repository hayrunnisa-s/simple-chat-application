"""End-to-end reliability, fault-injection, and RBAC verification tests (Owner: Member 8, Issue #10).

Exercises the integrated ChatServer, ClientHandler, router, ClientNetwork, and raw TCP
sockets against docs/TEST_MATRIX_SPEC.md (TC-05 through TC-16) and docs/PROTOCOL_CONTRACT.md (v1.2).
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import queue
import socket
import struct
import threading
import time
import unittest

from client.network import ClientNetwork
from common.protocol import (
    ErrorCode,
    FrameBuffer,
    build_chat_message,
    build_join,
    decode_line,
    encode_message,
)
from config import MAX_LINE_BYTES
from server.server import ChatServer


class _ClientSession:
    """Wrap a real ClientNetwork with non-destructive event buffering for deterministic tests."""

    def __init__(self, network: ClientNetwork) -> None:
        self.network = network
        self.events: list[dict] = []

    def wait_for(self, predicate, *, timeout: float = 5.0, description: str = "event") -> dict:
        """Return the first matching event from buffer or event_queue within timeout."""
        for idx, ev in enumerate(self.events):
            if predicate(ev):
                return self.events.pop(idx)

        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    f"Timed out waiting for {description}; buffered={self.events!r}"
                )
            try:
                ev = self.network.event_queue.get(timeout=min(remaining, 0.2))
            except queue.Empty:
                continue
            if predicate(ev):
                return ev
            self.events.append(ev)

    def drain(self) -> list[dict]:
        """Drain any currently queued events into the returned list."""
        drained = list(self.events)
        self.events.clear()
        while True:
            try:
                drained.append(self.network.event_queue.get_nowait())
            except queue.Empty:
                break
        return drained

    def close(self) -> None:
        self.network.disconnect()


class _RawPeer:
    """Raw TCP socket helper for malformed-frame, fragmentation, and spoofing fault injection."""

    def __init__(self, address: tuple[str, int]) -> None:
        self.sock = socket.create_connection(address, timeout=5.0)
        self.sock.settimeout(5.0)
        self.buffer = FrameBuffer()
        self.frames: list[dict] = []

    def send_bytes(self, data: bytes) -> None:
        self.sock.sendall(data)

    def send_json(self, payload: dict) -> None:
        self.sock.sendall(encode_message(payload))

    def recv_frame(self, *, timeout: float = 5.0) -> dict:
        if self.frames:
            return self.frames.pop(0)

        deadline = time.monotonic() + timeout
        while not self.frames:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Timed out waiting for server frame on raw socket.")
            self.sock.settimeout(remaining)
            chunk = self.sock.recv(4096)
            if not chunk:
                raise EOFError("Server closed raw socket.")
            for raw in self.buffer.feed_raw(chunk):
                self.frames.append(decode_line(raw))
        return self.frames.pop(0)

    def expect_eof(self, *, timeout: float = 5.0) -> None:
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AssertionError("Expected server to close raw socket, but it remained open.")
            self.sock.settimeout(remaining)
            try:
                chunk = self.sock.recv(1024)
            except (ConnectionResetError, BrokenPipeError, OSError):
                return
            if not chunk:
                return

    def close(self) -> None:
        with suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        with suppress(OSError):
            self.sock.close()


class TestReliabilityAndVerification(unittest.TestCase):
    """Issue #10: End-to-end reliability, fault-injection, and RBAC verification."""

    def setUp(self) -> None:
        self.server = ChatServer(host="127.0.0.1", port=0)
        self.server.start()
        self.addCleanup(self.server.stop)

    def _connect_client(
        self,
        username: str,
        password: str,
        *,
        server: ChatServer | None = None,
    ) -> _ClientSession:
        target_server = server or self.server
        host, port = target_server.address
        net = ClientNetwork(host=host, port=port)
        session = _ClientSession(net)
        self.addCleanup(session.close)

        ok = net.connect(username, password)
        self.assertTrue(ok, f"ClientNetwork.connect failed for {username}")

        welcome = session.wait_for(
            lambda e: e.get("type") == "welcome",
            description=f"welcome for {username}",
        )
        session.wait_for(
            lambda e: e.get("type") == "user_list",
            description=f"initial user_list for {username}",
        )
        session.wait_for(
            lambda e: e.get("type") == "system"
            and e.get("event") == "joined"
            and e.get("client_id") == welcome["client_id"],
            description=f"self joined notice for {username}",
        )
        return session

    def _connect_raw(self) -> _RawPeer:
        peer = _RawPeer(self.server.address)
        self.addCleanup(peer.close)
        return peer

    @staticmethod
    def _force_abrupt_socket_drop(session: _ClientSession) -> None:
        """Simulate sudden network/process crash without sending a disconnect frame."""
        sock = session.network.socket
        if sock is None:
            return
        with suppress(OSError):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        session.network._close_socket(sock)

    def test_tc05_invalid_offline_and_self_unicast_do_not_leak_to_broadcast(self) -> None:
        """TC-05: Offline, empty, and self unicast targets return INVALID_RECIPIENT without broadcast."""
        sender = self._connect_client("admin", "admin123")
        bystander = self._connect_client("manager1", "manager123")
        sender.wait_for(lambda e: e.get("type") == "user_list")
        sender.wait_for(lambda e: e.get("type") == "system" and e.get("event") == "joined")

        # Offline target via ClientNetwork
        self.assertTrue(sender.network.send_chat_message("Ghost target", recipient_id="client-999"))
        err_offline = sender.wait_for(
            lambda e: e.get("type") == "error",
            description="INVALID_RECIPIENT for offline target",
        )
        self.assertEqual(err_offline["code"], ErrorCode.INVALID_RECIPIENT)

        # Self-unicast via ClientNetwork
        self.assertTrue(
            sender.network.send_chat_message("Self target", recipient_id=sender.network.client_id)
        )
        err_self = sender.wait_for(
            lambda e: e.get("type") == "error",
            description="INVALID_RECIPIENT for self target",
        )
        self.assertEqual(err_self["code"], ErrorCode.INVALID_RECIPIENT)

        # Empty/whitespace unicast via raw socket (bypasses client-side builder validation)
        raw_sender = self._connect_raw()
        raw_sender.send_json(build_join("manager2", "manager123"))
        self.assertEqual(raw_sender.recv_frame()["type"], "welcome")
        self.assertEqual(raw_sender.recv_frame()["type"], "user_list")
        self.assertEqual(raw_sender.recv_frame()["type"], "system")
        raw_sender.send_bytes(b'{"type":"message","recipient_id":"   ","message":"Blank target"}\n')
        err_empty = raw_sender.recv_frame()
        self.assertEqual(err_empty["type"], "error")
        self.assertEqual(err_empty["code"], ErrorCode.INVALID_RECIPIENT)

        # FIFO marker broadcast: bystander's very next chat message must be the marker, never leaked unicasts
        self.assertTrue(sender.network.send_chat_message("FIFO_MARKER_TC05", recipient_id=None))
        marker = bystander.wait_for(
            lambda e: e.get("type") == "message",
            description="FIFO marker broadcast for bystander",
        )
        self.assertEqual(marker["message"], "FIFO_MARKER_TC05")

    def test_tc06_abrupt_client_disconnect_during_broadcast_preserves_others(self) -> None:
        """TC-06: Abrupt client socket drop cleans registry and keeps broadcasts flowing."""
        sender = self._connect_client("admin", "admin123")
        victim = self._connect_client("manager1", "manager123")
        healthy = self._connect_client("viewer1", "viewer123")
        victim_id = victim.network.client_id
        assert victim_id is not None

        # Drain join notices
        sender.wait_for(
            lambda e: e.get("type") == "user_list"
            and any(u["client_id"] == healthy.network.client_id for u in e["users"])
        )

        # Confirm healthy baseline broadcast
        self.assertTrue(sender.network.send_chat_message("Before drop", recipient_id=None))
        self.assertEqual(
            healthy.wait_for(lambda e: e.get("type") == "message")["message"],
            "Before drop",
        )

        # Abruptly drop victim without sending disconnect frame
        self._force_abrupt_socket_drop(victim)

        # Send broadcasts immediately; server must clean victim and deliver to healthy
        for idx in range(3):
            self.assertTrue(sender.network.send_chat_message(f"After drop {idx}", recipient_id=None))

        for idx in range(3):
            msg = healthy.wait_for(
                lambda e, expected=f"After drop {idx}": e.get("type") == "message"
                and e.get("message") == expected,
                description=f"healthy delivery After drop {idx}",
            )
            self.assertEqual(msg["sender_id"], sender.network.client_id)

        left_notice = sender.wait_for(
            lambda e: e.get("type") == "system"
            and e.get("event") == "left"
            and e.get("client_id") == victim_id,
            description="left notice for abruptly dropped client",
        )
        self.assertEqual(left_notice["client_id"], victim_id)

        updated_list = sender.wait_for(
            lambda e: e.get("type") == "user_list"
            and all(u["client_id"] != victim_id for u in e["users"]),
            description="updated user_list without dropped victim",
        )
        self.assertEqual(
            {u["client_id"] for u in updated_list["users"]},
            {sender.network.client_id, healthy.network.client_id},
        )
        self.assertNotIn(victim_id, self.server.snapshot())

    def test_tc07_controlled_and_abrupt_server_shutdown(self) -> None:
        """TC-07: Clients handle both graceful server_shutdown and abrupt server socket loss cleanly."""
        c1 = self._connect_client("admin", "admin123")
        c2 = self._connect_client("manager1", "manager123")

        # 1) Controlled server shutdown
        self.server.stop()

        for label, session in (("c1", c1), ("c2", c2)):
            shutdown_ev = session.wait_for(
                lambda e: e.get("type") == "system" and e.get("event") == "server_shutdown",
                description=f"server_shutdown for {label}",
            )
            self.assertEqual(shutdown_ev["event"], "server_shutdown")
            disc_ev = session.wait_for(
                lambda e: e.get("type") == "status" and e.get("state") == "disconnected",
                description=f"disconnected status for {label}",
            )
            self.assertEqual(disc_ev["state"], "disconnected")
            self.assertIsNone(session.network.socket)

        # 2) Abrupt server drop without server_shutdown frame (simulate process crash)
        server2 = ChatServer(host="127.0.0.1", port=0)
        server2.start()
        self.addCleanup(server2.stop)

        c3 = self._connect_client("viewer1", "viewer123", server=server2)
        c3_id = c3.network.client_id
        assert c3_id is not None

        with server2._lock:
            handler = server2._active[c3_id]
        with suppress(OSError):
            handler.sock.shutdown(socket.SHUT_RDWR)
        with suppress(OSError):
            handler.sock.close()

        disc_abrupt = c3.wait_for(
            lambda e: e.get("type") == "status" and e.get("state") == "disconnected",
            description="disconnected status on abrupt server drop",
        )
        self.assertEqual(disc_abrupt["state"], "disconnected")
        self.assertIsNone(c3.network.socket)

        # ClientNetwork remains reusable and can reconnect cleanly to a fresh server
        server3 = ChatServer(host="127.0.0.1", port=0)
        server3.start()
        self.addCleanup(server3.stop)
        host3, port3 = server3.address
        self.assertTrue(c3.network.reconnect("viewer1", "viewer123", host=host3, port=port3))
        welcome3 = c3.wait_for(
            lambda e: e.get("type") == "welcome",
            description="welcome after reconnecting to fresh server",
        )
        self.assertEqual(welcome3["role"], "viewer")

    def test_tc08_repeated_reconnect_leaves_no_stale_sessions(self) -> None:
        """TC-08: Repeated connect/disconnect/reconnect cycles leave no ghost clients or stale state."""
        observer = self._connect_client("admin", "admin123")
        host, port = self.server.address
        reconnector = ClientNetwork(host=host, port=port)
        rec_session = _ClientSession(reconnector)
        self.addCleanup(rec_session.close)

        seen_ids: list[str] = []
        for cycle in range(5):
            if cycle == 0:
                self.assertTrue(reconnector.connect("manager1", "manager123"))
            else:
                self.assertTrue(reconnector.reconnect("manager1", "manager123"))

            welcome = rec_session.wait_for(
                lambda e: e.get("type") == "welcome",
                description=f"welcome on cycle {cycle}",
            )
            cid = welcome["client_id"]
            self.assertNotIn(cid, seen_ids)
            seen_ids.append(cid)

            # Wait until observer sees the updated user_list with exactly 2 active clients
            obs_list = observer.wait_for(
                lambda e, target_cid=cid: e.get("type") == "user_list"
                and any(u["client_id"] == target_cid for u in e["users"]),
                description=f"observer user_list for {cid}",
            )
            self.assertEqual(len(obs_list["users"]), 2)
            self.assertEqual(
                set(self.server.snapshot().keys()),
                {observer.network.client_id, cid},
            )

            self.assertTrue(reconnector.send_chat_message(f"Cycle {cycle}", recipient_id=None))
            delivered = observer.wait_for(
                lambda e, text=f"Cycle {cycle}": e.get("type") == "message" and e.get("message") == text,
                description=f"broadcast Cycle {cycle}",
            )
            self.assertEqual(delivered["sender_id"], cid)

            # Mix graceful disconnect and abrupt socket drop across cycles
            if cycle % 2 == 1:
                self._force_abrupt_socket_drop(rec_session)
                rec_session.wait_for(
                    lambda e: e.get("type") == "status" and e.get("state") == "disconnected",
                    description=f"abrupt disconnect cycle {cycle}",
                )
            else:
                reconnector.disconnect()
                self.assertIsNone(reconnector.client_id)
                self.assertIsNone(reconnector.role)

            observer.wait_for(
                lambda e, old_cid=cid: e.get("type") == "user_list"
                and all(u["client_id"] != old_cid for u in e["users"]),
                description=f"observer cleanup for {cid}",
            )
            self.assertEqual(set(self.server.snapshot().keys()), {observer.network.client_id})

    def test_tc09_tc11_tcp_fragmentation_combined_fault_recovery_and_oversized_frame(self) -> None:
        """TC-09 & TC-11: Split UTF-8, combined malformed+valid chunk, empty input, and oversized frame."""
        observer = self._connect_client("viewer1", "viewer123")
        raw = self._connect_raw()

        raw.send_json(build_join("manager1", "manager123"))
        welcome = raw.recv_frame()
        self.assertEqual(welcome["type"], "welcome")
        self.assertEqual(raw.recv_frame()["type"], "user_list")
        self.assertEqual(raw.recv_frame()["type"], "system")

        # 1) TC-09: Split multi-byte UTF-8 JSON line across many small TCP chunks
        utf8_text = "Üsküdar Üniversitesi — Şğİöç parçalı TCP testi"
        wire_utf8 = encode_message(build_chat_message(utf8_text, recipient_id=None))
        for i in range(0, len(wire_utf8), 3):
            raw.send_bytes(wire_utf8[i : i + 3])
            time.sleep(0.005)

        received_utf8 = observer.wait_for(
            lambda e: e.get("type") == "message" and e.get("message") == utf8_text,
            description="reassembled multi-byte UTF-8 message",
        )
        self.assertEqual(received_utf8["sender_id"], welcome["client_id"])

        # 2) TC-09 + TC-11: Combined single TCP write with malformed JSON, bad UTF-8, unknown type,
        # missing recipient_id, empty message, AND two valid messages that must still be delivered.
        valid_1 = encode_message(build_chat_message("Valid after faults 1", recipient_id=None))
        valid_2 = encode_message(build_chat_message("Valid after faults 2", recipient_id=None))
        combined_payload = (
            b"{broken_json\n"
            b"\xff\xfe\xfd\n"
            b'{"type":"ping"}\n'
            b'{"type":"message","message":"No recipient key"}\n'
            b'{"type":"message","recipient_id":null,"message":"   "}\n'
            + valid_1
            + valid_2
        )
        raw.send_bytes(combined_payload)

        expected_error_codes = [
            ErrorCode.MALFORMED_JSON,
            ErrorCode.INVALID_ENCODING,
            ErrorCode.UNKNOWN_TYPE,
            ErrorCode.INVALID_PAYLOAD,
            ErrorCode.EMPTY_MESSAGE,
        ]
        observed_codes = [raw.recv_frame()["code"] for _ in expected_error_codes]
        self.assertEqual(observed_codes, expected_error_codes)

        self.assertEqual(
            observer.wait_for(
                lambda e: e.get("type") == "message" and e.get("message") == "Valid after faults 1"
            )["message"],
            "Valid after faults 1",
        )
        self.assertEqual(
            observer.wait_for(
                lambda e: e.get("type") == "message" and e.get("message") == "Valid after faults 2"
            )["message"],
            "Valid after faults 2",
        )

        # 3) TC-11: Oversized frame (>= MAX_LINE_BYTES without newline) closes offending socket only
        raw_bad = self._connect_raw()
        raw_bad.send_json(build_join("manager2", "manager123"))
        self.assertEqual(raw_bad.recv_frame()["type"], "welcome")
        self.assertEqual(raw_bad.recv_frame()["type"], "user_list")
        self.assertEqual(raw_bad.recv_frame()["type"], "system")

        raw_bad.send_bytes(b"a" * MAX_LINE_BYTES)
        oversized_err = raw_bad.recv_frame()
        self.assertEqual(oversized_err["type"], "error")
        self.assertEqual(oversized_err["code"], ErrorCode.FRAME_TOO_LARGE)
        raw_bad.expect_eof()

        # Healthy clients continue working normally
        raw.send_json(build_chat_message("Server still healthy", recipient_id=None))
        self.assertEqual(
            observer.wait_for(
                lambda e: e.get("type") == "message" and e.get("message") == "Server still healthy"
            )["message"],
            "Server still healthy",
        )

    def test_tc12_mixed_concurrent_broadcast_unicast_and_disconnect(self) -> None:
        """TC-12: Concurrent broadcast, unicast, and abrupt disconnect preserve delivery integrity."""
        admin = self._connect_client("admin", "admin123")
        mgr1 = self._connect_client("manager1", "manager123")
        viewer = self._connect_client("viewer1", "viewer123")
        volatile = self._connect_client("manager2", "manager123")
        volatile_id = volatile.network.client_id
        viewer_id = viewer.network.client_id
        assert volatile_id is not None and viewer_id is not None

        # Drain initial join notifications before stress traffic
        for session in (admin, mgr1, viewer):
            session.wait_for(
                lambda e: e.get("type") == "user_list"
                and any(u["client_id"] == volatile_id for u in e["users"])
            )
            session.drain()

        bcast_count = 15
        unicast_count = 15

        def send_broadcasts() -> None:
            for idx in range(bcast_count):
                self.assertTrue(
                    admin.network.send_chat_message(f"BCAST-{idx}", recipient_id=None)
                )

        def send_unicasts() -> None:
            for idx in range(unicast_count):
                self.assertTrue(
                    mgr1.network.send_chat_message(f"UNI-{idx}", recipient_id=viewer_id)
                )

        def drop_volatile() -> None:
            time.sleep(0.01)
            self._force_abrupt_socket_drop(volatile)

        with ThreadPoolExecutor(max_workers=3) as pool:
            f1 = pool.submit(send_broadcasts)
            f2 = pool.submit(send_unicasts)
            f3 = pool.submit(drop_volatile)
            f1.result()
            f2.result()
            f3.result()

        # Viewer must receive all 15 broadcasts + all 15 unicasts
        viewer_bcasts: set[str] = set()
        viewer_unicasts: set[str] = set()
        deadline = time.monotonic() + 8.0
        while (len(viewer_bcasts) < bcast_count or len(viewer_unicasts) < unicast_count) and time.monotonic() < deadline:
            ev = viewer.wait_for(lambda e: e.get("type") == "message", timeout=2.0)
            text = ev["message"]
            if text.startswith("BCAST-"):
                viewer_bcasts.add(text)
            elif text.startswith("UNI-"):
                self.assertEqual(ev["recipient_id"], viewer_id)
                viewer_unicasts.add(text)

        self.assertEqual(len(viewer_bcasts), bcast_count)
        self.assertEqual(len(viewer_unicasts), unicast_count)

        # Admin must receive zero unicasts intended for viewer
        mgr1.wait_for(
            lambda e: e.get("type") == "user_list"
            and all(u["client_id"] != volatile_id for u in e["users"]),
            description="mgr1 user_list after volatile drop",
        )
        # Send marker from mgr1 -> admin to prove no UNI-* leaked to admin beforehand
        self.assertTrue(mgr1.network.send_chat_message("TC12_ADMIN_MARKER", recipient_id=admin.network.client_id))
        admin_marker = admin.wait_for(
            lambda e: e.get("type") == "message" and e.get("message") == "TC12_ADMIN_MARKER"
        )
        self.assertEqual(admin_marker["sender_id"], mgr1.network.client_id)
        for ev in admin.drain():
            if ev.get("type") == "message":
                self.assertFalse(
                    ev["message"].startswith("UNI-"),
                    f"Unicast leaked to admin: {ev!r}",
                )

        self.assertEqual(
            set(self.server.snapshot().keys()),
            {admin.network.client_id, mgr1.network.client_id, viewer_id},
        )

    def test_tc13_tc14_tc15_tc16_rbac_security_and_kick_enforcement(self) -> None:
        """TC-13..TC-16: Auth failure, viewer read-only, manager/admin kick, and identity authority."""
        # TC-13: Wrong password & unknown user receive AUTH_FAILED and close without registration
        host, port = self.server.address
        for uname, pwd in (("admin", "wrongpass"), ("nobody", "admin123")):
            with self.subTest(username=uname):
                bad_net = ClientNetwork(host=host, port=port)
                bad_session = _ClientSession(bad_net)
                self.addCleanup(bad_session.close)
                self.assertTrue(bad_net.connect(uname, pwd))
                auth_err = bad_session.wait_for(
                    lambda e: e.get("type") == "error",
                    description=f"AUTH_FAILED for {uname}",
                )
                self.assertEqual(auth_err["code"], ErrorCode.AUTH_FAILED)
                disc = bad_session.wait_for(
                    lambda e: e.get("type") == "status" and e.get("state") == "disconnected",
                    description=f"disconnected after AUTH_FAILED for {uname}",
                )
                self.assertEqual(disc["state"], "disconnected")
                self.assertIsNone(bad_net.client_id)
                self.assertEqual(self.server.snapshot(), {})

        # Connect all three RBAC roles
        admin = self._connect_client("admin", "admin123")
        mgr = self._connect_client("manager1", "manager123")
        viewer = self._connect_client("viewer1", "viewer123")
        self.assertEqual(admin.network.role, "administrator")
        self.assertEqual(mgr.network.role, "manager")
        self.assertEqual(viewer.network.role, "viewer")

        # TC-14: Viewer cannot send chat messages or kick (FORBIDDEN, connection stays open)
        self.assertTrue(viewer.network.send_chat_message("Blocked viewer broadcast", recipient_id=None))
        err_view_msg = viewer.wait_for(lambda e: e.get("type") == "error")
        self.assertEqual(err_view_msg["code"], ErrorCode.FORBIDDEN)

        self.assertTrue(viewer.network.send_kick(mgr.network.client_id, reason="Unauthorized"))
        err_view_kick = viewer.wait_for(lambda e: e.get("type") == "error")
        self.assertEqual(err_view_kick["code"], ErrorCode.FORBIDDEN)
        self.assertIsNotNone(viewer.network.socket)

        # Viewer still receives messages after FORBIDDEN errors
        self.assertTrue(mgr.network.send_chat_message("For viewer eyes", recipient_id=viewer.network.client_id))
        self.assertEqual(
            viewer.wait_for(lambda e: e.get("type") == "message")["message"],
            "For viewer eyes",
        )

        # TC-15: Manager cannot kick (FORBIDDEN); Admin cannot self-kick (INVALID_RECIPIENT)
        self.assertTrue(mgr.network.send_kick(viewer.network.client_id, reason="Not admin"))
        err_mgr_kick = mgr.wait_for(lambda e: e.get("type") == "error")
        self.assertEqual(err_mgr_kick["code"], ErrorCode.FORBIDDEN)

        self.assertTrue(admin.network.send_kick(admin.network.client_id))
        err_self_kick = admin.wait_for(lambda e: e.get("type") == "error")
        self.assertEqual(err_self_kick["code"], ErrorCode.INVALID_RECIPIENT)

        # Admin kicks viewer -> target receives kicked + disconnected, others get left + updated user_list
        viewer_id = viewer.network.client_id
        assert viewer_id is not None
        self.assertTrue(admin.network.send_kick(viewer_id, reason="Policy test"))

        kicked_ev = viewer.wait_for(
            lambda e: e.get("type") == "system" and e.get("event") == "kicked",
            description="kicked event for viewer",
        )
        self.assertEqual(kicked_ev["client_id"], viewer_id)
        viewer.wait_for(
            lambda e: e.get("type") == "status" and e.get("state") == "disconnected",
            description="disconnected after kick",
        )
        self.assertIsNone(viewer.network.socket)

        for remaining in (admin, mgr):
            remaining.wait_for(
                lambda e: e.get("type") == "system"
                and e.get("event") == "left"
                and e.get("client_id") == viewer_id,
                description="left event after kick",
            )
            remaining.wait_for(
                lambda e: e.get("type") == "user_list"
                and all(u["client_id"] != viewer_id for u in e["users"]),
                description="user_list updated after kick",
            )

        self.assertNotIn(viewer_id, self.server.snapshot())

        # Kicking an already-kicked/offline target returns INVALID_RECIPIENT
        self.assertTrue(admin.network.send_kick(viewer_id))
        err_re_kick = admin.wait_for(lambda e: e.get("type") == "error")
        self.assertEqual(err_re_kick["code"], ErrorCode.INVALID_RECIPIENT)

        # TC-16: Raw socket cannot self-assert role or spoof sender_id / sender_name
        spoof_raw = self._connect_raw()
        spoof_raw.send_bytes(
            b'{"type":"join","sender_name":"manager2","password":"manager123","role":"administrator"}\n'
        )
        spoof_welcome = spoof_raw.recv_frame()
        self.assertEqual(spoof_welcome["type"], "welcome")
        self.assertEqual(spoof_welcome["role"], "manager")
        self.assertEqual(spoof_raw.recv_frame()["type"], "user_list")
        self.assertEqual(spoof_raw.recv_frame()["type"], "system")

        spoof_raw.send_json(
            build_chat_message(
                "Spoof attempt",
                sender_id=admin.network.client_id,
                sender_name="admin",
                recipient_id=admin.network.client_id,
            )
        )
        delivered = admin.wait_for(
            lambda e: e.get("type") == "message" and e.get("message") == "Spoof attempt",
            description="spoofed message delivered with server-verified sender",
        )
        self.assertEqual(delivered["sender_id"], spoof_welcome["client_id"])
        self.assertEqual(delivered["sender_name"], "manager2")


if __name__ == "__main__":
    unittest.main()

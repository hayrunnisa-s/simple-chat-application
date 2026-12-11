"""Comprehensive unit tests for common/protocol.py and common/validation.py (Owner: Member 2).

Aligned with docs/PROTOCOL_CONTRACT.md (v1.2 — RBAC Access Control).
Covers:
- Round-trip UTF-8 JSON single-line encoding/decoding for all 8 protocol message types
- TC-09: Partial TCP frames, byte-by-byte multi-byte UTF-8 splits, combined multi-line
  frames, CRLF handling, exact MAX_LINE_BYTES (incl. newline) boundary, oversized reset,
  and fault-tolerant recovery via feed_raw()
- TC-11: Controlled rejection of malformed JSON, invalid UTF-8, unknown types,
  empty/oversized messages, invalid recipients, invalid usernames/passwords/roles, and bad host/port
- Security / RBAC: Salted SHA-256 credential verification (administrator, manager, viewer),
  wrong-password rejection, kick message validation, and AUTH_FAILED/FORBIDDEN errors
"""

from __future__ import annotations

import unittest

from common.protocol import (
    ErrorCode,
    FrameBuffer,
    ProtocolError,
    build_chat_message,
    build_disconnect,
    build_error,
    build_join,
    build_kick,
    build_system_event,
    build_user_list,
    build_welcome,
    decode_line,
    encode_message,
    hash_password,
    validate_host_port,
    validate_message,
    validate_password,
    validate_role,
    validate_username,
    verify_credentials,
)
from config import MAX_MESSAGE_LENGTH, MAX_PASSWORD_LENGTH, MAX_USERNAME_LENGTH


class TestProtocolRoundTrip(unittest.TestCase):
    """Verify encoding, decoding, and builders for all 8 canonical message types."""

    def test_broadcast_message_round_trip(self) -> None:
        msg = build_chat_message(
            message="Hello everyone!",
            sender_id="client-1",
            sender_name="admin",
            recipient_id=None,
            timestamp="2026-12-10T10:00:00Z",
            message_id="msg-001",
        )
        wire = encode_message(msg)
        self.assertTrue(wire.endswith(b"\n"))
        self.assertEqual(wire.count(b"\n"), 1)

        decoded = decode_line(wire)
        self.assertEqual(decoded["type"], "message")
        self.assertEqual(decoded["sender_id"], "client-1")
        self.assertEqual(decoded["sender_name"], "admin")
        self.assertIsNone(decoded["recipient_id"])
        self.assertEqual(decoded["message"], "Hello everyone!")
        self.assertEqual(decoded["message_id"], "msg-001")

    def test_unicast_message_round_trip_with_utf8_and_embedded_newline(self) -> None:
        text = "Merhaba dünya! Satır 1\nSatır 2 — ğüşıöç"
        msg = build_chat_message(
            message=text,
            sender_id="client-1",
            sender_name="manager1",
            recipient_id="client-2",
        )
        wire = encode_message(msg)
        # Embedded newline in message text must be JSON-escaped (\n), never raw 0x0A
        self.assertEqual(wire.count(b"\n"), 1)
        decoded = decode_line(wire)
        self.assertEqual(decoded["recipient_id"], "client-2")
        self.assertEqual(decoded["message"], text)

    def test_client_originated_message_without_sender_fields(self) -> None:
        msg = build_chat_message(message="Ping from client", recipient_id=None)
        wire = encode_message(msg)
        decoded = decode_line(wire)
        self.assertIsNone(decoded["sender_id"])
        self.assertIsNone(decoded["sender_name"])
        self.assertEqual(decoded["message"], "Ping from client")

    def test_join_and_welcome_round_trip(self) -> None:
        join_wire = encode_message(build_join("  admin  ", "admin123"))
        self.assertEqual(
            decode_line(join_wire),
            {"type": "join", "sender_name": "admin", "password": "admin123"},
        )

        welcome_wire = encode_message(
            build_welcome("client-1", "admin", "administrator", timestamp="2026-12-10T10:00:00Z")
        )
        self.assertEqual(
            decode_line(welcome_wire),
            {
                "type": "welcome",
                "client_id": "client-1",
                "sender_name": "admin",
                "role": "administrator",
                "timestamp": "2026-12-10T10:00:00Z",
            },
        )

    def test_user_list_round_trip(self) -> None:
        users = [
            {"client_id": "client-1", "sender_name": "admin", "role": "administrator"},
            {"client_id": "client-2", "sender_name": "manager1", "role": "manager"},
            {"client_id": "client-3", "sender_name": "viewer1", "role": "viewer"},
        ]
        wire = encode_message(build_user_list(users, timestamp="2026-12-10T10:00:01Z"))
        decoded = decode_line(wire)
        self.assertEqual(decoded["type"], "user_list")
        self.assertEqual(decoded["users"], users)

    def test_kick_system_disconnect_and_error_round_trip(self) -> None:
        kick_wire = encode_message(
            build_kick("client-3", reason="Policy violation", timestamp="2026-12-10T10:00:01Z")
        )
        decoded_kick = decode_line(kick_wire)
        self.assertEqual(decoded_kick["type"], "kick")
        self.assertEqual(decoded_kick["target_id"], "client-3")
        self.assertEqual(decoded_kick["reason"], "Policy violation")

        sys_wire = encode_message(
            build_system_event(
                event="kicked",
                message="viewer1 was removed by admin.",
                client_id="client-3",
                sender_name="viewer1",
                timestamp="2026-12-10T10:00:02Z",
            )
        )
        self.assertEqual(decode_line(sys_wire)["event"], "kicked")

        disc_wire = encode_message(build_disconnect(timestamp="2026-12-10T10:00:02Z"))
        self.assertEqual(decode_line(disc_wire)["type"], "disconnect")

        err_wire = encode_message(
            build_error(
                ErrorCode.INVALID_RECIPIENT,
                "Target 'client-9' is offline.",
                timestamp="2026-12-10T10:00:03Z",
            )
        )
        decoded_err = decode_line(err_wire)
        self.assertEqual(decoded_err["code"], ErrorCode.INVALID_RECIPIENT)
        self.assertIn("offline", decoded_err["message"])


class TestFrameBufferTC09(unittest.TestCase):
    """TC-09: Verify partial and combined TCP stream frame reconstruction."""

    def test_partial_frame_split_across_multiple_chunks(self) -> None:
        buf = FrameBuffer()
        wire = encode_message(build_chat_message("Split across chunks", recipient_id=None))
        part1 = wire[:15]
        part2 = wire[15:35]
        part3 = wire[35:]

        self.assertEqual(buf.feed(part1), [])
        self.assertTrue(buf.has_pending_data())
        self.assertEqual(buf.feed(part2), [])
        self.assertTrue(buf.has_pending_data())

        msgs = buf.feed(part3)
        self.assertEqual(len(msgs), 1)
        self.assertEqual(msgs[0]["message"], "Split across chunks")
        self.assertFalse(buf.has_pending_data())

    def test_byte_by_byte_with_multibyte_utf8_characters(self) -> None:
        buf = FrameBuffer()
        wire = encode_message(build_chat_message("Üsküdar Üniversitesi — Şğİöç", recipient_id=None))
        received: list[dict] = []
        for idx in range(len(wire)):
            received.extend(buf.feed(wire[idx : idx + 1]))

        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["message"], "Üsküdar Üniversitesi — Şğİöç")
        self.assertFalse(buf.has_pending_data())

    def test_combined_multiple_frames_in_single_chunk(self) -> None:
        buf = FrameBuffer()
        wire1 = encode_message(build_join("admin", "admin123"))
        wire2 = encode_message(build_chat_message("First", recipient_id=None))
        wire3 = encode_message(build_chat_message("Second", recipient_id="client-2"))

        msgs = buf.feed(wire1 + wire2 + wire3)
        self.assertEqual(len(msgs), 3)
        self.assertEqual(msgs[0]["type"], "join")
        self.assertEqual(msgs[1]["message"], "First")
        self.assertEqual(msgs[2]["message"], "Second")
        self.assertEqual(msgs[2]["recipient_id"], "client-2")

    def test_combined_complete_plus_partial_tail(self) -> None:
        buf = FrameBuffer()
        wire1 = encode_message(build_chat_message("Complete one", recipient_id=None))
        wire2 = encode_message(build_chat_message("Second arrives later", recipient_id=None))

        first_batch = buf.feed(wire1 + wire2[:20])
        self.assertEqual(len(first_batch), 1)
        self.assertEqual(first_batch[0]["message"], "Complete one")
        self.assertTrue(buf.has_pending_data())

        second_batch = buf.feed(wire2[20:])
        self.assertEqual(len(second_batch), 1)
        self.assertEqual(second_batch[0]["message"], "Second arrives later")
        self.assertFalse(buf.has_pending_data())

    def test_crlf_and_blank_lines_handled_cleanly(self) -> None:
        buf = FrameBuffer()
        raw = b'\r\n{"type":"disconnect"}\r\n\n'
        msgs = buf.feed(raw)
        self.assertEqual(msgs, [{"type": "disconnect"}])

    def test_fault_tolerant_recovery_with_feed_raw(self) -> None:
        buf = FrameBuffer()
        bad_line = b"{not valid json}\n"
        good_line = encode_message(build_chat_message("Still delivered", recipient_id=None))

        raw_frames = buf.feed_raw(bad_line + good_line)
        self.assertEqual(len(raw_frames), 2)

        with self.assertRaises(ProtocolError) as ctx:
            decode_line(raw_frames[0])
        self.assertEqual(ctx.exception.code, ErrorCode.MALFORMED_JSON)

        valid_msg = decode_line(raw_frames[1])
        self.assertEqual(valid_msg["message"], "Still delivered")

    def test_oversized_frame_rejected_and_buffer_reset(self) -> None:
        buf = FrameBuffer(max_line_bytes=64)
        with self.assertRaises(ProtocolError) as ctx:
            buf.feed_raw(b"x" * 100)
        self.assertEqual(ctx.exception.code, ErrorCode.FRAME_TOO_LARGE)
        self.assertFalse(buf.has_pending_data())

        # Buffer remains usable after reset
        ok_wire = encode_message(build_disconnect())
        self.assertEqual(buf.feed(ok_wire), [{"type": "disconnect"}])

    def test_exact_max_line_bytes_boundary_includes_newline(self) -> None:
        wire = encode_message(build_disconnect())  # b'{"type":"disconnect"}\n' (22 bytes)
        exact_limit = len(wire)
        buf = FrameBuffer(max_line_bytes=exact_limit)
        self.assertEqual(buf.feed(wire), [{"type": "disconnect"}])

        buf_too_small = FrameBuffer(max_line_bytes=exact_limit - 1)
        with self.assertRaises(ProtocolError) as ctx_over:
            buf_too_small.feed_raw(wire)
        self.assertEqual(ctx_over.exception.code, ErrorCode.FRAME_TOO_LARGE)

        buf_pending = FrameBuffer(max_line_bytes=exact_limit)
        with self.assertRaises(ProtocolError) as ctx_pending:
            buf_pending.feed_raw(b"a" * exact_limit)
        self.assertEqual(ctx_pending.exception.code, ErrorCode.FRAME_TOO_LARGE)
        self.assertFalse(buf_pending.has_pending_data())


class TestValidationTC11(unittest.TestCase):
    """TC-11: Verify controlled rejection of malformed, invalid, and empty inputs."""

    def test_malformed_json_rejected(self) -> None:
        for bad in (b"{bad json", b"", b"   ", b"[1, 2, 3]", b'"plain string"', b"42"):
            with self.subTest(raw=bad):
                with self.assertRaises(ProtocolError) as ctx:
                    decode_line(bad)
                self.assertEqual(ctx.exception.code, ErrorCode.MALFORMED_JSON)

    def test_invalid_utf8_rejected(self) -> None:
        with self.assertRaises(ProtocolError) as ctx:
            decode_line(b"\xff\xfe\xfd")
        self.assertEqual(ctx.exception.code, ErrorCode.INVALID_ENCODING)

    def test_unknown_or_missing_type_rejected(self) -> None:
        for raw in (b"{}", b'{"type": "ping"}', b'{"type": 123}'):
            with self.subTest(raw=raw):
                with self.assertRaises(ProtocolError) as ctx:
                    decode_line(raw)
                self.assertEqual(ctx.exception.code, ErrorCode.UNKNOWN_TYPE)

    def test_empty_and_oversized_chat_message_rejected(self) -> None:
        for text in ("", "   ", "\t\n  ", "a" * (MAX_MESSAGE_LENGTH + 1)):
            with self.subTest(length=len(text)):
                with self.assertRaises(ProtocolError) as ctx:
                    validate_message({"type": "message", "message": text, "recipient_id": None})
                self.assertEqual(ctx.exception.code, ErrorCode.EMPTY_MESSAGE)

    def test_invalid_recipient_id_rejected(self) -> None:
        with self.assertRaises(ProtocolError) as ctx_type:
            decode_line(b'{"type":"message","message":"Hi","recipient_id":123}')
        self.assertEqual(ctx_type.exception.code, ErrorCode.INVALID_PAYLOAD)

        with self.assertRaises(ProtocolError) as ctx_empty:
            decode_line(b'{"type":"message","message":"Hi","recipient_id":"   "}')
        self.assertEqual(ctx_empty.exception.code, ErrorCode.INVALID_RECIPIENT)

    def test_missing_recipient_id_key_rejected_as_invalid_payload(self) -> None:
        # Omitting recipient_id must NEVER implicitly fall back to broadcast
        with self.assertRaises(ProtocolError) as ctx_missing:
            decode_line(b'{"type":"message","message":"Hi"}')
        self.assertEqual(ctx_missing.exception.code, ErrorCode.INVALID_PAYLOAD)

        # Explicit null is required for broadcast
        decoded = decode_line(b'{"type":"message","message":"Hi","recipient_id":null}')
        self.assertIsNone(decoded["recipient_id"])
        self.assertEqual(decoded["message"], "Hi")

    def test_invalid_username_rejected(self) -> None:
        bad_usernames = ["", "   ", "a" * (MAX_USERNAME_LENGTH + 1), "Ali\nVeli", 123, None]
        for uname in bad_usernames:
            with self.subTest(username=uname):
                with self.assertRaises(ProtocolError) as ctx:
                    validate_username(uname)
                self.assertEqual(ctx.exception.code, ErrorCode.INVALID_USERNAME)

    def test_invalid_system_event_and_user_list_rejected(self) -> None:
        with self.assertRaises(ProtocolError) as ctx_sys:
            validate_message({"type": "system", "event": "unknown_event", "message": "x"})
        self.assertEqual(ctx_sys.exception.code, ErrorCode.INVALID_PAYLOAD)

        with self.assertRaises(ProtocolError) as ctx_list:
            validate_message({"type": "user_list", "users": "not-a-list"})
        self.assertEqual(ctx_list.exception.code, ErrorCode.INVALID_PAYLOAD)

        with self.assertRaises(ProtocolError) as ctx_legacy:
            validate_message(
                {
                    "type": "user_list",
                    "users": [{"client_id": "client-1", "username": "admin", "role": "administrator"}],
                }
            )
        self.assertEqual(ctx_legacy.exception.code, ErrorCode.INVALID_USERNAME)

        with self.assertRaises(ProtocolError) as ctx_err:
            validate_message({"type": "error", "code": "", "message": "fail"})
        self.assertEqual(ctx_err.exception.code, ErrorCode.INVALID_PAYLOAD)

    def test_validate_host_port(self) -> None:
        self.assertEqual(validate_host_port(" 127.0.0.1 ", "5000"), ("127.0.0.1", 5000))
        self.assertEqual(validate_host_port("localhost", 65535), ("localhost", 65535))

        bad_cases = [
            ("", 5000),
            ("bad host", 5000),
            ("127.0.0.1", 0),
            ("127.0.0.1", -5),
            ("127.0.0.1", 65536),
            ("127.0.0.1", "abc"),
            ("127.0.0.1", True),
        ]
        for host, port in bad_cases:
            with self.subTest(host=host, port=port):
                with self.assertRaises(ProtocolError) as ctx:
                    validate_host_port(host, port)
                self.assertEqual(ctx.exception.code, ErrorCode.INVALID_PAYLOAD)


class TestSecurityRBAC(unittest.TestCase):
    """Chapter 8 Network Security: salted SHA-256 auth and RBAC protocol validation."""

    def test_demo_accounts_authenticate_with_expected_roles(self) -> None:
        self.assertEqual(verify_credentials("admin", "admin123"), "administrator")
        self.assertEqual(verify_credentials("manager1", "manager123"), "manager")
        self.assertEqual(verify_credentials("manager2", "manager123"), "manager")
        self.assertEqual(verify_credentials("viewer1", "viewer123"), "viewer")
        # Leading/trailing whitespace around username is trimmed safely
        self.assertEqual(verify_credentials("  admin  ", "admin123"), "administrator")

    def test_invalid_credentials_rejected(self) -> None:
        self.assertIsNone(verify_credentials("admin", "wrongpass"))
        self.assertIsNone(verify_credentials("unknown_user", "admin123"))
        self.assertIsNone(verify_credentials("", "admin123"))
        self.assertIsNone(verify_credentials("admin", ""))
        self.assertIsNone(verify_credentials(None, "admin123"))
        self.assertIsNone(verify_credentials("admin", 12345))

    def test_salted_hash_differs_across_salts(self) -> None:
        h1 = hash_password("manager123", "salt_mgr_01")
        h2 = hash_password("manager123", "salt_mgr_02")
        self.assertNotEqual(h1, h2)
        self.assertEqual(len(h1), 64)

    def test_join_requires_valid_password(self) -> None:
        for bad_pwd in (None, "", "a" * (MAX_PASSWORD_LENGTH + 1), "pass\nword", 1234):
            with self.subTest(password=bad_pwd):
                with self.assertRaises(ProtocolError) as ctx:
                    validate_password(bad_pwd)
                self.assertEqual(ctx.exception.code, ErrorCode.INVALID_PAYLOAD)

        with self.assertRaises(ProtocolError) as ctx_join:
            decode_line(b'{"type":"join","sender_name":"admin"}')
        self.assertEqual(ctx_join.exception.code, ErrorCode.INVALID_PAYLOAD)

    def test_role_validation_for_welcome_and_user_list(self) -> None:
        for valid_role in ("administrator", "manager", "viewer"):
            self.assertEqual(validate_role(valid_role), valid_role)

        for bad_role in ("superadmin", "guest", "", None, 123):
            with self.subTest(role=bad_role):
                with self.assertRaises(ProtocolError) as ctx:
                    validate_role(bad_role)
                self.assertEqual(ctx.exception.code, ErrorCode.INVALID_PAYLOAD)

        with self.assertRaises(ProtocolError) as ctx_welcome:
            validate_message({"type": "welcome", "client_id": "client-1", "sender_name": "admin", "role": "root"})
        self.assertEqual(ctx_welcome.exception.code, ErrorCode.INVALID_PAYLOAD)

    def test_kick_validation_and_security_error_codes(self) -> None:
        with self.assertRaises(ProtocolError) as ctx_empty:
            validate_message({"type": "kick", "target_id": "   "})
        self.assertEqual(ctx_empty.exception.code, ErrorCode.INVALID_RECIPIENT)

        with self.assertRaises(ProtocolError) as ctx_type:
            validate_message({"type": "kick", "target_id": 99})
        self.assertEqual(ctx_type.exception.code, ErrorCode.INVALID_PAYLOAD)

        for code in (ErrorCode.AUTH_FAILED, ErrorCode.FORBIDDEN):
            wire = encode_message(build_error(code, f"Security check: {code}"))
            decoded = decode_line(wire)
            self.assertEqual(decoded["code"], code)


if __name__ == "__main__":
    unittest.main()

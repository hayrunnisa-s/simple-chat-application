"""Shared UTF-8 JSON newline-delimited message protocol (Owner: Member 2).

Implements encoding, decoding, TCP stream framing (FrameBuffer), canonical
message builders, and RBAC authentication helpers according to
docs/PROTOCOL_CONTRACT.md (v1.2).
Server (Member 3), client networking (Member 4), and routing (Member 6) must
use this module instead of duplicating JSON, framing, or hashing logic.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from typing import Any

from config import ENCODING, FRAME_DELIMITER_BYTES, MAX_LINE_BYTES
from common.validation import (
    ALLOWED_MESSAGE_TYPES,
    ALLOWED_ROLES,
    ALLOWED_SYSTEM_EVENTS,
    ErrorCode,
    ProtocolError,
    hash_password,
    validate_host_port,
    validate_message,
    validate_message_text,
    validate_password,
    validate_role,
    validate_username,
    verify_credentials,
)

__all__ = [
    "ALLOWED_MESSAGE_TYPES",
    "ALLOWED_ROLES",
    "ALLOWED_SYSTEM_EVENTS",
    "ErrorCode",
    "ProtocolError",
    "FrameBuffer",
    "utc_now_iso",
    "encode_message",
    "decode_line",
    "build_join",
    "build_welcome",
    "build_chat_message",
    "build_user_list",
    "build_kick",
    "build_system_event",
    "build_disconnect",
    "build_error",
    "validate_message",
    "validate_username",
    "validate_password",
    "validate_role",
    "validate_message_text",
    "validate_host_port",
    "hash_password",
    "verify_credentials",
]


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format (YYYY-MM-DDTHH:MM:SSZ)."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def encode_message(payload: dict[str, Any]) -> bytes:
    """Validate and encode a protocol message as a single-line UTF-8 JSON frame.

    The returned bytes always end with a single newline delimiter (b'\\n'),
    contain no embedded raw newlines, and have total length <= MAX_LINE_BYTES.
    """
    normalized = validate_message(payload)
    try:
        serialized = json.dumps(
            normalized,
            ensure_ascii=False,
            separators=(",", ":"),
        )
    except (TypeError, ValueError) as exc:
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            f"Message could not be serialized to JSON: {exc}",
        ) from exc

    frame = serialized.encode(ENCODING) + FRAME_DELIMITER_BYTES
    if len(frame) > MAX_LINE_BYTES:
        raise ProtocolError(
            ErrorCode.FRAME_TOO_LARGE,
            f"Encoded frame ({len(frame)} bytes) exceeds MAX_LINE_BYTES ({MAX_LINE_BYTES}).",
        )
    return frame


def decode_line(raw_line: bytes | bytearray) -> dict[str, Any]:
    """Decode and validate a single UTF-8 JSON line (with or without trailing newline).

    Enforces MAX_LINE_BYTES including the terminating newline byte.
    Raises ProtocolError on invalid UTF-8, oversized frames, malformed JSON,
    unknown message types, or schema validation errors.
    """
    if not isinstance(raw_line, (bytes, bytearray)):
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            "Raw line must be bytes or bytearray.",
        )

    line_bytes = bytes(raw_line).rstrip(b"\r\n")
    if len(line_bytes) + 1 > MAX_LINE_BYTES:
        raise ProtocolError(
            ErrorCode.FRAME_TOO_LARGE,
            f"Frame ({len(line_bytes) + 1} bytes incl. newline) exceeds MAX_LINE_BYTES ({MAX_LINE_BYTES}).",
        )

    try:
        text = line_bytes.decode(ENCODING)
    except UnicodeDecodeError as exc:
        raise ProtocolError(
            ErrorCode.INVALID_ENCODING,
            f"Incoming bytes are not valid {ENCODING}: {exc}",
        ) from exc

    if not text.strip():
        raise ProtocolError(
            ErrorCode.MALFORMED_JSON,
            "Empty frame cannot be decoded as a JSON message.",
        )

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ProtocolError(
            ErrorCode.MALFORMED_JSON,
            f"Malformed JSON frame: {exc.msg}.",
        ) from exc

    return validate_message(parsed)


class FrameBuffer:
    """Per-connection TCP byte buffer that reconstructs newline-delimited frames.

    Handles both partial frames split across multiple recv() calls and combined
    multi-line frames arriving in a single recv() call (TC-09).
    Enforces max_line_bytes including the terminating newline byte.
    Create one FrameBuffer instance per TCP connection.
    """

    def __init__(self, max_line_bytes: int = MAX_LINE_BYTES) -> None:
        if max_line_bytes <= 0:
            raise ValueError("max_line_bytes must be a positive integer.")
        self._max_line_bytes = max_line_bytes
        self._buffer = bytearray()

    def feed_raw(self, chunk: bytes | bytearray) -> list[bytes]:
        """Append incoming bytes and extract all complete non-empty raw frames.

        Each returned item is a single line without its trailing \\r\\n or \\n.
        Incomplete trailing bytes remain buffered until a newline arrives.
        Raises ProtocolError(FRAME_TOO_LARGE) if any frame or pending line
        reaches/exceeds max_line_bytes (incl. newline), resetting pending state.
        """
        if not isinstance(chunk, (bytes, bytearray)):
            raise ProtocolError(
                ErrorCode.INVALID_PAYLOAD,
                "Chunk fed to FrameBuffer must be bytes or bytearray.",
            )
        if not chunk:
            return []

        self._buffer.extend(chunk)
        frames: list[bytes] = []

        while True:
            newline_idx = self._buffer.find(FRAME_DELIMITER_BYTES)
            if newline_idx == -1:
                if len(self._buffer) >= self._max_line_bytes:
                    self._buffer.clear()
                    raise ProtocolError(
                        ErrorCode.FRAME_TOO_LARGE,
                        f"Incomplete frame reached max_line_bytes ({self._max_line_bytes}, incl. newline).",
                    )
                break

            frame_len_with_newline = newline_idx + 1
            raw_line = bytes(self._buffer[:newline_idx])
            del self._buffer[:frame_len_with_newline]

            if frame_len_with_newline > self._max_line_bytes:
                raise ProtocolError(
                    ErrorCode.FRAME_TOO_LARGE,
                    f"Frame ({frame_len_with_newline} bytes incl. newline) exceeded max_line_bytes ({self._max_line_bytes}).",
                )

            stripped = raw_line.rstrip(b"\r")
            if stripped:
                frames.append(stripped)

        return frames

    def feed(self, chunk: bytes | bytearray) -> list[dict[str, Any]]:
        """Append incoming bytes and return decoded, validated message dicts.

        For fault-tolerant server loops that want to send an error response on
        one malformed frame without discarding subsequent frames in the same
        chunk, call feed_raw(chunk) and decode each frame with decode_line().
        """
        raw_frames = self.feed_raw(chunk)
        return [decode_line(raw) for raw in raw_frames]

    def has_pending_data(self) -> bool:
        """Return True if an incomplete frame is currently buffered."""
        return len(self._buffer) > 0

    def clear(self) -> None:
        """Discard any buffered incomplete bytes."""
        self._buffer.clear()


def build_join(sender_name: str, password: str) -> dict[str, Any]:
    """Build a validated client-to-server authenticated join message."""
    return validate_message(
        {
            "type": "join",
            "sender_name": sender_name,
            "password": password,
        }
    )


def build_welcome(
    client_id: str,
    sender_name: str,
    role: str,
    timestamp: str | None = None,
) -> dict[str, Any]:
    """Build a validated server-to-client welcome message with assigned RBAC role."""
    return validate_message(
        {
            "type": "welcome",
            "client_id": client_id,
            "sender_name": sender_name,
            "role": role,
            "timestamp": timestamp if timestamp is not None else utc_now_iso(),
        }
    )


def build_chat_message(
    message: str,
    sender_id: str | None = None,
    sender_name: str | None = None,
    recipient_id: str | None = None,
    timestamp: str | None = None,
    message_id: str | None = None,
) -> dict[str, Any]:
    """Build a validated broadcast (recipient_id=None) or unicast chat message."""
    payload: dict[str, Any] = {
        "type": "message",
        "sender_id": sender_id,
        "sender_name": sender_name,
        "recipient_id": recipient_id,
        "message": message,
        "timestamp": timestamp if timestamp is not None else utc_now_iso(),
    }
    if message_id is not None:
        payload["message_id"] = message_id
    return validate_message(payload)


def build_user_list(
    users: list[dict[str, str]],
    timestamp: str | None = None,
) -> dict[str, Any]:
    """Build a validated active user_list message ({client_id, sender_name, role})."""
    return validate_message(
        {
            "type": "user_list",
            "users": users,
            "timestamp": timestamp if timestamp is not None else utc_now_iso(),
        }
    )


def build_kick(
    target_id: str,
    reason: str | None = None,
    timestamp: str | None = None,
) -> dict[str, Any]:
    """Build a validated administrator-only kick command."""
    payload: dict[str, Any] = {
        "type": "kick",
        "target_id": target_id,
        "timestamp": timestamp if timestamp is not None else utc_now_iso(),
    }
    if reason is not None:
        payload["reason"] = reason
    return validate_message(payload)


def build_system_event(
    event: str,
    message: str,
    client_id: str | None = None,
    sender_name: str | None = None,
    timestamp: str | None = None,
) -> dict[str, Any]:
    """Build a validated system lifecycle event ('joined', 'left', 'kicked', 'server_shutdown')."""
    payload: dict[str, Any] = {
        "type": "system",
        "event": event,
        "message": message,
        "timestamp": timestamp if timestamp is not None else utc_now_iso(),
    }
    if client_id is not None:
        payload["client_id"] = client_id
    if sender_name is not None:
        payload["sender_name"] = sender_name
    return validate_message(payload)


def build_disconnect(timestamp: str | None = None) -> dict[str, Any]:
    """Build a validated graceful disconnect message."""
    payload: dict[str, Any] = {"type": "disconnect"}
    if timestamp is not None:
        payload["timestamp"] = timestamp
    return validate_message(payload)


def build_error(
    code: str,
    message: str,
    timestamp: str | None = None,
) -> dict[str, Any]:
    """Build a validated server-to-client error response."""
    return validate_message(
        {
            "type": "error",
            "code": code,
            "message": message,
            "timestamp": timestamp if timestamp is not None else utc_now_iso(),
        }
    )

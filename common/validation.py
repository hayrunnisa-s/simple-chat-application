"""Shared input, schema validation, and salted SHA-256 auth helpers (Owner: Member 2).

Implements validation and RBAC credential verification rules defined in
docs/PROTOCOL_CONTRACT.md (v1.2). All validation failures raise ProtocolError
with a standardized ErrorCode.
"""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from config import (
    ALLOWED_ROLES as CONFIG_ALLOWED_ROLES,
    DEMO_ACCOUNTS,
    MAX_MESSAGE_LENGTH,
    MAX_PASSWORD_LENGTH,
    MAX_USERNAME_LENGTH,
)


ALLOWED_MESSAGE_TYPES: frozenset[str] = frozenset(
    {"join", "welcome", "message", "user_list", "system", "disconnect", "error", "kick"}
)

ALLOWED_SYSTEM_EVENTS: frozenset[str] = frozenset(
    {"joined", "left", "kicked", "server_shutdown"}
)

ALLOWED_ROLES: frozenset[str] = frozenset(CONFIG_ALLOWED_ROLES)


class ErrorCode:
    """Standardized protocol, validation, and security error codes."""

    INVALID_ENCODING = "INVALID_ENCODING"
    FRAME_TOO_LARGE = "FRAME_TOO_LARGE"
    MALFORMED_JSON = "MALFORMED_JSON"
    UNKNOWN_TYPE = "UNKNOWN_TYPE"
    INVALID_PAYLOAD = "INVALID_PAYLOAD"
    EMPTY_MESSAGE = "EMPTY_MESSAGE"
    INVALID_USERNAME = "INVALID_USERNAME"
    INVALID_RECIPIENT = "INVALID_RECIPIENT"
    NOT_REGISTERED = "NOT_REGISTERED"
    AUTH_FAILED = "AUTH_FAILED"
    FORBIDDEN = "FORBIDDEN"


class ProtocolError(ValueError):
    """Raised when an incoming frame or payload violates the protocol contract."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message


def _validate_optional_str(
    value: Any,
    field_name: str,
    *,
    allow_empty: bool = False,
) -> str | None:
    """Validate an optional string field (None or str)."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            f"Field '{field_name}' must be a string or null.",
        )
    cleaned = value.strip()
    if not allow_empty and not cleaned:
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            f"Field '{field_name}' cannot be empty when provided.",
        )
    return cleaned


def _validate_required_nonempty_str(value: Any, field_name: str) -> str:
    """Validate a required non-empty string field."""
    if not isinstance(value, str) or not value.strip():
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            f"Field '{field_name}' must be a non-empty string.",
        )
    return value.strip()


def validate_username(username: Any) -> str:
    """Validate and normalize an account/display username.

    Control characters (such as newlines/tabs) are rejected.
    """
    if not isinstance(username, str):
        raise ProtocolError(
            ErrorCode.INVALID_USERNAME,
            "Username must be a string.",
        )
    cleaned = username.strip()
    if not cleaned:
        raise ProtocolError(
            ErrorCode.INVALID_USERNAME,
            "Username cannot be empty or whitespace-only.",
        )
    if len(cleaned) > MAX_USERNAME_LENGTH:
        raise ProtocolError(
            ErrorCode.INVALID_USERNAME,
            f"Username exceeds maximum length of {MAX_USERNAME_LENGTH} characters.",
        )
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in cleaned):
        raise ProtocolError(
            ErrorCode.INVALID_USERNAME,
            "Username cannot contain control characters.",
        )
    return cleaned


def validate_password(password: Any) -> str:
    """Validate a login password string (non-empty, length-bounded, no control chars)."""
    if not isinstance(password, str) or not password:
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            "Field 'password' must be a non-empty string.",
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            f"Field 'password' exceeds maximum length of {MAX_PASSWORD_LENGTH} characters.",
        )
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in password):
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            "Field 'password' cannot contain control characters.",
        )
    return password


def validate_role(role: Any) -> str:
    """Validate a server-assigned RBAC role ('administrator', 'manager', 'viewer')."""
    if not isinstance(role, str) or role not in ALLOWED_ROLES:
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            f"Field 'role' must be one of {sorted(ALLOWED_ROLES)}.",
        )
    return role


def hash_password(password: str, salt: str) -> str:
    """Compute a salted SHA-256 hex digest using Python's standard library hashlib."""
    if not isinstance(password, str) or not isinstance(salt, str):
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            "Password and salt must be strings.",
        )
    return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


def verify_credentials(
    username: Any,
    password: Any,
    accounts: dict[str, dict[str, str]] | None = None,
) -> str | None:
    """Verify (username, password) against salted SHA-256 account records.

    Uses hmac.compare_digest for constant-time hash comparison.
    Returns the verified RBAC role ('administrator' | 'manager' | 'viewer')
    on success, or None if authentication fails.
    """
    if not isinstance(username, str) or not isinstance(password, str):
        return None
    cleaned_user = username.strip()
    if not cleaned_user or not password:
        return None

    table = DEMO_ACCOUNTS if accounts is None else accounts
    record = table.get(cleaned_user)
    if not isinstance(record, dict):
        return None

    salt = record.get("salt")
    expected_hash = record.get("password_hash")
    role = record.get("role")
    if not (isinstance(salt, str) and isinstance(expected_hash, str) and role in ALLOWED_ROLES):
        return None

    computed_hash = hash_password(password, salt)
    if hmac.compare_digest(computed_hash, expected_hash):
        return role
    return None


def validate_message_text(text: Any) -> str:
    """Validate chat message text content.

    Rejects non-strings, empty/whitespace-only messages, and messages
    exceeding config.MAX_MESSAGE_LENGTH.
    """
    if not isinstance(text, str):
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            "Field 'message' must be a string.",
        )
    if not text.strip():
        raise ProtocolError(
            ErrorCode.EMPTY_MESSAGE,
            "Message cannot be empty or whitespace-only.",
        )
    if len(text) > MAX_MESSAGE_LENGTH:
        raise ProtocolError(
            ErrorCode.EMPTY_MESSAGE,
            f"Message exceeds maximum length of {MAX_MESSAGE_LENGTH} characters.",
        )
    return text


def validate_host_port(host: Any, port: Any) -> tuple[str, int]:
    """Validate server host/IP string and TCP port number (1-65535)."""
    if not isinstance(host, str) or not host.strip():
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            "Server host must be a non-empty string.",
        )
    cleaned_host = host.strip()
    if any(ch.isspace() for ch in cleaned_host):
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            "Server host cannot contain whitespace.",
        )

    if isinstance(port, bool):
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            "Port must be an integer between 1 and 65535.",
        )
    if isinstance(port, str):
        port_str = port.strip()
        if not port_str.isdigit():
            raise ProtocolError(
                ErrorCode.INVALID_PAYLOAD,
                "Port must be an integer between 1 and 65535.",
            )
        port_num = int(port_str)
    elif isinstance(port, int):
        port_num = port
    else:
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            "Port must be an integer between 1 and 65535.",
        )

    if not (1 <= port_num <= 65535):
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            "Port must be between 1 and 65535.",
        )
    return cleaned_host, port_num


def _validate_recipient_id(recipient_id: Any) -> str | None:
    """Validate recipient_id: None for broadcast, or non-empty string for unicast."""
    if recipient_id is None:
        return None
    if not isinstance(recipient_id, str):
        raise ProtocolError(
            ErrorCode.INVALID_PAYLOAD,
            "Field 'recipient_id' must be a string or null.",
        )
    cleaned = recipient_id.strip()
    if not cleaned:
        raise ProtocolError(
            ErrorCode.INVALID_RECIPIENT,
            "Unicast 'recipient_id' cannot be an empty string; use null for broadcast.",
        )
    return cleaned


def validate_message(payload: Any) -> dict[str, Any]:
    """Validate a decoded protocol message dictionary against docs/PROTOCOL_CONTRACT.md (v1.2).

    Returns a normalized copy of the validated message dictionary.
    Raises ProtocolError on any schema or type violation.
    """
    if not isinstance(payload, dict):
        raise ProtocolError(
            ErrorCode.MALFORMED_JSON,
            "Protocol message must be a JSON object.",
        )

    msg_type = payload.get("type")
    if not isinstance(msg_type, str) or msg_type not in ALLOWED_MESSAGE_TYPES:
        raise ProtocolError(
            ErrorCode.UNKNOWN_TYPE,
            f"Unsupported or missing message type: {msg_type!r}.",
        )

    if msg_type == "join":
        sender_name = validate_username(payload.get("sender_name"))
        password = validate_password(payload.get("password"))
        return {
            "type": "join",
            "sender_name": sender_name,
            "password": password,
        }

    if msg_type == "welcome":
        client_id = _validate_required_nonempty_str(payload.get("client_id"), "client_id")
        sender_name = validate_username(payload.get("sender_name"))
        role = validate_role(payload.get("role"))
        timestamp = _validate_optional_str(payload.get("timestamp"), "timestamp")
        result: dict[str, Any] = {
            "type": "welcome",
            "client_id": client_id,
            "sender_name": sender_name,
            "role": role,
        }
        if timestamp is not None:
            result["timestamp"] = timestamp
        return result

    if msg_type == "message":
        text = validate_message_text(payload.get("message"))
        if "recipient_id" not in payload:
            raise ProtocolError(
                ErrorCode.INVALID_PAYLOAD,
                "Field 'recipient_id' is required (use null for broadcast or an active client_id for unicast).",
            )
        recipient_id = _validate_recipient_id(payload["recipient_id"])
        sender_id = _validate_optional_str(payload.get("sender_id"), "sender_id")
        sender_name = _validate_optional_str(payload.get("sender_name"), "sender_name")
        timestamp = _validate_optional_str(payload.get("timestamp"), "timestamp")
        message_id = _validate_optional_str(payload.get("message_id"), "message_id")
        result = {
            "type": "message",
            "sender_id": sender_id,
            "sender_name": sender_name,
            "recipient_id": recipient_id,
            "message": text,
        }
        if timestamp is not None:
            result["timestamp"] = timestamp
        if message_id is not None:
            result["message_id"] = message_id
        return result

    if msg_type == "user_list":
        users = payload.get("users")
        if not isinstance(users, list):
            raise ProtocolError(
                ErrorCode.INVALID_PAYLOAD,
                "Field 'users' must be a list of client entries.",
            )
        normalized_users: list[dict[str, str]] = []
        for entry in users:
            if not isinstance(entry, dict):
                raise ProtocolError(
                    ErrorCode.INVALID_PAYLOAD,
                    "Each entry in 'users' must be a JSON object.",
                )
            cid = _validate_required_nonempty_str(entry.get("client_id"), "users[].client_id")
            sname = validate_username(entry.get("sender_name"))
            role = validate_role(entry.get("role"))
            normalized_users.append({"client_id": cid, "sender_name": sname, "role": role})

        timestamp = _validate_optional_str(payload.get("timestamp"), "timestamp")
        result = {
            "type": "user_list",
            "users": normalized_users,
        }
        if timestamp is not None:
            result["timestamp"] = timestamp
        return result

    if msg_type == "kick":
        raw_target = payload.get("target_id")
        if not isinstance(raw_target, str):
            raise ProtocolError(
                ErrorCode.INVALID_PAYLOAD,
                "Field 'target_id' must be a non-empty string.",
            )
        target_id = raw_target.strip()
        if not target_id:
            raise ProtocolError(
                ErrorCode.INVALID_RECIPIENT,
                "Field 'target_id' cannot be empty.",
            )
        reason = _validate_optional_str(payload.get("reason"), "reason")
        timestamp = _validate_optional_str(payload.get("timestamp"), "timestamp")
        result = {
            "type": "kick",
            "target_id": target_id,
        }
        if reason is not None:
            result["reason"] = reason
        if timestamp is not None:
            result["timestamp"] = timestamp
        return result

    if msg_type == "system":
        event = payload.get("event")
        if not isinstance(event, str) or event not in ALLOWED_SYSTEM_EVENTS:
            raise ProtocolError(
                ErrorCode.INVALID_PAYLOAD,
                f"Field 'event' must be one of {sorted(ALLOWED_SYSTEM_EVENTS)}.",
            )
        text = _validate_required_nonempty_str(payload.get("message"), "message")
        client_id = _validate_optional_str(payload.get("client_id"), "client_id")
        sender_name = _validate_optional_str(payload.get("sender_name"), "sender_name")
        timestamp = _validate_optional_str(payload.get("timestamp"), "timestamp")
        result = {
            "type": "system",
            "event": event,
            "message": text,
        }
        if client_id is not None:
            result["client_id"] = client_id
        if sender_name is not None:
            result["sender_name"] = sender_name
        if timestamp is not None:
            result["timestamp"] = timestamp
        return result

    if msg_type == "disconnect":
        timestamp = _validate_optional_str(payload.get("timestamp"), "timestamp")
        result = {"type": "disconnect"}
        if timestamp is not None:
            result["timestamp"] = timestamp
        return result

    # msg_type == "error"
    code = _validate_required_nonempty_str(payload.get("code"), "code")
    text = _validate_required_nonempty_str(payload.get("message"), "message")
    timestamp = _validate_optional_str(payload.get("timestamp"), "timestamp")
    result = {
        "type": "error",
        "code": code,
        "message": text,
    }
    if timestamp is not None:
        result["timestamp"] = timestamp
    return result

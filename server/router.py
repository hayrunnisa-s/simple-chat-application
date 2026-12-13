"""Message routing logic for COME413 Group 6 chat server."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from common.protocol import build_chat_message, build_error, utc_now_iso
from common.validation import ErrorCode

ActiveClientsSnapshot = dict[str, dict[str, str]]


@dataclass(frozen=True)
class RoutingResult:
    """Result of routing a validated client chat message."""

    deliveries: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    error_for_sender: dict[str, Any] | None = None


def route_message(
    sender_id: str,
    message: dict[str, Any],
    active_clients: ActiveClientsSnapshot,
) -> RoutingResult:
    """Route a chat message using a snapshot of active clients."""
    if not isinstance(message, dict):
        return RoutingResult(
            deliveries=[],
            error_for_sender=build_error(
                ErrorCode.INVALID_PAYLOAD,
                "Message payload must be a JSON object.",
            ),
        )

    if sender_id not in active_clients:
        return RoutingResult(
            deliveries=[],
            error_for_sender=build_error(
                ErrorCode.NOT_REGISTERED,
                f"Sender '{sender_id}' is not registered in active clients.",
            ),
        )

    sender_info = active_clients[sender_id]
    if sender_info.get("role") == "viewer":
        return RoutingResult(
            deliveries=[],
            error_for_sender=build_error(
                ErrorCode.FORBIDDEN,
                "Viewer role is read-only and cannot send messages.",
            ),
        )

    if "recipient_id" not in message:
        return RoutingResult(
            deliveries=[],
            error_for_sender=build_error(
                ErrorCode.INVALID_PAYLOAD,
                "Missing required 'recipient_id' field.",
            ),
        )

    recipient_id = message["recipient_id"]
    if recipient_id is not None and (not isinstance(recipient_id, str) or not recipient_id.strip()):
        return RoutingResult(
            deliveries=[],
            error_for_sender=build_error(
                ErrorCode.INVALID_RECIPIENT,
                "Target 'recipient_id' must be None for broadcast or a non-empty client ID.",
            ),
        )

    if isinstance(recipient_id, str) and recipient_id == sender_id:
        return RoutingResult(
            deliveries=[],
            error_for_sender=build_error(
                ErrorCode.INVALID_RECIPIENT,
                "Cannot send a unicast message to yourself.",
            ),
        )

    raw_text = message.get("message")
    if not isinstance(raw_text, str) or not raw_text:
        return RoutingResult(
            deliveries=[],
            error_for_sender=build_error(
                ErrorCode.INVALID_PAYLOAD,
                "Message text must be a non-empty string.",
            ),
        )

    raw_ts = message.get("timestamp")
    timestamp = raw_ts if isinstance(raw_ts, str) and raw_ts.strip() else utc_now_iso()
    sender_name = sender_info.get("sender_name") or sender_id
    message_id = message.get("message_id") if isinstance(message.get("message_id"), str) else None

    if recipient_id is None:
        deliveries: list[tuple[str, dict[str, Any]]] = []
        for target_id in active_clients:
            if target_id == sender_id:
                continue
            outgoing = build_chat_message(
                message=raw_text,
                sender_id=sender_id,
                sender_name=sender_name,
                recipient_id=None,
                timestamp=timestamp,
                message_id=message_id,
            )
            deliveries.append((target_id, outgoing))
        return RoutingResult(deliveries=deliveries, error_for_sender=None)

    if recipient_id not in active_clients:
        return RoutingResult(
            deliveries=[],
            error_for_sender=build_error(
                ErrorCode.INVALID_RECIPIENT,
                f"Recipient '{recipient_id}' is not currently online.",
            ),
        )

    outgoing_unicast = build_chat_message(
        message=raw_text,
        sender_id=sender_id,
        sender_name=sender_name,
        recipient_id=recipient_id,
        timestamp=timestamp,
        message_id=message_id,
    )
    return RoutingResult(
        deliveries=[(recipient_id, outgoing_unicast)],
        error_for_sender=None,
    )

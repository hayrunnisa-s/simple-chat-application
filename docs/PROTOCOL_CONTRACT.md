# Protocol Contract & Module Interface Specification
**Project:** Simple Chat Application (COME413 — Group 6, Phase II)  
**Contract Version:** v1.1 (incorporating Gate 2 reviews from Members 3, 4, 5, and 6)  
**Draft Owner:** Member 2 (`@hayrunnisa-s`)  
**Required Reviewers (Gate 2):** Member 3 (`@omer-baydar`), Member 4 (`@ysmnnstk-cpu`), Member 5 (`@yigithanyildiz`), Member 6 (`@ebruisik474-tech`)  
**Status:** Ready for Final Gate 2 Freeze (Issue #2)

> **Change Management Rule:** Once frozen at Gate 2, no module may silently alter field names, message types, framing rules, or error codes. Any subsequent change to this contract or `common/*` requires a GitHub Issue and PR approval from at least **two** technical reviewers.

---

## 1. Fixed Transport & Framing Rules

1. **Transport:** TCP stream sockets (`socket.AF_INET`, `socket.SOCK_STREAM`).
2. **Encoding:** UTF-8 (`"utf-8"`). Invalid UTF-8 sequences are rejected cleanly (`INVALID_ENCODING`).
3. **Wire Format:** Each message is a **single-line JSON object** serialized with no embedded raw newlines, terminated by a single newline byte `\n` (`0x0A`).
   - Serialized bytes: `json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"`
4. **Maximum Frame Size (`MAX_LINE_BYTES = 16384`):**
   - **`MAX_LINE_BYTES` (`16,384` bytes) INCLUDES the terminating `\n` byte.**
   - Therefore, any valid encoded wire frame has total length `<= 16384` bytes (payload bytes before `\n` `<= 16383` bytes).
   - Pending buffered bytes with no `\n` reaching `>= MAX_LINE_BYTES` cannot form a valid frame even with a trailing `\n`, so `FrameBuffer` immediately clears the oversized tail and raises `ProtocolError("FRAME_TOO_LARGE", ...)`.
5. **Stream Buffering (TCP Framing):**
   - Receivers MUST maintain one `FrameBuffer` instance per TCP connection.
   - A single `recv()` may contain a **partial** JSON line (buffered until `\n`) or **multiple** JSON lines separated by `\n` (split and returned in FIFO order). *(Covers TC-09.)*
   - Empty lines (`b"\n"` or `b"\r\n"`) are ignored cleanly by `FrameBuffer`.
   - Server handlers MUST use `FrameBuffer.feed_raw(chunk)` and decode each complete line individually with `decode_line(raw)` so that a single corrupted line produces an error response while subsequent valid frames in the same TCP chunk are still processed.
6. **Transmission:** Complete encoded frames MUST be sent using `sock.sendall(...)` protected by that client connection's dedicated `send_lock`.

---

## 2. Identity, Registration Lifecycle, and Routing Rules

1. **Server-Assigned Connection ID:** Every accepted client socket receives a unique, monotonic server-assigned ID (e.g., `"client-1"`, `"client-2"`).
2. **Unified Display Name Field (`sender_name`):**
   - For consistency across all protocol messages (`join`, `welcome`, `message`, `user_list`, `system`), the display name field is always named **`sender_name`**.
   - Display names are user-visible labels only, NOT unique identifiers and NOT authentication credentials.
3. **Registration & Handshake Order (Server Guarantee):**
   - Before registering via `join`, any chat `message` from that connection is rejected by `server/client_handler.py` with `error(code="NOT_REGISTERED")` before invoking `server/router.py`.
   - On a valid first `join`, the server guarantees the following exact order:
     1. Send `welcome` to the newly registered client first (no other thread may send chat messages to this client prior to `welcome` — e.g., by sending `welcome` while holding the new client's `send_lock` or before exposing the client to broadcast delivery).
     2. Send `user_list` (which **includes the newly joined client itself** alongside all other active clients) to the newly joined client and to all other active clients, plus the optional `system(event="joined")` notice.
   - **Duplicate `join` on an already registered connection:** Rejected with `error(code="INVALID_PAYLOAD", message="Client is already registered.")`; the existing connection **remains open**.
4. **Server & Router Authority Over Sender Identity (Phase I, Section 3.5):**
   - `server/router.py` MUST NOT trust `sender_id` or `sender_name` supplied by a client payload.
   - Using the server-verified `sender_id` and the active-client snapshot passed by the server, `server/router.py` overwrites `sender_id` and `sender_name` and populates `timestamp` via `utc_now_iso()` if missing.
5. **Routing Rules (`server/router.py`):**
   - **Broadcast (`recipient_id is None`):** Delivered once to every active registered client **except** the sender. If the sender is the only connected client, this is **not an error** — `route_message()` returns an empty delivery list (`deliveries=[]`, `error_for_sender=None`).
   - **Unicast (`recipient_id` is a non-empty string):**
     - If `recipient_id == sender_id` (**self-unicast**): rejected with `error(code="INVALID_RECIPIENT", ...)`.
     - If `recipient_id` is empty/whitespace (`""` or `"   "`): rejected with `error(code="INVALID_RECIPIENT", ...)`.
     - If `recipient_id` is not in the active snapshot (offline/unknown): rejected with `error(code="INVALID_RECIPIENT", ...)`. **NEVER falls back to broadcast.**
     - Otherwise, delivered **only** to that exact active `client_id`.
   - **No Server Echo to Sender:** The server does **not** echo broadcast or unicast messages back to the sender. The client GUI (`client/gui.py`) MUST render outgoing messages locally once validated and handed off to `client/network.py`.
6. **Locking & Failure Isolation on Server Send (TC-06):**
   - `server/server.py` acquires the global registry lock ONLY long enough to take a lightweight snapshot (`dict[str, str]`: `{client_id: sender_name}`) or look up connection handles, then releases the global lock **before** performing any socket I/O.
   - Every outgoing frame sent to a given client socket MUST acquire that client's per-connection `send_lock`.
   - If sending to one recipient fails during broadcast/delivery, the server triggers idempotent (single-execution) cleanup for that failed client and **continues delivering** to all remaining unaffected recipients.

---

## 3. Canonical Wire Message Schemas

All wire messages are JSON objects containing a required string `"type"` field. Timestamps use ISO-8601 UTC strings (e.g., `"2026-12-09T18:00:00Z"`).

### 3.1 `join` (Client → Server)
Sent immediately after TCP connection is established to register a display name.
```json
{
  "type": "join",
  "sender_name": "Alice"
}
```
- `sender_name`: required non-empty trimmed string (`1..32` chars, no ASCII control characters).

### 3.2 `welcome` (Server → Client)
Sent by server first to confirm registration and assign the unique connection ID.
```json
{
  "type": "welcome",
  "client_id": "client-1",
  "sender_name": "Alice",
  "timestamp": "2026-12-09T18:00:00Z"
}
```

### 3.3 `message` (Client → Server and Server → Client)
Matches the Phase II Handbook canonical schema:
```json
{
  "type": "message",
  "sender_id": "client-1",
  "sender_name": "Alice",
  "recipient_id": null,
  "message": "Hello",
  "timestamp": "2026-12-09T18:00:00Z",
  "message_id": "optional-client-or-test-id"
}
```
- `sender_id`: `null` or omitted when sent by client (overwritten by router from verified connection ID); non-empty string when forwarded by server.
- `sender_name`: `null` or omitted when sent by client (overwritten by router from active snapshot); non-empty string when forwarded by server.
- `recipient_id`: `null` for broadcast, or exact active `client_id` string for unicast.
- `message`: required non-empty string after trimming (`1..2000` chars).
- `timestamp`: optional ISO-8601 string (router fills via `utc_now_iso()` if omitted).
- `message_id`: optional non-empty string (used by Members 7, 8, 9 for automated delivery verification and latency measurement).

### 3.4 `user_list` (Server → Client)
Sent immediately after `welcome` and whenever a client joins or disconnects. **Includes all currently active clients (including the receiving client itself).** The GUI filters out the client's own `client_id` from the unicast target selector.
```json
{
  "type": "user_list",
  "users": [
    {"client_id": "client-1", "sender_name": "Alice"},
    {"client_id": "client-2", "sender_name": "Bob"}
  ],
  "timestamp": "2026-12-09T18:00:01Z"
}
```

### 3.5 `system` (Server → Client)
Informational lifecycle notice (`"joined"`, `"left"`, `"server_shutdown"`).
```json
{
  "type": "system",
  "event": "joined",
  "client_id": "client-2",
  "sender_name": "Bob",
  "message": "Bob (client-2) joined the chat.",
  "timestamp": "2026-12-09T18:00:01Z"
}
```

### 3.6 `disconnect` (Client → Server)
Optional graceful disconnect notification before closing socket.
```json
{
  "type": "disconnect"
}
```

### 3.7 `error` (Server → Client)
Returned on validation failure, unknown message type, or offline/invalid unicast recipient.
```json
{
  "type": "error",
  "code": "INVALID_RECIPIENT",
  "message": "Target recipient 'client-9' is not connected.",
  "timestamp": "2026-12-09T18:00:02Z"
}
```

---

## 4. Standard Error Codes & Connection Action Matrix

This table defines whether the server keeps the connection open (GUI shows a warning/notification) or closes the connection after sending the error (GUI returns to the connection view).

| Code | Meaning | Server Connection Action | Expected GUI Behavior |
|---|---|---|---|
| `INVALID_USERNAME` | Invalid `sender_name` during initial `join` | Send `error` and **CLOSE** connection | Display error and return to connection screen |
| `FRAME_TOO_LARGE` | Incoming line reached/exceeded `MAX_LINE_BYTES` (incl. `\n`) | Send `error` (best effort) and **CLOSE** connection | Display error and return to connection screen |
| `INVALID_ENCODING` | Completed line contained invalid UTF-8 bytes | Send `error`, **KEEP OPEN** (continue next frames) | Show warning/error notice; stay connected |
| `MALFORMED_JSON` | Completed line was not valid JSON object | Send `error`, **KEEP OPEN** (continue next frames) | Show warning/error notice; stay connected |
| `UNKNOWN_TYPE` | Missing or unsupported `"type"` | Send `error`, **KEEP OPEN** | Show warning/error notice; stay connected |
| `INVALID_PAYLOAD` | Missing/invalid field type, or duplicate `join` on registered connection | Send `error`, **KEEP OPEN** | Show warning/error notice; stay connected |
| `EMPTY_MESSAGE` | Empty/whitespace-only or oversized chat text | Send `error`, **KEEP OPEN** | Show warning/error notice; stay connected |
| `INVALID_RECIPIENT` | Offline, unknown, empty (`""`), or self (`recipient_id == sender_id`) unicast target | Send `error`, **KEEP OPEN** (never broadcast) | Show delivery-failure error; stay connected |
| `NOT_REGISTERED` | Chat `message` sent before completing `join` | Send `error`, **KEEP OPEN** (client may still `join`) | Show error notice |

*(Unexpected socket errors or server shutdown close the connection and emit a client-local `status: disconnected` event to the GUI.)*

---

## 5. `common/protocol.py` & `common/validation.py` Public API (Member 2)

Members 3, 4, and 6 **MUST** use these functions instead of implementing separate JSON or newline framing logic.

### Exceptions & Constants
```python
ALLOWED_MESSAGE_TYPES: frozenset[str] = frozenset(
    {"join", "welcome", "message", "user_list", "system", "disconnect", "error"}
)

ALLOWED_SYSTEM_EVENTS: frozenset[str] = frozenset(
    {"joined", "left", "server_shutdown"}
)

class ErrorCode:
    INVALID_ENCODING = "INVALID_ENCODING"
    FRAME_TOO_LARGE = "FRAME_TOO_LARGE"
    MALFORMED_JSON = "MALFORMED_JSON"
    UNKNOWN_TYPE = "UNKNOWN_TYPE"
    INVALID_PAYLOAD = "INVALID_PAYLOAD"
    EMPTY_MESSAGE = "EMPTY_MESSAGE"
    INVALID_USERNAME = "INVALID_USERNAME"
    INVALID_RECIPIENT = "INVALID_RECIPIENT"
    NOT_REGISTERED = "NOT_REGISTERED"

class ProtocolError(ValueError):
    code: str
    message: str
```

### Core Encoding, Decoding, and Framing (`common/protocol.py`)
```python
def utc_now_iso() -> str: ...
def encode_message(payload: dict) -> bytes: ...
def decode_line(raw_line: bytes | bytearray) -> dict: ...

class FrameBuffer:
    def __init__(self, max_line_bytes: int = MAX_LINE_BYTES) -> None: ...
    def feed_raw(self, chunk: bytes | bytearray) -> list[bytes]: ...
    def feed(self, chunk: bytes | bytearray) -> list[dict]: ...
    def has_pending_data(self) -> bool: ...
    def clear(self) -> None: ...
```
- `MAX_LINE_BYTES` includes the trailing `\n` byte across `encode_message`, `decode_line`, and `FrameBuffer`.
- `FrameBuffer.feed_raw(chunk)` extracts complete raw lines (without `\r\n` / `\n`) so `server/client_handler.py` can decode each frame independently with `try: msg = decode_line(raw) except ProtocolError as e: ...`.

### Message Builder & Validation Helpers
```python
def build_join(sender_name: str) -> dict: ...
def build_welcome(client_id: str, sender_name: str, timestamp: str | None = None) -> dict: ...
def build_chat_message(
    message: str,
    sender_id: str | None = None,
    sender_name: str | None = None,
    recipient_id: str | None = None,
    timestamp: str | None = None,
    message_id: str | None = None,
) -> dict: ...
def build_user_list(users: list[dict[str, str]], timestamp: str | None = None) -> dict: ...
def build_system_event(
    event: str,
    message: str,
    client_id: str | None = None,
    sender_name: str | None = None,
    timestamp: str | None = None,
) -> dict: ...
def build_disconnect(timestamp: str | None = None) -> dict: ...
def build_error(code: str, message: str, timestamp: str | None = None) -> dict: ...

def validate_username(username: str) -> str: ...
def validate_message_text(text: str) -> str: ...
def validate_host_port(host: str, port: int | str) -> tuple[str, int]: ...
def validate_message(payload: dict) -> dict: ...
```

---

## 6. Cross-Module Interfaces (Server ↔ Router & Network ↔ GUI)

### 6.1 Server (`server/server.py`, `server/client_handler.py`) ↔ Router (`server/router.py`)
`server/router.py` is **pure (no socket I/O, no registry locks)**.

```python
from dataclasses import dataclass, field
from typing import Any

# Lightweight snapshot created by Member 3 under global registry lock,
# then passed to router after releasing the lock:
ActiveClientsSnapshot = dict[str, str]  # {client_id: sender_name}

@dataclass(frozen=True)
class RoutingResult:
    deliveries: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    error_for_sender: dict[str, Any] | None = None

def route_message(
    sender_id: str,
    message: dict[str, Any],
    active_clients: ActiveClientsSnapshot,
) -> RoutingResult: ...
```
- **Precondition:** `server/client_handler.py` checks registration (`NOT_REGISTERED`) before calling `route_message()`.
- **Router behavior:**
  - Looks up `sender_name = active_clients[sender_id]` (if `sender_id` is absent, returns `error_for_sender=build_error(ErrorCode.NOT_REGISTERED, ...)`).
  - Builds normalized outgoing `message` dict with authoritative `sender_id`, `sender_name`, and `timestamp` (filling via `utc_now_iso()` if absent), preserving optional `message_id`.
  - Broadcast (`recipient_id is None`): `deliveries = [(cid, outgoing) for cid in active_clients if cid != sender_id]`, `error_for_sender = None` (empty list if sender is the sole client).
  - Unicast (`recipient_id` set): if `recipient_id == sender_id` or `recipient_id not in active_clients`, returns `RoutingResult(deliveries=[], error_for_sender=build_error(ErrorCode.INVALID_RECIPIENT, ...))`; otherwise `RoutingResult(deliveries=[(recipient_id, outgoing)], error_for_sender=None)`.
- **Server delivery:** Iterates `result.deliveries` (or sends `result.error_for_sender` back to `sender_id`) using each target's per-connection `send_lock` with no global lock held; failed recipient sends trigger idempotent cleanup for that client while continuing delivery to remaining targets.

### 6.2 Client Networking (`client/network.py`) ↔ Tkinter GUI (`client/gui.py`)
All events passed from the background network thread (`client/network.py`) to the Tkinter main thread (`client/gui.py`) travel exclusively through a thread-safe `queue.Queue`.

1. **Server wire messages** (`welcome`, `message`, `user_list`, `system`, `error`): placed into the queue directly as decoded `dict` objects matching Section 3.
2. **Client-local connection state events** *(internal queue only, never sent over TCP)*:
   ```json
   {"type": "status", "state": "connecting"}
   {"type": "status", "state": "connected"}
   {"type": "status", "state": "disconnected", "detail": "optional-reason"}
   ```
3. **Client-local network/validation error events** *(internal queue only, never sent over TCP)*:
   ```json
   {"type": "local_error", "message": "Unable to connect to 127.0.0.1:5000 (Connection refused)."}
   ```

### 6.3 Module Responsibility Summary

| Module | Owner | Consumes | Provides / Guarantees |
|---|---|---|---|
| `common/protocol.py`, `common/validation.py` | Member 2 | `config.py` | Pure encoding/decoding/validation functions + per-connection `FrameBuffer`. |
| `server/server.py`, `server/client_handler.py` | Member 3 | `common.protocol`, `server.router` | Accept loop, thread-per-client, `NOT_REGISTERED` & duplicate-`join` checks, `welcome`→`user_list` ordering, per-connection `send_lock`, lock-free snapshot & I/O, idempotent disconnect cleanup, clean shutdown. |
| `server/router.py` | Member 6 | `common.protocol` | Pure `route_message(sender_id, message, active_clients) -> RoutingResult` enforcing sender overwrite, broadcast exclusion, empty broadcast, and unicast target/self validation. |
| `client/network.py` | Member 4 | `common.protocol`, `common.validation` | Background receive thread, connect/send/disconnect/reconnect lifecycle, pushes wire dicts + `status`/`local_error` events to `queue.Queue`. |
| `client/gui.py` | Member 5 | `client.network`, `common.validation` | Main-thread Tkinter UI polling `queue.Queue` (`root.after`), local echo of sent messages, recipient dropdown filtering own `client_id`, error vs disconnect handling per Section 4. |

---

## 7. Reference Test Examples (for Gate 2 Review & `tests/test_protocol.py`)

1. **Valid Broadcast Round-Trip:**
   - Input: `build_chat_message("Hello", sender_id="client-1", sender_name="Alice", recipient_id=None)`
   - Encoded wire ends with `b"\n"`, total length `<= MAX_LINE_BYTES`, contains no internal raw `\n`, decodes back with `recipient_id is None`.
2. **Unified `user_list` Round-Trip:**
   - `build_user_list([{"client_id": "client-1", "sender_name": "Alice"}])` encodes and decodes with `"sender_name"`.
3. **Partial & Combined TCP Frames (TC-09):**
   - `buf.feed_raw(b'{"type":"message","message":')` → `[]`
   - `buf.feed_raw(b'"Hi","recipient_id":null}\n')` → `[b'{"type":"message","message":"Hi","recipient_id":null}']`
   - `buf.feed_raw(line1 + line2)` → `[line1_stripped, line2_stripped]` in FIFO order.
4. **Exact `MAX_LINE_BYTES` Boundary (including `\n`):**
   - A wire frame of length `MAX_LINE_BYTES` (payload `MAX_LINE_BYTES - 1` + `b"\n"`) succeeds.
   - A wire frame of length `MAX_LINE_BYTES + 1` (or `MAX_LINE_BYTES` bytes without `\n`) raises `ProtocolError(code="FRAME_TOO_LARGE")`.
5. **Malformed JSON / Empty Message / Unknown Type / Empty Recipient (TC-11):**
   - `decode_line(b"{bad json")` → `ProtocolError(code="MALFORMED_JSON")`
   - `decode_line(b'{"type":"unknown"}')` → `ProtocolError(code="UNKNOWN_TYPE")`
   - `decode_line(b'{"type":"message","message":"   ","recipient_id":null}')` → `ProtocolError(code="EMPTY_MESSAGE")`
   - `decode_line(b'{"type":"message","message":"Hi","recipient_id":""}')` → `ProtocolError(code="INVALID_RECIPIENT")`
   - `decode_line(b'{"type":"message","message":"Hi","recipient_id":123}')` → `ProtocolError(code="INVALID_PAYLOAD")`

---

## 8. Gate 2 Approval Sign-Off (Issue #2)

- [x] Member 2 (`@hayrunnisa-s`) — Protocol / Coordination (v1.1 revised)
- [ ] Member 3 (`@omer-baydar`) — Server (final sign-off on v1.1)
- [x] Member 4 (`@ysmnnstk-cpu`) — Client Networking (approved v1.0; confirm Section 6.2 queue events)
- [ ] Member 5 (`@yigithanyildiz`) — Tkinter GUI (final sign-off on v1.1)
- [ ] Member 6 (`@ebruisik474-tech`) — Routing / Integration Coord (final sign-off on v1.1)

# Protocol Contract & Module Interface Specification
**Project:** Simple Chat Application (COME413 — Group 6, Phase II)  
**Contract Version:** v1.2 (Gate 2 v1.1 + Prof. Aburas Network Security / RBAC Access Control Addendum, Issue #18)  
**Draft Owner:** Member 2 (`@hayrunnisa-s`)  
**Required Reviewers:** Member 3 (`@omer-baydar`), Member 4 (`@ysmnnstk-cpu`), Member 5 (`@yigithanyildiz`), Member 6 (`@ebruisik474-tech`)  
**Status:** v1.1 Frozen (PR #17); v1.2 Security Addendum Ready for Quick Review (Issue #18)

> **Change Management Rule:** No module may silently alter field names, message types, framing rules, or error codes. Any change to this contract or `common/*` requires a GitHub Issue and PR approval from at least **two** technical reviewers.

---

## 1. Fixed Transport & Framing Rules

1. **Transport:** TCP stream sockets (`socket.AF_INET`, `socket.SOCK_STREAM`).
2. **Encoding:** UTF-8 (`"utf-8"`). Invalid UTF-8 sequences are rejected cleanly (`INVALID_ENCODING`).
3. **Wire Format:** Each message is a **single-line JSON object** serialized with no embedded raw newlines, terminated by a single newline byte `\n` (`0x0A`).
   - Serialized bytes: `json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"`
4. **Maximum Frame Size (`MAX_LINE_BYTES = 16384`):**
   - **`MAX_LINE_BYTES` (`16,384` bytes) INCLUDES the terminating `\n` byte.**
   - Therefore, any valid encoded wire frame has total length `<= 16384` bytes (payload bytes before `\n` `<= 16383` bytes).
   - Pending buffered bytes with no `\n` reaching `>= MAX_LINE_BYTES` immediately clear the oversized tail and raise `ProtocolError("FRAME_TOO_LARGE", ...)`.
5. **Stream Buffering (TCP Framing):**
   - Receivers MUST maintain one `FrameBuffer` instance per TCP connection.
   - A single `recv()` may contain a **partial** JSON line (buffered until `\n`) or **multiple** JSON lines separated by `\n` (split and returned in FIFO order). *(Covers TC-09.)*
   - Empty lines (`b"\n"` or `b"\r\n"`) are ignored cleanly by `FrameBuffer`.
   - Server handlers MUST use `FrameBuffer.feed_raw(chunk)` and decode each complete line individually with `decode_line(raw)` so that a single corrupted line produces an error response while subsequent valid frames in the same TCP chunk are still processed.
6. **Transmission:** Complete encoded frames MUST be sent using `sock.sendall(...)` protected by that client connection's dedicated `send_lock`.

---

## 2. Security, Authentication, Identity, and Routing Rules (Chapter 8 — Network Security)

Per Prof. Aburas's 2026-12-10 project update, the system enforces **Authentication** and **Role-Based Access Control (RBAC)** using Python's standard library (`hashlib`, `hmac`) with in-memory salted SHA-256 credentials (`config.DEMO_ACCOUNTS`, no external database).

1. **Authentication on `join`:**
   - Clients MUST send `{"type": "join", "sender_name": "<account>", "password": "<password>"}` as their first message after connecting.
   - The server verifies credentials via `common.protocol.verify_credentials(sender_name, password)` (salted SHA-256 + constant-time `hmac.compare_digest`).
   - **Invalid credentials:** Server sends `error(code="AUTH_FAILED", message="Invalid username or password.")` and **CLOSES** the connection.
   - **Demo accounts (`config.DEMO_ACCOUNTS`):**
     - `admin` / `admin123` → role: **`administrator`**
     - `manager1` / `manager123` → role: **`manager`**
     - `manager2` / `manager123` → role: **`manager`**
     - `viewer1` / `viewer123` → role: **`viewer`**
2. **Role-Based Access Control (RBAC — Least Privilege):**
   - Allowed roles: `ALLOWED_ROLES = frozenset({"administrator", "manager", "viewer"})`.
   - **`administrator`:** Can read messages, send broadcast & unicast `message`, and issue `kick` (`{"type": "kick", "target_id": "..."}`) to disconnect another active client.
   - **`manager`:** Can read messages and send broadcast & unicast `message`. Attempting `kick` is rejected with `error(code="FORBIDDEN")` (connection stays open).
   - **`viewer`:** **Read-only** — receives messages, `user_list`, and `system` notices, but **cannot send chat messages or `kick`**. Attempting either is rejected server-side with `error(code="FORBIDDEN")` (connection stays open).
3. **Server-Assigned Connection ID & Unified `sender_name`:**
   - Every authenticated TCP connection receives a unique monotonic server-assigned `client_id` (e.g., `"client-1"`, `"client-2"`).
   - All protocol messages consistently use **`sender_name`** for the user's display/account name (never `"username"`).
   - A client's `role` is always assigned by the server from `config.DEMO_ACCOUNTS` — clients can NEVER self-assert a role.
4. **Registration & Handshake Order (Server Guarantee):**
   - Before authenticating via `join`, any `message` or `kick` from that socket is rejected by `server/client_handler.py` with `error(code="NOT_REGISTERED")` before invoking `server/router.py`.
   - On a valid first `join`, the server guarantees:
     1. Send `welcome` (including server-assigned `client_id`, `sender_name`, and `role`) to the newly authenticated client first (no other thread may send chat messages to this client prior to `welcome`).
     2. Send `user_list` (including the newly joined client itself, with `client_id`, `sender_name`, and `role`) to all active clients, plus `system(event="joined")`.
   - **Duplicate `join` on an already authenticated connection:** Rejected with `error(code="INVALID_PAYLOAD", message="Client is already registered.")`; connection **remains open**.
5. **Server & Router Authority Over Sender Identity & Permissions:**
   - `server/router.py` MUST NOT trust client-supplied `sender_id` or `sender_name`.
   - Using the server-verified `sender_id` and `active_clients` snapshot (`{client_id: {"sender_name": ..., "role": ...}}`), `server/router.py`:
     - Rejects `role == "viewer"` with `error(code="FORBIDDEN", message="Viewer role is read-only and cannot send messages.")`.
     - Overwrites `sender_id` and `sender_name` from the snapshot and populates `timestamp` via `utc_now_iso()` if missing.
6. **Routing Rules (`server/router.py`):**
   - **Broadcast (`recipient_id is None`):** Delivered once to every active client **except** the sender. If the sender is the only connected client, this is **not an error** (`deliveries=[]`, `error_for_sender=None`).
   - **Unicast (`recipient_id` non-empty string):**
     - `recipient_id == sender_id` (self-unicast), empty `""`/`"   "`, or offline/unknown target → `error(code="INVALID_RECIPIENT")`. **NEVER falls back to broadcast.**
     - Otherwise, delivered **only** to that exact active `client_id`.
   - **No Server Echo to Sender:** Server does not echo sent messages back to the sender; GUI renders successfully sent outgoing messages locally.
7. **Admin `kick` Flow (`server/client_handler.py` / `server/server.py`):**
   - Only `role == "administrator"` may execute `kick`; any other role receives `error(code="FORBIDDEN")` (connection stays open).
   - If `target_id == sender_id` or `target_id` is not connected → `error(code="INVALID_RECIPIENT")` (connection stays open).
   - Otherwise, server sends `system(event="kicked", client_id=target_id, ...)` to the target, closes the target's socket, performs idempotent cleanup, and broadcasts `system(event="left", ...)` + updated `user_list` to remaining clients.
8. **Locking & Failure Isolation on Server Send (TC-06):**
   - Global registry lock is acquired ONLY to build the snapshot (`dict[str, dict[str, str]]`) or look up socket handles, then released **before** any socket I/O.
   - Every write to a client socket MUST acquire that client's per-connection `send_lock`.
   - Failed send to one recipient triggers idempotent (single-execution) cleanup for that client and **continues delivering** to remaining recipients.

---

## 3. Canonical Wire Message Schemas

All wire messages are JSON objects with a required `"type"` field. Timestamps use ISO-8601 UTC (`"2026-12-10T05:00:00Z"`).

### 3.1 `join` (Client → Server)
```json
{
  "type": "join",
  "sender_name": "admin",
  "password": "admin123"
}
```
- `sender_name`: required non-empty trimmed string (`1..32` chars, no ASCII control characters).
- `password`: required non-empty string (`1..64` chars, no ASCII control characters).

### 3.2 `welcome` (Server → Client)
```json
{
  "type": "welcome",
  "client_id": "client-1",
  "sender_name": "admin",
  "role": "administrator",
  "timestamp": "2026-12-10T05:00:00Z"
}
```

### 3.3 `message` (Client → Server and Server → Client)
```json
{
  "type": "message",
  "sender_id": "client-1",
  "sender_name": "admin",
  "recipient_id": null,
  "message": "Hello",
  "timestamp": "2026-12-10T05:00:00Z",
  "message_id": "optional-client-or-test-id"
}
```
- `recipient_id`: **required key** — must be explicitly `null` for broadcast, or an exact active `client_id` string for unicast. Omitting the `"recipient_id"` key is rejected with `INVALID_PAYLOAD` (never implicitly treated as broadcast).
- `message`: required non-empty trimmed text (`1..2000` chars).

### 3.4 `user_list` (Server → Client)
Sent immediately after `welcome` and on every join/leave/kick. **Includes the receiving client itself** and each client's server-verified `role`.
```json
{
  "type": "user_list",
  "users": [
    {"client_id": "client-1", "sender_name": "admin", "role": "administrator"},
    {"client_id": "client-2", "sender_name": "manager1", "role": "manager"},
    {"client_id": "client-3", "sender_name": "viewer1", "role": "viewer"}
  ],
  "timestamp": "2026-12-10T05:00:01Z"
}
```

### 3.5 `kick` (Client → Server, `administrator` only)
```json
{
  "type": "kick",
  "target_id": "client-3",
  "reason": "Removed by administrator",
  "timestamp": "2026-12-10T05:00:02Z"
}
```
- `target_id`: required non-empty active `client_id` string.
- `reason`: optional string.

### 3.6 `system` (Server → Client)
Informational lifecycle notice (`"joined"`, `"left"`, `"kicked"`, `"server_shutdown"`).
```json
{
  "type": "system",
  "event": "joined",
  "client_id": "client-2",
  "sender_name": "manager1",
  "message": "manager1 (manager, client-2) joined the chat.",
  "timestamp": "2026-12-10T05:00:01Z"
}
```

### 3.7 `disconnect` (Client → Server)
```json
{
  "type": "disconnect"
}
```

### 3.8 `error` (Server → Client)
```json
{
  "type": "error",
  "code": "FORBIDDEN",
  "message": "Viewer role is read-only and cannot send messages.",
  "timestamp": "2026-12-10T05:00:03Z"
}
```

---

## 4. Standard Error Codes & Connection Action Matrix

| Code | Meaning | Server Connection Action | Expected GUI Behavior |
|---|---|---|---|
| `AUTH_FAILED` | Wrong username or password during `join` | Send `error` and **CLOSE** connection | Show auth failure error; stay on / return to login screen |
| `INVALID_USERNAME` | Malformed `sender_name` during initial `join` | Send `error` and **CLOSE** connection | Show error; return to login screen |
| `FRAME_TOO_LARGE` | Incoming line reached/exceeded `MAX_LINE_BYTES` (incl. `\n`) | Send `error` (best effort) and **CLOSE** connection | Show error; return to login screen |
| `FORBIDDEN` | Role lacks permission (`viewer` sending message, non-`administrator` sending `kick`) | Send `error`, **KEEP OPEN** | Show permission denied notice; stay connected |
| `INVALID_ENCODING` | Completed line contained invalid UTF-8 bytes | Send `error`, **KEEP OPEN** (continue next frames) | Show warning/error notice; stay connected |
| `MALFORMED_JSON` | Completed line was not valid JSON object | Send `error`, **KEEP OPEN** (continue next frames) | Show warning/error notice; stay connected |
| `UNKNOWN_TYPE` | Missing or unsupported `"type"` | Send `error`, **KEEP OPEN** | Show warning/error notice; stay connected |
| `INVALID_PAYLOAD` | Missing/invalid field type, invalid password format, or duplicate `join` | Send `error`, **KEEP OPEN** | Show warning/error notice; stay connected |
| `EMPTY_MESSAGE` | Empty/whitespace-only or oversized chat text | Send `error`, **KEEP OPEN** | Show warning/error notice; stay connected |
| `INVALID_RECIPIENT` | Offline, unknown, empty (`""`), or self unicast/kick target | Send `error`, **KEEP OPEN** (never broadcast) | Show delivery/target error; stay connected |
| `NOT_REGISTERED` | `message` or `kick` sent before completing `join` | Send `error`, **KEEP OPEN** | Show error notice |

---

## 5. `common/protocol.py` & `common/validation.py` Public API (Member 2)

Members 3, 4, and 6 **MUST** import from `common.protocol` / `common.validation` instead of duplicating framing, JSON, or credential hash logic.

### Constants & Exception
```python
ALLOWED_MESSAGE_TYPES: frozenset[str] = frozenset(
    {"join", "welcome", "message", "user_list", "system", "disconnect", "error", "kick"}
)
ALLOWED_SYSTEM_EVENTS: frozenset[str] = frozenset(
    {"joined", "left", "kicked", "server_shutdown"}
)
ALLOWED_ROLES: frozenset[str] = frozenset({"administrator", "manager", "viewer"})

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
    AUTH_FAILED = "AUTH_FAILED"
    FORBIDDEN = "FORBIDDEN"

class ProtocolError(ValueError):
    code: str
    message: str
```

### Core Encoding, Framing, Builders, and Auth Helpers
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

def build_join(sender_name: str, password: str) -> dict: ...
def build_welcome(client_id: str, sender_name: str, role: str, timestamp: str | None = None) -> dict: ...
def build_chat_message(
    message: str,
    sender_id: str | None = None,
    sender_name: str | None = None,
    recipient_id: str | None = None,
    timestamp: str | None = None,
    message_id: str | None = None,
) -> dict: ...
def build_user_list(users: list[dict[str, str]], timestamp: str | None = None) -> dict: ...
def build_kick(target_id: str, reason: str | None = None, timestamp: str | None = None) -> dict: ...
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
def validate_password(password: str) -> str: ...
def validate_role(role: str) -> str: ...
def validate_message_text(text: str) -> str: ...
def validate_host_port(host: str, port: int | str) -> tuple[str, int]: ...
def validate_message(payload: dict) -> dict: ...

def hash_password(password: str, salt: str) -> str: ...
def verify_credentials(
    username: str,
    password: str,
    accounts: dict[str, dict[str, str]] | None = None,
) -> str | None: ...  # returns verified role ("administrator" | "manager" | "viewer") or None
```

---

## 6. Cross-Module Interfaces (Server ↔ Router & Network ↔ GUI)

### 6.1 Server (`server/server.py`, `server/client_handler.py`) ↔ Router (`server/router.py`)
`server/router.py` remains **pure (no socket I/O, no registry locks)**.

```python
from dataclasses import dataclass, field
from typing import Any

# Lightweight snapshot created by Member 3 under global registry lock,
# then passed to router after releasing the lock:
ActiveClientsSnapshot = dict[str, dict[str, str]]
# Example: {"client-1": {"sender_name": "admin", "role": "administrator"}}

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
- **RBAC check order & scope inside `route_message()`:**
  1. If `sender_id not in active_clients` → `error_for_sender = build_error(ErrorCode.NOT_REGISTERED, ...)`.
  2. If `active_clients[sender_id]["role"] == "viewer"` → returns `RoutingResult(deliveries=[], error_for_sender=build_error(ErrorCode.FORBIDDEN, "Viewer role is read-only and cannot send messages."))` **before** checking `recipient_id` (even if `recipient_id` is invalid).
  3. If `"recipient_id"` key is missing from `message` → `INVALID_PAYLOAD`; only explicit `recipient_id is None` is broadcast.
  4. Otherwise overwrites `sender_id`, `sender_name`, fills missing `timestamp`, and routes broadcast/unicast identically to v1.1.
  5. Note: `kick` commands are **not** routed through `route_message()`; they are handled directly by `server/client_handler.py` / `server/server.py` per Section 2.7.

### 6.2 Client Networking (`client/network.py`) ↔ Tkinter GUI (`client/gui.py`)
All events passed through `queue.Queue`:
1. Decoded server wire dicts (`welcome` [includes `role`], `message`, `user_list` [includes `role`], `system`, `error`).
2. Client-local status events (never sent over TCP):
   ```json
   {"type": "status", "state": "connecting"}
   {"type": "status", "state": "connected"}
   {"type": "status", "state": "disconnected", "detail": "optional-reason"}
   ```
3. Client-local errors (never sent over TCP):
   ```json
   {"type": "local_error", "message": "..."}
   ```
- **GUI role UX (`client/gui.py`):**
  - Login form includes `Username`, masked `Password` (`show="*"`), `Host`, and `Port`.
  - After `welcome`, displays active `role` clearly (e.g., `Connected as viewer1 (viewer)`).
  - If `role == "viewer"`, disables message entry/send controls (or warns clearly) while still displaying incoming messages and `user_list`.
  - If `role == "administrator"`, shows a `Kick Selected` button sending `build_kick(selected_client_id)` (disabled for `manager` and `viewer`).

---

## 7. Security Addendum Sign-Off (Issue #18)

- [x] Member 2 (`@hayrunnisa-s`) — Contract v1.2, `config.py`, `common/protocol.py`, `common/validation.py`
- [ ] Member 3 (`@omer-baydar`) — Server auth & `kick` enforcement
- [ ] Member 4 (`@ysmnnstk-cpu`) — Client `join` password & `kick` send helper
- [ ] Member 5 (`@yigithanyildiz`) — GUI password input, role badge, `viewer` read-only UX, `administrator` kick button
- [ ] Member 6 (`@ebruisik474-tech`) — Router `viewer` `FORBIDDEN` enforcement & updated snapshot type

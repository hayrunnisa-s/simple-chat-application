# Protocol Contract & Module Interface Specification
**Project:** Simple Chat Application (COME413 — Group 6, Phase II)  
**Draft Owner:** Member 2  
**Required Reviewers (Gate 2):** Member 3 (Server), Member 4 (Client Networking), Member 5 (GUI), Member 6 (Routing)  
**Status:** Draft for Gate 2 Approval  

> **Change Management Rule:** Once approved at Gate 2, no module may silently alter field names, message types, framing rules, or error codes. Any change to this contract or `common/*` requires a GitHub Issue and PR approval from at least **two** technical reviewers.

---

## 1. Fixed Transport & Framing Rules

1. **Transport:** TCP stream sockets (`socket.AF_INET`, `socket.SOCK_STREAM`).
2. **Encoding:** UTF-8 (`"utf-8"`). Invalid UTF-8 sequences are rejected cleanly (`INVALID_ENCODING`).
3. **Wire Format:** Each message is a **single-line JSON object** serialized with no embedded raw newlines, terminated by a single newline byte `\n` (`0x0A`).
   - Serialized bytes: `json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"`
4. **Stream Buffering (TCP Framing):**
   - Receivers MUST buffer incoming bytes in a `FrameBuffer` until `\n` is received.
   - A single `recv()` may contain a **partial** JSON line (buffered until completed) or **multiple** JSON lines separated by `\n` (split and yielded in FIFO order). *(Covers TC-09.)*
   - Empty lines (`b"\n"` or whitespace-only frames) are ignored or rejected cleanly without crashing.
   - Maximum single line size: `config.MAX_LINE_BYTES` (`16384` bytes). Oversized frames raise `ProtocolError("FRAME_TOO_LARGE", ...)` to prevent unbounded memory growth.
5. **Transmission:** Complete encoded frames should be sent with `sock.sendall(...)`.

---

## 2. Identity, Routing, and Trust Rules

1. **Server-Assigned Connection ID:** Every accepted client socket receives a unique, monotonic server-assigned ID (e.g., `"client-1"`, `"client-2"`).
2. **Display Username:** Chosen by the client on `join`. Usernames are **display labels only**, not unique IDs and not authentication credentials.
3. **Server Authority Over Sender Identity (Phase I, Section 3.5):**
   - For all client-originated `message` packets, the server **MUST NOT trust** `sender_id` or `sender_name` supplied by the client.
   - The server overwrites `sender_id` and `sender_name` from its synchronized active-client registry based on the originating socket before routing.
4. **Routing Rules:**
   - **Broadcast:** `recipient_id` is `null` (`None` in Python). Delivered once to every active registered client **except** the sender.
   - **Unicast:** `recipient_id` is a non-empty string matching an exact active `client_id`. Delivered **only** to that recipient.
   - **Invalid / Offline Unicast Target:** Returns an `error` message (`code = "INVALID_RECIPIENT"`) to the sender. **NEVER falls back to broadcast.**

---

## 3. Canonical Message Schemas

All messages are JSON objects containing a required string `"type"` field. Timestamps use ISO-8601 UTC strings (e.g., `"2026-12-06T22:00:00Z"`).

### 3.1 `join` (Client → Server)
Sent immediately after TCP connection is established to register a display username.
```json
{
  "type": "join",
  "sender_name": "Alice"
}
```
- `sender_name`: required non-empty string after trimming (`1..32` chars).

### 3.2 `welcome` (Server → Client)
Sent by server to confirm registration and assign the unique connection ID.
```json
{
  "type": "welcome",
  "client_id": "client-1",
  "sender_name": "Alice",
  "timestamp": "2026-12-06T22:00:00Z"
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
  "timestamp": "2026-12-06T22:00:00Z",
  "message_id": "optional-client-or-test-id"
}
```
- `sender_id`: `null` or omitted when sent by client (overwritten by server from registry); non-empty string when forwarded by server.
- `sender_name`: `null` or omitted when sent by client (overwritten by server from registry); non-empty string when forwarded by server.
- `recipient_id`: `null` for broadcast, or exact active `client_id` string for unicast.
- `message`: required non-empty string after trimming (`1..2000` chars).
- `timestamp`: optional ISO-8601 string (server fills if omitted).
- `message_id`: optional string (used by Members 7, 8, 9 for automated delivery verification and latency measurement).

### 3.4 `user_list` (Server → Client)
Sent to all active clients whenever a client joins or disconnects so the GUI recipient selector stays accurate.
```json
{
  "type": "user_list",
  "users": [
    {"client_id": "client-1", "username": "Alice"},
    {"client_id": "client-2", "username": "Bob"}
  ],
  "timestamp": "2026-12-06T22:00:01Z"
}
```

### 3.5 `system` (Server → Client)
Informational lifecycle notice (join, leave, server shutdown).
```json
{
  "type": "system",
  "event": "joined",
  "client_id": "client-2",
  "sender_name": "Bob",
  "message": "Bob (client-2) joined the chat.",
  "timestamp": "2026-12-06T22:00:01Z"
}
```
- Allowed `event` values: `"joined"`, `"left"`, `"server_shutdown"`.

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
  "timestamp": "2026-12-06T22:00:02Z"
}
```

---

## 4. Standard Error Codes

| Code | Meaning |
|---|---|
| `INVALID_ENCODING` | Received bytes could not be decoded as UTF-8. |
| `FRAME_TOO_LARGE` | Incoming line exceeded `config.MAX_LINE_BYTES` without a newline. |
| `MALFORMED_JSON` | Line is not valid JSON or top-level JSON value is not an object (`dict`). |
| `UNKNOWN_TYPE` | `"type"` is missing, not a string, or not in the allowed message types set. |
| `INVALID_PAYLOAD` | Required field is missing or has an invalid data type. |
| `EMPTY_MESSAGE` | `"message"` text is empty or whitespace-only, or exceeds max length. |
| `INVALID_USERNAME` | `"sender_name"` is empty, whitespace-only, or exceeds max length. |
| `INVALID_RECIPIENT` | Unicast `"recipient_id"` is invalid, targets self (if disallowed), or is offline. |
| `NOT_REGISTERED` | Client sent a chat message before completing `"join"`. |

---

## 5. `common/protocol.py` & `common/validation.py` Public API (Member 2)

Members 3, 4, and 6 **MUST** use these functions instead of implementing separate JSON or newline framing logic.

### Exceptions & Constants
```python
ALLOWED_MESSAGE_TYPES: frozenset[str] = frozenset(
    {"join", "welcome", "message", "user_list", "system", "disconnect", "error"}
)

class ProtocolError(ValueError):
    def __init__(self, code: str, message: str) -> None: ...
    code: str
    message: str
```

### Core Encoding, Decoding, and Framing (`common/protocol.py`)
```python
def utc_now_iso() -> str: ...
def encode_message(payload: dict) -> bytes: ...
def decode_line(raw_line: bytes) -> dict: ...

class FrameBuffer:
    def __init__(self, max_line_bytes: int = MAX_LINE_BYTES) -> None: ...
    def feed(self, chunk: bytes) -> list[dict]: ...
    def has_pending_data(self) -> bool: ...
    def clear(self) -> None: ...
```
- `encode_message(payload)` validates the payload, serializes compact UTF-8 JSON, and appends `b"\n"`.
- `decode_line(raw_line)` decodes UTF-8, parses JSON, verifies it is a `dict`, validates schema rules via `validate_message()`, and returns the normalized `dict` (or raises `ProtocolError`).
- `FrameBuffer.feed(chunk)` appends `chunk` to an internal `bytearray`, extracts every complete `\n`-terminated frame, decodes each via `decode_line`, and returns the list of parsed messages. *(If a malformed frame occurs in a batch, behavior is well-defined: either raise `ProtocolError` per frame via `extract_raw_lines()` + `decode_line()` so callers can send an error response without losing subsequent valid frames in the buffer.)*
  - To support fault-tolerant server loops (recovering from one bad line without dropping the next line), `FrameBuffer` will also expose:
    ```python
    def feed_raw(self, chunk: bytes) -> list[bytes]: ...
    ```
    so `server/client_handler.py` can iterate `for raw in buf.feed_raw(chunk): try: msg = decode_line(raw) except ProtocolError as e: ...`.

### Message Builder Helpers (`common/protocol.py`)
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
def build_disconnect() -> dict: ...
def build_error(code: str, message: str, timestamp: str | None = None) -> dict: ...
```

### Validation Helpers (`common/validation.py`)
```python
def validate_username(username: str) -> str: ...
def validate_message_text(text: str) -> str: ...
def validate_host_port(host: str, port: int | str) -> tuple[str, int]: ...
def validate_message(payload: dict) -> dict: ...
```

---

## 6. Cross-Module Interfaces & Concurrency Boundaries

| Module | Owner | Consumes | Provides / Guarantees |
|---|---|---|---|
| `common/protocol.py`, `common/validation.py` | Member 2 | `config.py` | Thread-safe pure functions + per-connection `FrameBuffer` (one instance per socket). |
| `server/server.py`, `server/client_handler.py` | Member 3 | `common.protocol`, `server.router` | Thread-per-client accept/read loop; `threading.Lock`-protected active client registry (`client_id -> {username, socket, send_lock}`); cleans up registry on disconnect/error; clean server stop. |
| `server/router.py` | Member 6 | `common.protocol` | `route_message(sender_id, message_dict, registry) -> RoutingResult` enforcing broadcast (sender excluded) and unicast (exact active ID; `INVALID_RECIPIENT` error if missing, never broadcast). |
| `client/network.py` | Member 4 | `common.protocol`, `common.validation` | Runs TCP receive loop on a background daemon thread; pushes all incoming messages/status/errors into a `queue.Queue`; never touches Tkinter widgets directly; supports connect, send, disconnect, reconnect. |
| `client/gui.py` | Member 5 | `client.network`, `common.validation` | Runs exclusively on the main thread; polls `queue.Queue` via `root.after(GUI_POLL_INTERVAL_MS, ...)`; displays username/host/port inputs, connection status, chat log, recipient dropdown (`All (Broadcast)` or specific `client_id`), and error popups/status lines. |

---

## 7. Reference Test Examples (for Gate 2 Review & `tests/test_protocol.py`)

1. **Valid Broadcast Round-Trip:**
   - Input: `build_chat_message("Hello", sender_id="client-1", sender_name="Alice", recipient_id=None)`
   - Encoded wire ends with `b"\n"`, contains no internal `\n`, decodes back with `recipient_id is None`.
2. **Partial TCP Frame (TC-09):**
   - `buf.feed_raw(b'{"type":"message","message":')` → `[]`
   - `buf.feed_raw(b'"Hi","recipient_id":null}\n')` → `[b'{"type":"message","message":"Hi","recipient_id":null}']`
3. **Combined TCP Frames (TC-09):**
   - `buf.feed_raw(line1 + line2)` → returns `[line1_stripped, line2_stripped]` in exact order.
4. **Malformed JSON / Empty Message / Unknown Type (TC-11):**
   - `decode_line(b"{bad json")` → raises `ProtocolError(code="MALFORMED_JSON")`
   - `decode_line(b'{"type":"unknown"}')` → raises `ProtocolError(code="UNKNOWN_TYPE")`
   - `decode_line(b'{"type":"message","message":"   ","recipient_id":null}')` → raises `ProtocolError(code="EMPTY_MESSAGE")`
   - `decode_line(b'{"type":"message","message":"Hi","recipient_id":123}')` → raises `ProtocolError(code="INVALID_PAYLOAD")`

---

## 8. Gate 2 Approval Sign-Off

- [ ] Member 2 (Protocol / Coordination)
- [ ] Member 3 (Server)
- [ ] Member 4 (Client Networking)
- [ ] Member 5 (Tkinter GUI)
- [ ] Member 6 (Routing / Integration Coord)

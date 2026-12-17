# Chapter 4 — Section 4.1.1 & 4.1.2 Draft (Owner: Member 2 | Reviewer: Member 8)

> **Status:** Ready for Member 8 peer review (synced with Contract v1.2 RBAC Security and `COME413_Group6_Master_Report.docx`).

---

### 4.1.1 Development Environment and Repository Architecture

The Phase II prototype was set up using Python 3 (verified on Python 3.13.5 on Windows and Python 3.11–3.14 across all 9 team machines on Windows and macOS during Gate 1) inside an isolated virtual environment (`.venv`) to maintain reproducible local execution. In line with the Phase I design decisions and the Phase II security addendum, the core application relies exclusively on the Python 3 standard library—specifically `socket`, `threading`, `queue`, `tkinter`, `json`, `datetime`, `time`, `logging`, `hashlib`, `hmac`, and `unittest`—eliminating third-party runtime dependencies [8]–[11], [13], [31], [32].

Collaborative development was organized in a centralized Git and GitHub repository (`simple-chat-application`) following structured branch and review governance [12]. The `main` branch was protected against direct commits, force pushes, and deletions, requiring pull requests with passing test evidence and peer review approvals prior to integration (at least one reviewer for isolated module changes and at least two technical reviewers for shared protocol or interface files). Issue templates, pull-request templates, a unified squash-merge policy, and a linked GitHub Project board (`COME413 Phase II Board`) tracking all Phase II work items were configured prior to parallel module development.

To avoid hardcoded local file paths or machine-specific network parameters, shared runtime defaults were centralized in `config.py`, including the default loopback host (`127.0.0.1`), default TCP port (`5000`), socket receive chunk size (`4096` bytes), maximum protocol line limit (`16,384` bytes, including the terminating `\n`), maximum message length (`2,000` characters), maximum username length (`32` characters), maximum password length (`64` characters), socket timeouts, the Tkinter queue polling interval (`50 ms`), and the in-memory salted SHA-256 demo account table (`DEMO_ACCOUNTS`) supporting role-based access control without storing plaintext passwords in source code. The modular repository structure and module ownership are summarized in Table 4.1. Environment readiness (Gate 1) was verified by all 9 team members via `tests/test_smoke.py`, confirming Python 3.10+ availability, standard library imports, and package structure (`3/3` checks passed per member).

**Table 4.1.** Repository package structure and module ownership for the Phase II Simple Chat Application prototype.

| Package / Path | Primary Files | Responsibility | Owner |
|---|---|---|---|
| Root | `config.py`, `README.md`, `requirements.txt`, `.gitignore` | Centralized configuration defaults, salted SHA-256 demo accounts, setup commands, and repository hygiene | Member 2 |
| `common/` | `protocol.py`, `validation.py` | UTF-8 JSON newline framing (`FrameBuffer`), canonical builders, schema/input validation, and RBAC credential verification | Member 2 |
| `server/` | `server.py`, `client_handler.py` | TCP listener, accept loop, authentication, per-client worker threads, synchronized client registry, `kick` handling, and clean shutdown | Member 3 |
| `server/` | `router.py` | Pure RBAC-aware broadcast (sender exclusion) and exact active-ID unicast message routing | Member 6 |
| `client/` | `network.py` | Client TCP socket lifecycle, authenticated `join`, background receive thread, thread-safe queue handoff, and reconnect | Member 4 |
| `client/` | `gui.py` | Tkinter desktop interface, masked password login, role display, main-thread queue polling, recipient selection, and status/error display | Member 5 |
| `tests/` | `test_smoke.py`, `test_protocol.py`, `test_routing.py`, `test_integration.py` | Environment verification, protocol/RBAC unit tests, routing tests, and end-to-end/reliability test suites | Members 2, 6, 7, 8 |
| `docs/` | `PROTOCOL_CONTRACT.md`, `DECISION_LOG.md`, `test-evidence/`, `report/` | Frozen protocol specification (v1.2), decision records, archived test logs/screenshots, and master report | All Members (Coord: Member 2) |

---

### 4.1.2 Shared Message Protocol, Framing, and Role-Based Access Control Implementation

Although TCP guarantees ordered and reliable byte-stream delivery, it does not preserve application-level message boundaries [6], [28]. A single `recv()` call may return a partial message split across multiple TCP segments or multiple concatenated messages arriving back-to-back. To guarantee consistent wire behavior across all modules and prevent duplicated serialization code, a shared protocol layer was implemented in `common/protocol.py` and `common/validation.py` according to the specification in `docs/PROTOCOL_CONTRACT.md` (v1.2).

Each protocol message was encoded by `encode_message()` as a compact, single-line UTF-8 JSON object (`ensure_ascii=False`, `separators=(",", ":")`) terminated by a single newline delimiter (`\n`, `0x0A`). Any newline characters contained inside user text are escaped by JSON serialization, ensuring that every valid wire frame contains exactly one terminating newline byte. On the receiving side, a per-connection `FrameBuffer` class accumulates incoming raw bytes in an internal `bytearray` and extracts complete newline-delimited frames in FIFO order. Because buffering operates on raw bytes before UTF-8 decoding, frames remain intact even when multi-byte UTF-8 characters are split across consecutive TCP reads. To protect against memory exhaustion from malformed or unbounded streams, any completed or pending line exceeding `MAX_LINE_BYTES` (`16,384` bytes, **including the terminating `\n` byte**) raises `ProtocolError(ErrorCode.FRAME_TOO_LARGE)` and resets the pending buffer. In addition to `feed()`, `FrameBuffer` provides `feed_raw()` so server handler loops can decode each frame independently, return an error response for a corrupted record, and continue processing subsequent valid records from the same TCP chunk without dropping data.

Following the Phase II network security requirement introduced by the course instructor (Chapter 8 — Network Security), the protocol was extended beyond the initial Phase I scope to enforce **authentication** and **Role-Based Access Control (RBAC)** [30] using only Python’s standard library (`hashlib` [31] and `hmac` [32]). Clients authenticate on `join` by supplying `sender_name` and `password`, which the server validates via `verify_credentials()` against per-account salted SHA-256 digests (`config.DEMO_ACCOUNTS`) using constant-time `hmac.compare_digest()` [31], [32]. Three least-privilege roles are enforced server-side [30]: `administrator` (broadcast, unicast, read, and `kick` to disconnect another client), `manager` (broadcast, unicast, and read; `kick` denied with `FORBIDDEN`), and `viewer` (read-only access to incoming messages and `user_list`; attempting to send messages or `kick` is rejected with `FORBIDDEN`). Invalid credentials during `join` return `error(AUTH_FAILED)` and terminate the connection.

Eight canonical message types were implemented with dedicated builder functions (`build_join`, `build_welcome`, `build_chat_message`, `build_user_list`, `build_kick`, `build_system_event`, `build_disconnect`, and `build_error`), as summarized in Table 4.2. For consistency across all frames, the user display identifier is unified as `sender_name`. For chat records (`type = "message"`), setting `recipient_id` to `null` designates broadcast delivery to all other active clients, whereas a non-empty string designates unicast delivery to that exact server-assigned connection identifier. Server and router components overwrite `sender_id` and `sender_name` from the synchronized active-client registry rather than trusting client-supplied sender fields, and server-assigned `role` values are included in `welcome` and `user_list` responses. An optional `message_id` field was included to support automated delivery tracking and latency measurement during system evaluation.

**Table 4.2.** Canonical UTF-8 JSON protocol message types and fields implemented in `common/protocol.py` (Contract v1.2).

| Message Type | Direction | Required Fields | Optional Fields | Purpose |
|---|---|---|---|---|
| `join` | Client → Server | `type`, `sender_name`, `password` | — | Authenticates client credentials against salted SHA-256 hashes |
| `welcome` | Server → Client | `type`, `client_id`, `sender_name`, `role` | `timestamp` | Confirms login and assigns unique connection ID and RBAC role |
| `message` | Bidirectional | `type`, `message`, `recipient_id` (`null` or active ID) | `sender_id`, `sender_name`, `timestamp`, `message_id` | Carries broadcast (`recipient_id = null`) or unicast chat text (missing key rejected) |
| `user_list` | Server → Client | `type`, `users` (`[{client_id, sender_name, role}]`) | `timestamp` | Updates active recipient list (including self and roles) in the GUI |
| `kick` | Client → Server (`administrator`) | `type`, `target_id` | `reason`, `timestamp` | Requests disconnection of an active target client (admin only) |
| `system` | Server → Client | `type`, `event`, `message` | `client_id`, `sender_name`, `timestamp` | Reports lifecycle events (`joined`, `left`, `kicked`, `server_shutdown`) |
| `disconnect` | Client → Server | `type` | `timestamp` | Signals graceful client disconnection prior to socket close |
| `error` | Server → Client | `type`, `code`, `message` | `timestamp` | Returns structured validation, routing, or RBAC/auth failure notices |

Defensive input and schema validation was implemented in `common/validation.py` following established validation practices [14]. The functions `validate_message()`, `validate_username()`, `validate_password()`, `validate_role()`, `validate_message_text()`, and `validate_host_port()` verify top-level JSON object structure, allowed message types, field data types, non-empty trimmed values, maximum length limits, rejection of ASCII control characters, allowed RBAC roles, and valid TCP port bounds (`1–65535`). Every violation raises a `ProtocolError` carrying one of eleven standardized error codes (`INVALID_ENCODING`, `FRAME_TOO_LARGE`, `MALFORMED_JSON`, `UNKNOWN_TYPE`, `INVALID_PAYLOAD`, `EMPTY_MESSAGE`, `INVALID_USERNAME`, `INVALID_RECIPIENT`, `NOT_REGISTERED`, `AUTH_FAILED`, `FORBIDDEN`), preventing crashes or unintended broadcast fallback when invalid or unauthorized inputs are received.

To verify protocol and security logic prior to integration, 29 dedicated unit tests were developed in `tests/test_protocol.py` using Python’s `unittest` framework [13], [20], alongside the 3 Gate 1 smoke tests in `tests/test_smoke.py`. The complete test suite was executed in the `.venv` environment (`Python 3.13.5`, Windows) via `python -m unittest discover -s tests -v`. All **32 unit tests passed in 0.145 s (`OK`)**, directly verifying partial and combined TCP framing plus exact `MAX_LINE_BYTES` (including `\n`) boundary handling (**TC-09**), controlled rejection of invalid, malformed, or empty inputs including missing `recipient_id` keys (**TC-11**), and salted SHA-256 authentication plus RBAC role/command validation. The raw execution log was archived at `docs/test-evidence/TC-09_TC-11_protocol_unit_tests.log` and is summarized in Table 4.3.

**Table 4.3.** Summary of executed unit tests verifying `common/protocol.py`, `common/validation.py`, RBAC authentication, and Gate 1 setup.

| Test Suite / Class | Mapped Test ID | Verified Scenarios | Tests Run | Observed Result |
|---|---|---|---|---|
| `TestGate1Environment` (`test_smoke.py`) | Gate 1 | Python 3.10+ version check, required standard library imports, and project package imports | 3 | 3/3 Passed |
| `TestProtocolRoundTrip` (`test_protocol.py`) | Core Protocol | Single-line UTF-8 JSON encode/decode round-trips for all 8 message types (incl. `kick` & `role`), Unicode/Turkish text, and JSON-escaped embedded newlines | 6 | 6/6 Passed |
| `TestFrameBufferTC09` (`test_protocol.py`) | TC-09 | Partial multi-chunk frames, 1-byte delivery with split multi-byte UTF-8 characters, combined multi-line chunks, CRLF/blank lines, `feed_raw()` fault recovery, and exact `MAX_LINE_BYTES` (incl. `\n`) overflow reset | 8 | 8/8 Passed |
| `TestValidationTC11` (`test_protocol.py`) | TC-11 | Rejection of malformed JSON, invalid UTF-8 bytes, unknown/missing types, empty/oversized messages, missing or invalid `recipient_id`, invalid usernames, invalid system/user_list/error payloads, and invalid host/port values | 9 | 9/9 Passed |
| `TestSecurityRBAC` (`test_protocol.py`) | Security / RBAC | Salted SHA-256 demo credential verification (`administrator`, `manager`, `viewer`), wrong-password/unknown-user rejection, salt uniqueness, `join` password & role validation, `kick` validation, and `AUTH_FAILED`/`FORBIDDEN` error frames | 6 | 6/6 Passed |
| **Total** | **Gate 1, TC-09, TC-11, RBAC** | **Full protocol, framing, validation, RBAC auth, and bootstrap unit verification** | **32** | **32/32 Passed (`0.145 s`)** |

---

## Pre-Submission Mini-Checklist (Member 2)
- [x] **r1:** Heading numbers (`4.1.1`, `4.1.2`) and Word Heading styles (`Heading 3`) match the master template.
- [x] **r2:** All in-text citations (`[6]`, `[8]`–`[14]`, `[20]`, `[28]`, `[30]`–`[32]`) exist in the unified `REFERENCES` section of `COME413_Group6_Master_Report.docx`.
- [x] **r3:** All tables (`Table 4.1`, `Table 4.2`, `Table 4.3`) have numbered captions (`Caption` style) and explicit in-text references.
- [x] **r4:** All claims and test counts (`32/32 passed in 0.145 s`) match actual code and `docs/test-evidence/TC-09_TC-11_protocol_unit_tests.log`.
- [ ] **r5:** Pending peer review sign-off by **Member 8** (`SudeKelees`).

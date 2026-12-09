# Chapter 4 — Section 4.1.1 & 4.1.2 Draft (Owner: Member 2 | Reviewer: Member 8)

> **Status:** Ready for Member 8 peer review (synced with `COME413_Group6_Master_Report.docx`).  
> **Note:** If Gate 2 (#2) modifies any protocol field or error code before merge of PR #15, this section will be updated identically.

---

### 4.1.1 Development Environment and Repository Architecture

The Phase II prototype was set up using Python 3 (verified on Python 3.13.5 on Windows) inside an isolated virtual environment (`.venv`) to maintain reproducible local execution across all team machines. In line with the Phase I design decisions, the core application relies exclusively on the Python 3 standard library—specifically `socket`, `threading`, `queue`, `tkinter`, `json`, `datetime`, `time`, `logging`, and `unittest`—eliminating third-party runtime dependencies [8]–[11], [13].

Collaborative development was organized in a centralized Git and GitHub repository (`simple-chat-application`) following structured branch and review governance [12]. The `main` branch was protected against direct commits, force pushes, and deletions, requiring pull requests with passing test evidence and peer review approvals prior to integration (at least one reviewer for isolated module changes and at least two technical reviewers for shared protocol or interface files). Issue templates, pull-request templates, a unified squash-merge policy, and a linked GitHub Project board tracking 14 Phase II work items were configured before parallel module development began.

To avoid hardcoded local file paths or machine-specific network parameters, shared runtime defaults were centralized in `config.py`, including the default loopback host (`127.0.0.1`), default TCP port (`5000`), socket receive chunk size (`4096` bytes), maximum protocol line limit (`16,384` bytes), maximum message length (`2,000` characters), maximum username length (`32` characters), socket timeouts, and the Tkinter queue polling interval (`50 ms`). The modular repository structure and module ownership are summarized in Table 4.1. Environment readiness (Gate 1) was verified via `tests/test_smoke.py`, confirming Python 3.10+ availability, standard library imports, and package structure (`3/3` checks passed).

**Table 4.1.** Repository package structure and module ownership for the Phase II Simple Chat Application prototype.

| Package / Path | Primary Files | Responsibility | Owner |
|---|---|---|---|
| Root | `config.py`, `README.md`, `requirements.txt`, `.gitignore` | Centralized configuration defaults, setup commands, and repository hygiene | Member 2 |
| `common/` | `protocol.py`, `validation.py` | UTF-8 JSON newline framing (`FrameBuffer`), canonical builders, and schema/input validation | Member 2 |
| `server/` | `server.py`, `client_handler.py` | TCP listener, accept loop, per-client worker threads, synchronized client registry, and clean shutdown | Member 3 |
| `server/` | `router.py` | Broadcast (sender exclusion) and exact active-ID unicast message routing | Member 6 |
| `client/` | `network.py` | Client TCP socket lifecycle, background receive thread, thread-safe queue handoff, and reconnect | Member 4 |
| `client/` | `gui.py` | Tkinter desktop interface, main-thread queue polling, recipient selection, and status/error display | Member 5 |
| `tests/` | `test_smoke.py`, `test_protocol.py`, `test_routing.py`, `test_integration.py` | Environment verification, unit tests, and end-to-end/reliability test suites | Members 2, 6, 7, 8 |
| `docs/` | `PROTOCOL_CONTRACT.md`, `DECISION_LOG.md`, `test-evidence/`, `report/` | Frozen protocol specification, decision records, archived test logs/screenshots, and master report | All Members (Coord: Member 2) |

---

### 4.1.2 Shared Message Protocol and Framing Implementation

Although TCP guarantees ordered and reliable byte-stream delivery, it does not preserve application-level message boundaries [6], [28]. A single `recv()` call may return a partial message split across multiple TCP segments or multiple concatenated messages arriving back-to-back. To guarantee consistent wire behavior across all modules and prevent duplicated serialization code, a shared protocol layer was implemented in `common/protocol.py` and `common/validation.py` according to the frozen specification in `docs/PROTOCOL_CONTRACT.md`.

Each protocol message was encoded by `encode_message()` as a compact, single-line UTF-8 JSON object (`ensure_ascii=False`, `separators=(",", ":")`) terminated by a single newline delimiter (`\n`, `0x0A`). Any newline characters contained inside user text are escaped by JSON serialization, ensuring that every valid wire frame contains exactly one terminating newline byte. On the receiving side, a per-connection `FrameBuffer` class accumulates incoming raw bytes in an internal `bytearray` and extracts complete newline-delimited frames in FIFO order. Because buffering operates on raw bytes before UTF-8 decoding, frames remain intact even when multi-byte UTF-8 characters are split across consecutive TCP reads. To protect against memory exhaustion from malformed or unbounded streams, any completed or pending line exceeding `MAX_LINE_BYTES` (`16,384` bytes, **including the terminating `\n` byte**) raises `ProtocolError(ErrorCode.FRAME_TOO_LARGE)` and resets the pending buffer. In addition to `feed()`, `FrameBuffer` provides `feed_raw()` so server handler loops can decode each frame independently, return an error response for a corrupted record, and continue processing subsequent valid records from the same TCP chunk without dropping data.

Seven canonical message types were implemented with dedicated builder functions (`build_join`, `build_welcome`, `build_chat_message`, `build_user_list`, `build_system_event`, `build_disconnect`, and `build_error`), as summarized in Table 4.2. For chat records (`type = "message"`), setting `recipient_id` to `null` designates broadcast delivery to all other active clients, whereas a non-empty string designates unicast delivery to that exact server-assigned connection identifier. Display usernames serve solely as user-visible labels rather than authentication credentials, and server handlers are specified to populate `sender_id` and `sender_name` from the synchronized connection registry rather than trusting client-provided sender fields. An optional `message_id` field was included to support automated delivery tracking and latency measurement during system evaluation.

**Table 4.2.** Canonical UTF-8 JSON protocol message types and fields implemented in `common/protocol.py`.

| Message Type | Direction | Required Fields | Optional Fields | Purpose |
|---|---|---|---|---|
| `join` | Client → Server | `type`, `sender_name` | — | Registers a client display username after TCP connect |
| `welcome` | Server → Client | `type`, `client_id`, `sender_name` | `timestamp` | Confirms registration and assigns unique server connection ID |
| `message` | Bidirectional | `type`, `message` | `sender_id`, `sender_name`, `recipient_id`, `timestamp`, `message_id` | Carries broadcast (`recipient_id = null`) or unicast chat text |
| `user_list` | Server → Client | `type`, `users` (`[{client_id, sender_name}]`) | `timestamp` | Updates active recipient list (including self) displayed in the Tkinter GUI |
| `system` | Server → Client | `type`, `event`, `message` | `client_id`, `sender_name`, `timestamp` | Reports lifecycle events (`joined`, `left`, `server_shutdown`) |
| `disconnect` | Client → Server | `type` | `timestamp` | Signals graceful client disconnection prior to socket close |
| `error` | Server → Client | `type`, `code`, `message` | `timestamp` | Returns structured validation or routing failure notifications |

Defensive input and schema validation was implemented in `common/validation.py` following established validation practices [14]. The functions `validate_message()`, `validate_username()`, `validate_message_text()`, and `validate_host_port()` verify top-level JSON object structure, allowed message types, field data types, non-empty trimmed message and username values, maximum length constraints, rejection of ASCII control characters in usernames, and valid TCP port bounds (`1–65535`). Every violation raises a `ProtocolError` carrying one of nine standardized error codes (`INVALID_ENCODING`, `FRAME_TOO_LARGE`, `MALFORMED_JSON`, `UNKNOWN_TYPE`, `INVALID_PAYLOAD`, `EMPTY_MESSAGE`, `INVALID_USERNAME`, `INVALID_RECIPIENT`, `NOT_REGISTERED`), preventing crashes or unintended broadcast fallback when invalid inputs are received.

To verify protocol correctness prior to integration, 22 dedicated unit tests were developed in `tests/test_protocol.py` using Python’s `unittest` framework [13], [20], alongside the 3 Gate 1 smoke tests in `tests/test_smoke.py`. The complete test suite was executed in the `.venv` environment (`Python 3.13.5`, Windows) via `python -m unittest discover -s tests -v`. All **25 unit tests passed in 0.073 s (`OK`)**, directly verifying partial and combined TCP framing plus exact `MAX_LINE_BYTES` (including `\n`) boundary handling (**TC-09**) and controlled rejection of invalid, malformed, or empty inputs (**TC-11**). The raw execution log was archived at `docs/test-evidence/TC-09_TC-11_protocol_unit_tests.log` and is summarized in Table 4.3.

**Table 4.3.** Summary of executed unit tests verifying `common/protocol.py`, `common/validation.py`, and Gate 1 setup.

| Test Suite / Class | Mapped Test ID | Verified Scenarios | Tests Run | Observed Result |
|---|---|---|---|---|
| `TestGate1Environment` (`test_smoke.py`) | Gate 1 | Python 3.10+ version check, required standard library imports, and project package imports | 3 | 3/3 Passed |
| `TestProtocolRoundTrip` (`test_protocol.py`) | Core Protocol | Single-line UTF-8 JSON encode/decode round-trips for all 7 message types, Unicode/Turkish text, and JSON-escaped embedded newlines | 6 | 6/6 Passed |
| `TestFrameBufferTC09` (`test_protocol.py`) | TC-09 | Partial multi-chunk frames, 1-byte delivery with split multi-byte UTF-8 characters, combined multi-line chunks, CRLF/blank lines, `feed_raw()` fault recovery, and exact `MAX_LINE_BYTES` (incl. `\n`) overflow reset | 8 | 8/8 Passed |
| `TestValidationTC11` (`test_protocol.py`) | TC-11 | Rejection of malformed JSON, invalid UTF-8 bytes, unknown/missing types, empty/oversized messages, invalid `recipient_id`, invalid usernames, invalid system/user_list/error payloads, and invalid host/port values | 8 | 8/8 Passed |
| **Total** | **Gate 1, TC-09, TC-11** | **Full protocol, framing, validation, and bootstrap unit verification** | **25** | **25/25 Passed (`0.073 s`)** |

---

## Pre-Submission Mini-Checklist (Member 2)
- [x] **r1:** Heading numbers (`4.1.1`, `4.1.2`) and Word Heading styles (`Heading 3`) match the master template.
- [x] **r2:** All in-text citations (`[6]`, `[8]`–`[14]`, `[20]`, `[28]`) exist in the unified `REFERENCES` section of `COME413_Group6_Master_Report.docx`.
- [x] **r3:** All tables (`Table 4.1`, `Table 4.2`, `Table 4.3`) have numbered captions (`Caption` style) and explicit in-text references.
- [x] **r4:** All claims and test counts (`25/25 passed in 0.073 s`) match actual code and `docs/test-evidence/TC-09_TC-11_protocol_unit_tests.log`.
- [ ] **r5:** Pending peer review sign-off by **Member 8** (`SudeKelees`).

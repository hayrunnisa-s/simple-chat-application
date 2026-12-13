## 4.3 Project Verification and Validation

*\[Owner: Member 8 | Reviewer: Member 7\]*

To verify that the integrated Phase II prototype satisfies the fault-handling, framing, and reliability requirements of Phase I (Sections 1.5, 1.6, and 3.9) alongside the Phase II Role-Based Access Control (RBAC) rules in `docs/PROTOCOL_CONTRACT.md` (v1.2), end-to-end verification was performed across the assembled client–server system. Tests ran on Windows 11 (`Windows-11-10.0.26300-SP0`) with Python 3.13.12 in an isolated `.venv` environment over TCP loopback (`127.0.0.1`), combining socket-level integration and fault-injection tests (`tests/test_integration.py`) with GUI state observations (`client/gui.py`).

### 4.3.1 Requirements-to-Acceptance-Criteria Verification Mapping

Verification scenarios (`TC-05` through `TC-16`) were mapped to routing error handling, connection loss and reconnection, TCP framing and size limits, concurrent message delivery, and RBAC/authentication/kick/identity rules. Table 4.7 summarizes the verification matrix, methods, observed behavior, and archived evidence.

**Table 4.7.** Requirements-to-acceptance-criteria verification matrix for reliability, fault injection, and RBAC controls.

| Test ID | Requirement & Acceptance Criterion | Verification Method | Observed Outcome | Status & Evidence |
| :--- | :--- | :--- | :--- | :--- |
| **TC-05** | Unicast to offline, unknown, empty, or self `client_id` returns `INVALID_RECIPIENT` without broadcast fallback. | Automated end-to-end test in `tests/test_integration.py` using `ChatServer`, `ClientNetwork`, and `_RawPeer`. | Sender received `INVALID_RECIPIENT`; FIFO sentinel check showed no broadcast leak to other clients. | **Passed** (`TC-05_to_TC-16_reliability_integration.log`) |
| **TC-06** | Client disconnect during active multi-client broadcast session cleans up registry and keeps delivery active for remaining clients. | Forced socket drop (`SO_LINGER` zero timeout) during an active broadcast session in `test_integration.py` (plus GUI disconnect check). | Server removed dropped client, sent `left` and updated `user_list`, and delivered subsequent broadcast to remaining client. | **Passed** (`TC-05_to_TC-16_reliability_integration.log`, `TC-06_gui_client_disconnect_broadcast.png`) |
| **TC-07** | Clients handle server shutdown (`server_shutdown`) and abrupt server socket close cleanly without hanging. | Automated `server.stop()` and abrupt server listener/socket close tests in `test_integration.py` (simulating connection loss rather than killing OS processes), plus GUI shutdown check. | Clients moved to `disconnected`, cleared active sockets, returned to login with `"Server stopped."`, and reconnected to a new server instance. | **Passed** (`TC-05_to_TC-16_reliability_integration.log`, `TC-07_gui_server_shutdown.png`) |
| **TC-08** | Repeated connect, disconnect, and reconnect cycles clean up sockets and leave no stale or ghost entries in active state. | Five consecutive mixed graceful and abrupt disconnect/reconnect cycles in `test_integration.py`. | Reconnected clients received new `client_id` values, `user_list` stayed consistent with no duplicates, and routing continued working. | **Passed** (`TC-05_to_TC-16_reliability_integration.log`) |
| **TC-09 & TC-11** | Framing reassembles split UTF-8 bytes, recovers after malformed frames without dropping later valid frames, and enforces `MAX_LINE_BYTES`. | Raw TCP tests with 3-byte UTF-8 chunks, combined invalid + valid frames (`MALFORMED_JSON`, `INVALID_ENCODING`, `UNKNOWN_TYPE`, `INVALID_PAYLOAD`, `EMPTY_MESSAGE`), and oversized lines. | Split UTF-8 text decoded cleanly; recoverable errors returned error codes while preserving valid frames; oversized lines triggered `FRAME_TOO_LARGE` and closed that socket. | **Passed** (`TC-05_to_TC-16_reliability_integration.log`) |
| **TC-12** | Concurrent broadcast, unicast, and an unexpected client disconnect preserve target delivery and isolation without crashing the server. | Multi-client test in `test_integration.py` sending 15 broadcast and 15 unicast messages while dropping one active client. | Target `viewer1` received expected broadcast and unicast messages, `admin` did not receive private unicast messages, and registry stayed consistent. | **Passed** (`TC-05_to_TC-16_reliability_integration.log`) |
| **TC-13** | Invalid username or password on `join` is rejected with `AUTH_FAILED` and closes the socket without registering the client. | Automated authentication tests (`ClientNetwork` / raw socket) and GUI login test with invalid credentials. | Server returned `AUTH_FAILED` and closed socket without join broadcast; GUI showed `"AUTH_FAILED: Invalid username or password."`. | **Passed** (`TC-05_to_TC-16_reliability_integration.log`, `TC-13_gui_auth_failed.png`) |
| **TC-14** | `viewer` role remains read-only; chat send or `kick` attempts are rejected with `FORBIDDEN` while keeping the session open. | Automated `viewer1` RBAC tests and GUI read-only send attempt check. | Viewer received messages normally; send/kick returned `FORBIDDEN` without closing connection; GUI showed `"FORBIDDEN: Viewer role is read-only and cannot send messages."`. | **Passed** (`TC-05_to_TC-16_reliability_integration.log`, `TC-14_gui_viewer_forbidden.png`) |
| **TC-15** | Only `administrator` can `kick` an active client; `manager` kick and invalid/self targets are rejected. | Automated `manager1` and `admin` kick tests and two-client GUI kick test (`admin` kicking `viewer1`). | `manager1` got `FORBIDDEN`; invalid/self/repeat kick got `INVALID_RECIPIENT`; valid `admin` kick disconnected `viewer1` (`"Removed by administrator."`) and updated `user_list`. | **Passed** (`TC-05_to_TC-16_reliability_integration.log`, `TC-15_gui_admin_after_kick.png`, `TC-15_gui_kicked_target_login.png`) |
| **TC-16** | Server enforces authoritative sender identity and role from registry/accounts, ignoring spoofed client fields. | Raw TCP test sending forged `sender_id`, `sender_name`, and `role` values in `join` and `message` payloads. | Server applied authenticated role from `DEMO_ACCOUNTS` and populated sender fields from active session state. | **Passed** (`TC-05_to_TC-16_reliability_integration.log`) |

### 4.3.2 Reliability and Fault-Injection Execution Summary

The full `unittest` suite across the repository (`test_smoke.py`, `test_protocol.py`, `test_routing.py`, `test_server.py`, `test_network.py`, `test_network_integration.py`, `test_gui.py`, and `test_integration.py`) was executed via:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

All **97/97 tests passed in 5.655 s (`OK`)** with 0 failures and 0 errors (`2026-12-13 22:53:52 +03:00`). The full log is archived at `docs/test-evidence/TC-05_to_TC-16_reliability_integration.log`.

Regarding GUI responsiveness (`TC-10`), `ClientNetwork` runs network I/O on a background thread and passes events to the Tk main thread via `queue.Queue` and `root.after()`, preventing UI blocking during disconnects, errors, and server stops in `test_gui.py` and manual GUI checks. However, GUI responsiveness was observed functionally and manually rather than measured with automated UI latency timers.

### 4.3.3 Defect Records, Technical Observations, and Re-Test Outcomes

* **Prior Module Fixes & Re-Verification:** Earlier review findings on `client/network.py` (pre-socket validation order, non-fatal `ProtocolError` handling, reconnect thread isolation, and `send_kick()` support) were addressed prior to final integration and re-verified through `tests/test_network.py` (8 tests), `tests/test_network_integration.py` (1 test), and the `97/97` full suite run in `TC-05_to_TC-16_reliability_integration.log`.
* **Integration Test Defects:** No test failures or blocking defects occurred across the 97 tests.
* **Non-Blocking State Note (`ClientNetwork` Metadata on Remote Close):** When the server closes a connection remotely (such as server shutdown in `TC-07` or `kick` in `TC-15`), `ClientNetwork._receive_loop()` clears `self.socket = None` and emits `status: disconnected`, blocking further sends. Cached `self.client_id` and `self.role` attributes are only reset on the next `connect()` or explicit `disconnect()`. Because outbound actions check socket state and the GUI returns to login on disconnect, behavior remains safe; resetting `client_id` and `role` inside `_close_socket()` is noted as a minor cleanup item.

### 4.3.4 Cross-Section Consistency Notes

All statements in Section 4.3 match the archived log (`docs/test-evidence/TC-05_to_TC-16_reliability_integration.log`), integration tests (`tests/test_integration.py`), and GUI evidence (`TC-06`, `TC-07`, `TC-13`, `TC-14`, `TC-15`). Module details are in Sections 4.1.1–4.1.6, functional testing is in Section 4.2, and benchmark metrics are in Section 4.4.
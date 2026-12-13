# Canonical Phase II Test Matrix Specification (TC-01 – TC-16)
**Project:** Simple Chat Application (COME413 — Group 6, Phase II)  
**Source:** COME413 Phase II Interactive Handbook (v1.4, Section 8) + Prof. Aburas RBAC Security Addendum (Issue #18, Contract v1.2)  
**Owner (Coordination):** Member 2 (`@hayrunnisa-s`)  
**Primary Users:** Member 7 (`@tubatr` — Section 4.2), Member 8 (`@SudeKelees` — Section 4.3), Member 9 (`@eemrecakir` — Section 4.4)

> **Single Source of Truth Rule:** All Phase II test scripts, evidence files under `docs/test-evidence/`, and Report Sections **4.1, 4.2, and 4.3** MUST use the canonical Phase II test IDs (`TC-01` through `TC-16`) below. Because Phase I Section 3.9 defined a narrower 6-case error-compounding subset (`TC-01`–`TC-06`), Section 3 below provides the exact **Phase I → Phase II Crosswalk Table** so there is zero numbering ambiguity in the final report.

---

## 1. Core Phase II Test Matrix (`TC-01` – `TC-12`, from Handbook Section 8)

| ID | Test Scenario | Expected Outcome / Acceptance Criteria | Primary Scope / Owner | Existing / Target Evidence |
|---|---|---|---|---|
| **TC-01** | Server start + client connect | Server binds and listens; authenticated client connects and server adds exactly one entry to the active client registry. | Server (M3) + Functional (M7) | `TC-01_TC-02_TC-06_server.log` + M7 E2E |
| **TC-02** | 2–3 concurrent clients | Multiple clients connect independently and concurrently; server assigns unique `client_id`s and broadcasts updated `user_list`. | Server (M3) + Functional (M7) | `TC-01_TC-02_TC-06_server.log` + multi-window screenshot |
| **TC-03** | Broadcast messaging | Broadcast (`recipient_id: null`) is delivered once to every active client **except** the sender (no server echo). | Routing (M6) + Functional (M7) | `TC-03_TC-05_routing_unit_tests.log` + M7 E2E |
| **TC-04** | Unicast messaging | Unicast (`recipient_id: "<active_id>"`) is delivered **only** to the selected active target; other clients do not receive it. | Routing (M6) + Functional (M7) | `TC-03_TC-05_routing_unit_tests.log` + 3-client screenshot |
| **TC-05** | Offline / invalid unicast target | Offline, unknown, empty (`""`), or self (`recipient_id == sender_id`) unicast target returns `error(INVALID_RECIPIENT)` and **never** falls back to broadcast. | Routing (M6) + Functional (M7) + Reliability (M8) | `TC-03_TC-05_routing_unit_tests.log` + error log/screenshot |
| **TC-06** | Client disconnect during broadcast | Disconnected/failed client is removed cleanly once from the registry; remaining active clients continue receiving broadcasts without interruption. | Server (M3) + Functional (M7) + Reliability (M8) | `TC-01_TC-02_TC-06_server.log` + M8 fault log |
| **TC-07** | Unexpected server shutdown | Client detects connection loss (`status: disconnected` / error notice); Tkinter GUI does not freeze and returns cleanly to disconnected state. | Client (M4) + Reliability (M8) | M7/M8 shutdown test log & GUI screenshot |
| **TC-08** | Repeated reconnect | Repeated connect/disconnect cycles leave no stale sockets, leaked threads, or duplicate registry entries. | Client (M4) + Reliability (M8) | M8 repeated-reconnect test log |
| **TC-09** | Partial / combined TCP frames | Partial JSON lines split across `recv()` calls (including split multi-byte UTF-8) are buffered until `\n`; combined multi-line chunks are split in FIFO order; `MAX_LINE_BYTES` (incl. `\n`) is enforced. | Protocol (M2) + Client (M4) + Functional (M7) | `TC-09_TC-11_protocol_unit_tests.log` (`8/8 OK`) |
| **TC-10** | GUI responsiveness | Tkinter GUI main thread remains responsive during network operations/delays via background network thread + `queue.Queue` + `root.after`. | GUI (M5) + Reliability (M8) | `TC-10_gui_tests.log`, `TC-10_gui_*.png` |
| **TC-11** | Invalid / malformed / empty input | Malformed JSON, invalid UTF-8, missing/unknown `type`, missing `recipient_id` key, empty/oversized messages, and invalid usernames are rejected cleanly without crashes or broadcast fallback. | Protocol (M2) + Reliability (M8) | `TC-09_TC-11_protocol_unit_tests.log` (`9/9 OK`) + M8 E2E |
| **TC-12** | Mixed broadcast + unicast + disconnect | Overlapping broadcast, unicast, and client disconnect events maintain accurate recipient delivery; unaffected clients continue communicating cleanly. | Functional (M7) + Reliability (M8) | M7/M8 compound scenario test log |

---

## 2. Network Security & RBAC Extension (`TC-13` – `TC-16`, Issue #18 / Contract v1.2)

Added per Prof. Aburas's 2026-12-10 mandatory Network Security / Access Control update (Chapter 8):

| ID | Security Test Scenario | Expected Outcome / Acceptance Criteria | Primary Scope / Owner | Existing / Target Evidence |
|---|---|---|---|---|
| **TC-13** | Salted SHA-256 authentication (`AUTH_FAILED` & valid 3 roles) | Valid demo credentials (`admin`, `manager1`/`manager2`, `viewer1`) authenticate with correct server-assigned `role`; wrong password or unknown user receives `error(AUTH_FAILED)` and connection is closed. | Protocol (M2) + Server (M3) + Functional (M7) + Reliability (M8) | `TC-09_TC-11_protocol_unit_tests.log`, `test_server.py`, M7/M8 E2E |
| **TC-14** | Viewer read-only enforcement (`FORBIDDEN`) | Authenticated `viewer` receives broadcasts, unicasts, and `user_list`, but attempting to send a chat `message` returns `error(FORBIDDEN)` (connection stays open) and GUI disables send controls. | Router (M6) + GUI (M5) + Functional (M7) + Reliability (M8) | `test_routing.py`, `test_server.py`, `TC-10_gui_viewer_readonly.png` |
| **TC-15** | Administrator `kick` privilege enforcement | `administrator` can `kick` an active target (`system(event="kicked")` sent to target, socket closed, remaining clients receive updated `user_list`); `manager` or `viewer` attempting `kick` receives `error(FORBIDDEN)` (connection stays open). | Server (M3) + GUI (M5) + Functional (M7) + Reliability (M8) | `test_server.py`, `TC-10_gui_admin_private_kick.png`, M7/M8 E2E |
| **TC-16** | Server-side identity & role authority | Client cannot forge `sender_id`, `sender_name`, or `role` in payloads; server/router always overwrites sender metadata from the synchronized active-client registry. | Server (M3) + Router (M6) + Reliability (M8) | `test_server.py`, `test_routing.py`, M8 verification |

---

## 3. Crosswalk: Phase I Section 3.9 Error Compounding IDs → Canonical Phase II IDs

In Phase I Report Section 3.9 (*Error Compounding Testing*), 6 fault scenarios were provisionally numbered `TC-01`–`TC-06`. When writing **Section 4.2** and **Section 4.3**, use the canonical Phase II IDs (`TC-01`–`TC-16`) and note the mapping below once for traceability:

| Phase I Section 3.9 Provisional ID | Scenario Description | Canonical Phase II ID |
|---|---|---|
| Phase I 3.9 `TC-01` | Client disconnects during broadcast; other active clients continue receiving messages | **TC-06** |
| Phase I 3.9 `TC-02` | Server shuts down unexpectedly; clients detect connection loss and show an error | **TC-07** |
| Phase I 3.9 `TC-03` | Unicast target disconnects / invalid target; failure reported without broadcast fallback | **TC-05** |
| Phase I 3.9 `TC-04` | Repeated connections/disconnections; registry and sockets are cleaned up | **TC-08** |
| Phase I 3.9 `TC-05` | Network delay during messaging; Tkinter GUI remains responsive | **TC-10** |
| Phase I 3.9 `TC-06` | Concurrent broadcast/unicast and disconnection; routing remains correct for unaffected clients | **TC-12** |

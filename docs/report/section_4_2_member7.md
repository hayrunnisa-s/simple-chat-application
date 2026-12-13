# 4.2 Project Design Approach Testing

**Author:** Member 7 (`@tubatr`)  
**Reviewer:** Member 9  
**Execution date:** 13 December 2026  
**Project:** Simple Chat Application, COME413 Group 6, Phase II

## 4.2.1 Objectives and Test Basis

This section presents the functional and role-based access-control verification of the integrated Simple Chat Application. Testing addressed server registration, concurrent client connections, broadcast and unicast routing, disconnection and recovery, TCP message framing, graphical user-interface (GUI) responsiveness, malformed inputs, authentication, and access control. The canonical scenario definitions were taken from `docs/TEST_MATRIX_SPEC.md`: TC-01 to TC-12 cover core functionality, and TC-13 to TC-16 cover the security and role-based access-control extension. The detailed traceability matrix is available in `docs/test-evidence/TC-01_TC-16_functional_matrix_member7.md`.

Evidence was collected at three distinct levels: (i) Member 7 functional tests against a real TCP server process; (ii) the existing protocol, server, routing, client-network, and GUI tests developed across the group; and (iii) manually recorded Tkinter screenshots. A canonical scenario was considered covered when its acceptance criteria were supported by successful tests across these stated levels. This does not imply that all sixteen scenarios were implemented as separate end-to-end GUI tests.

## 4.2.2 Environment and Repeatable Test Procedure

The tests ran on Windows 11 (`Windows-11-10.0.26300-SP0`) with Python 3.13.5. The functional harness used local TCP connections over `127.0.0.1` and started the server in a separate Python subprocess on a dynamically selected port. Clients exchanged newline-delimited JSON frames. Assertions checked event types, client identifiers, recipient isolation, error codes, and connection closure. The TC-12 scenario used four TCP clients and a synchronization barrier to initiate broadcast, unicast, and disconnection operations together. Manual GUI scenarios used the local server endpoint `127.0.0.1:5000`.

The Member 7 test sources comprised `tests/test_functional.py` (14 functional methods) and five dedicated scenario tests: `tests/test_tc05_member7.py`, `tests/test_tc08_member7.py`, `tests/test_tc10_member7.py`, `tests/test_tc12_member7.py`, and `tests/test_tc15_member7.py`. The complete suite also included the group's existing test modules. The final command was `python -m unittest discover -s tests -v`. **All 109 discovered tests passed in 29.573 seconds with exit code 0.** The complete result was saved in `docs/test-evidence/full_suite_final_member7.log`. Additional observations were recorded in `functional_observed_member7.log`, `functional_run_member7.log`, and `TC-12_mixed_operations_member7_observed.log`, all under `docs/test-evidence/`.

## 4.2.3 Functional Test Matrix and Observed Results

Table 4.2.1 summarizes the sixteen canonical scenarios against the final test evidence. **PASS** denotes successful coverage of the stated acceptance criteria at the identified testing layer; it is not a claim that every condition was verified in one Member 7 end-to-end test. For example, TC-09 relies on protocol unit tests, TC-06 includes a deliberately injected send failure, and TC-10 uses a simulated two-second networking delay. The detailed matrix identifies the corresponding test methods and evidence filenames.

**Table 4.2.1. Canonical Phase II functional and security scenario summary.**

| ID | Principal verification evidence | Status |
|---|---|---|
| TC-01 | Authenticated real TCP login; `test_registration_and_duplicate_join` checks registration behavior; connected-client screenshot. | PASS |
| TC-02 | `test_concurrent_joins_preserve_handshake_and_final_list` checks six simultaneous joins, unique IDs and consistent lists; three-client GUI screenshot. | PASS |
| TC-03 | `FUNC-03` checks one broadcast delivery to each other client without sender echo; GUI screenshot. | PASS |
| TC-04 | `FUNC-04` checks target-only unicast delivery, with a later broadcast marker excluding unintended private delivery. | PASS |
| TC-05 | `FUNC-05` and `FUNC-13` cover unknown, self and offline recipients; `test_tc05_empty_recipient` covers an empty recipient and no fallback broadcast. | PASS |
| TC-06 | `test_one_failed_send_does_not_interrupt_broadcast` injects a send failure and checks remaining delivery, departure events and registry consistency; `FUNC-09` covers real abrupt disconnect. | PASS |
| TC-07 | `FUNC-10` observes EOF after forced server termination; `test_connection_lost` checks GUI return to login; controlled shutdown test and screenshot provide additional evidence. | PASS |
| TC-08 | `FUNC-11` checks ten connection cycles; `test_ten_disconnects_release_workers_and_sockets` verifies active records, workers, threads and server-side sockets are cleaned each cycle. | PASS |
| TC-09 | Eight `TestFrameBufferTC09` tests check split and combined frames, UTF-8 handling, FIFO parsing and the maximum frame boundary. | PASS |
| TC-10 | `test_gui_remains_responsive_during_slow_connection` confirms Tk event-loop activity during a simulated two-second network call; GUI uses background threads and `root.after`. | PASS |
| TC-11 | Nine `TestValidationTC11` cases cover malformed and invalid fields; real TCP tests cover malformed JSON recovery and oversized unterminated frame rejection. | PASS |
| TC-12 | `test_tc12_mixed_broadcast_unicast_disconnect` verifies concurrent activity, recipient isolation, departure notice and subsequent communication using four real TCP clients. | PASS |
| TC-13 | `FUNC-01` and `FUNC-02` verify three authenticated roles, invalid credentials, `AUTH_FAILED` and connection closure; protocol tests cover salted SHA-256 properties. | PASS |
| TC-14 | Viewer receives messages but cannot send; server and GUI tests cover read-only restrictions, private-message receipt, user lists and continued connection. | PASS |
| TC-15 | Server tests verify administrator `kicked` event, closure and user-list updates; `test_forbidden_kick_keeps_connections_open` verifies manager/viewer rejection and continued communication. | PASS |
| TC-16 | Server integration tests confirm forged role and sender fields are disregarded and authoritative sender metadata is used. | PASS |

**All 16 canonical scenarios were assigned PASS with the testing layers and limitations stated above; the final automated suite passed 109/109 tests.** These are separate measures: the suite total counts individual test methods, whereas the matrix traces acceptance criteria to one or more tests and observations.

The dedicated TC-12 test combined actions that otherwise could be verified in isolation. Four clients connected to a real server, and synchronized workers initiated an administrator broadcast, a manager-to-manager unicast, and a viewer disconnection. The target received exactly one copy of each intended message. The administrator received neither a private-message leak nor an echo of its own broadcast. The departing viewer generated a `left` notification, and a subsequent broadcast reached the unaffected clients. The test also wrote `docs/test-evidence/TC-12_mixed_operations_member7_observed.log`.

## 4.2.4 Manual GUI Evidence

The Tkinter application was exercised through administrator, manager, and viewer windows to document login, multiple connected sessions, broadcast, private messaging, viewer read-only controls, administrator kick behavior, manager restrictions, and connection-loss feedback. During an earlier forced server shutdown, the client displayed a Windows connection-reset message (`WinError 10054`) and returned to a disconnected/login state. This screenshot documents the visible response; it is not a timed measurement of recovery. Table 4.2.2 lists the nine screenshots recorded under `docs/test-evidence/`.

**Table 4.2.2. Member 7 manual GUI screenshot index.**

| Scenario | Evidence filenames |
|---|---|
| Login and TC-01 | `GUI_login_screen_member7.png`; `TC-01_admin_connected_member7.png` |
| TC-02 | `TC-02_three_clients_member7.png` |
| TC-03 | `TC-03_broadcast_member7.png` |
| TC-04 | `TC-04_unicast_member7.png` |
| TC-07 | `TC-07_server_shutdown_member7.png` |
| TC-14 | `TC-14_viewer_readonly_member7.png` |
| TC-15 | `TC-15_admin_kick_result_member7.png`; `TC-15_manager_no_kick_member7.png` |

Screenshots serve as supplementary visual evidence, not substitutes for network assertions. In particular, a private-message isolation guarantee cannot be established from an unrelated user's displayed conversation alone; it was checked through automated recipient-delivery assertions.

## 4.2.5 Authentication and Role-Based Access Control

The real TCP functional tests confirmed that valid demonstration credentials were assigned the correct server-controlled `administrator`, `manager`, and `viewer` roles. Incorrect passwords and unknown accounts resulted in `AUTH_FAILED` and connection closure. A viewer could not send chat messages but continued to receive authorized traffic. Only an administrator could remove a client; forbidden kick attempts by managers and viewers returned `FORBIDDEN` without preventing subsequent communication. The administrator kick integration test additionally checked the target's `kicked` event, socket closure and updated membership notifications.

Server integration tests also submitted deliberately forged role and sender information. A viewer's claimed `administrator` role was ignored, and spoofed `sender_id` and `sender_name` fields were replaced by the server-authoritative identity. Existing protocol tests exercised salted SHA-256 authentication properties. These results demonstrate the tested local access-control behavior, not a comprehensive production security audit.

## 4.2.6 Phase I–Phase II Traceability

Phase I Section 3.9 previously used provisional identifiers TC-01 to TC-06 for six fault-compounding cases. The Phase II report uses the canonical TC-01 to TC-16 identifiers from `docs/TEST_MATRIX_SPEC.md`, Section 3. Table 4.2.3 provides the required correspondence to prevent identical numbers from being mistaken for the same scenario across project phases.

**Table 4.2.3. Phase I provisional identifiers mapped to canonical Phase II scenarios.**

| Phase I ID | Scenario | Phase II ID |
|---|---|---|
| TC-01 | Client disconnect during broadcast | TC-06 |
| TC-02 | Unexpected server shutdown | TC-07 |
| TC-03 | Disconnected or invalid unicast recipient | TC-05 |
| TC-04 | Repeated connection and disconnection | TC-08 |
| TC-05 | GUI responsiveness during network delay | TC-10 |
| TC-06 | Concurrent broadcast, unicast and disconnect | TC-12 |

## 4.2.7 Limitations and Review

Scenario coverage combined different evidence layers, and several test conditions were controlled simulations. For TC-06, a deterministic `BrokenPipeError` was injected to reproduce a failed recipient send while other delivery proceeded. For TC-07, a real forced-shutdown TCP test, a GUI connection-loss handler test, and a manual GUI screenshot were used together rather than a single automated real-server/Tk failure-and-timing test. For TC-10, Tkinter responsiveness was measured during a two-second delay in a test network object's `connect` method, not during a delayed external server response. TC-09 framing and some TC-11 validation behaviors were verified at the protocol level; these were not misrepresented as separate Member 7 GUI end-to-end tests.

During an earlier exploratory attempt, sending an unterminated `MAX_LINE_BYTES + 1000` payload did not yield a captured error response in Member 7's test harness. The subsequently executed boundary-sized `MAX_LINE_BYTES` test passed and the repository's frame-boundary tests also passed. This does not establish why the earlier larger-payload attempt was inconclusive, and the unconfirmed observation should not be described as a verified defect or as a passing larger-payload test.

The final suite recorded no failing test methods. Before Issue #9 is merged, Member 9 should review the evidence, confirm that the updated matrix and this section agree with the repository, and request any amendments. Member 2 should integrate the reviewed Section 4.2 into the master report. Any reproducible future defect should be logged with reproduction steps, expected and observed results, environment information, and supporting logs.

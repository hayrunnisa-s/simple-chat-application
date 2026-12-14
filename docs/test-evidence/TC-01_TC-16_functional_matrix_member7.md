# Canonical Phase II Functional and RBAC Test Matrix — Member 7

**Project:** Simple Chat Application — COME413 Group 6, Phase II  
**Issue:** #9 — Functional Testing (Member 7, `@tubatr`); reviewer: Member 9  
**Canonical source:** `docs/TEST_MATRIX_SPEC.md` — Phase II TC-01 through TC-16  
**Verification date:** 2026-12-13  
**Environment:** Windows 11, Python 3.13.5, localhost TCP `127.0.0.1`; separate real-server processes for Member 7 functional tests.  
**Final automated suite:** `python -m unittest discover -s tests -v` — **109 tests executed, OK, exit code 0, 29.573 seconds**.  
**Final suite evidence:** `docs/test-evidence/full_suite_final_member7.log`.

## Interpretation of results

**PASS** means the canonical acceptance criteria have supporting successful checks across the evidence layers named in the row. **PASS does not imply that every subcondition was verified in a single end-to-end test or by Member 7 alone.** Evidence may combine Member 7 real-TCP functional tests, existing server/router/protocol tests, GUI unit tests, and manually captured GUI screenshots. Simulated faults and delays are explicitly identified. Internal `FUNC-xx` method names are **not** canonical TC numbers.

| Canonical ID | Acceptance criteria | Verification and evidence | Result / testing layer |
|---|---|---|---|
| **TC-01** | Server listens; authenticated client connects; exactly one active registration. | `TestFunctional.test_func01_login_roles`; `TestChatServer.test_registration_and_duplicate_join`; `TC-01_admin_connected_member7.png`. | **PASS** — real TCP + server integration + GUI screenshot. |
| **TC-02** | Concurrent clients receive unique IDs and up-to-date `user_list`. | `TestChatServer.test_concurrent_joins_preserve_handshake_and_final_list` (six concurrent sign-ins with unique IDs and consistent lists); `FUNC-01` (sequential three-account real TCP checks); `TC-02_three_clients_member7.png`. | **PASS** — concurrent server integration + functional and GUI evidence. |
| **TC-03** | Broadcast goes once to each other active client; no sender echo. | `FUNC-03` verified manager broadcast delivered once to admin and viewer, with zero sender copies; `TC-03_broadcast_member7.png`. | **PASS** — Member 7 real TCP E2E. |
| **TC-04** | Unicast reaches only selected active recipient. | `FUNC-04` verified viewer received the private message and unrelated admin received only the later broadcast marker; `TC-04_unicast_member7.png`. | **PASS** — Member 7 real TCP E2E. |
| **TC-05** | Offline, unknown, empty-string, and self recipient IDs yield `INVALID_RECIPIENT`; no broadcast fallback. | `FUNC-05` unknown/self cases; `FUNC-13` offline case; `TestTC05EmptyRecipient.test_tc05_empty_recipient` sent an empty recipient directly as raw JSON and checked rejection and absence of leaked delivery via a follow-up marker; existing routing validation. | **PASS** — Member 7 real TCP E2E + routing tests. |
| **TC-06** | Client failure during broadcast is removed once; other users continue receiving messages. | `TestChatServer.test_one_failed_send_does_not_interrupt_broadcast` injects a deterministic `BrokenPipeError`, asserts delivery to healthy recipient, leave/user-list events and consistent registry; `FUNC-09` confirms real abrupt client disconnect and continued communication. | **PASS** — server integration with simulated send failure + real TCP disconnect. |
| **TC-07** | Unexpected server loss causes disconnected/error state; Tk GUI recovers without freezing. | `FUNC-10` force-terminates real server and observes TCP EOF; `TestChatApp.test_connection_lost` injects connection-loss events and verifies cleared `client_id` and return to connect screen; `TestChatServer.test_shutdown_closes_authenticated_and_pending_sockets` covers graceful shutdown; `TC-07_server_shutdown_member7.png` documents manual GUI observation. | **PASS** — real TCP shutdown + simulated GUI event + manually observed GUI. **Limit:** the GUI's unexpected-shutdown path was not measured by a single automated real-server+Tk scenario. |
| **TC-08** | Repeated reconnects leave no stale registry entries, client-worker threads, or server-side sockets. | `FUNC-11` repeats 10 real TCP connects/disconnects and checks final user list; `TestChatServer.test_eof_reconnect_and_graceful_disconnect`; `TestClientNetwork.test_reconnect` (mocked API); `TestTC08ResourceCleanup.test_ten_disconnects_release_workers_and_sockets` verifies removal from `_active`/`_workers`, terminated worker and closed server-side socket on each of 10 cycles. | **PASS** — real TCP + server-side resource cleanup + client API unit test. |
| **TC-09** | Partial/combined TCP frames, split UTF-8, FIFO line order, and exact maximum-line boundary. | All eight `TestFrameBufferTC09` cases in `tests/test_protocol.py` passed in final suite, including byte-by-byte multibyte UTF-8 and exact `MAX_LINE_BYTES` boundary. | **PASS** — protocol unit layer; not claimed as separate Member 7 E2E framing test. |
| **TC-10** | Tk GUI remains responsive during delayed networking through background work and `root.after` queue processing. | `TestTC10Responsiveness.test_gui_remains_responsive_during_slow_connection`: mocked network `connect` sleeps 2 seconds; GUI processes a scheduled 100 ms heartbeat within 1.2 seconds while network work remains unfinished. Code uses `ChatApp._spawn` background thread and GUI `root.after` polling. | **PASS** — live Tk event-loop test with simulated network delay; not a real externally delayed server. |
| **TC-11** | Malformed JSON, UTF-8, missing/unknown type, omitted recipient key, empty/oversized message, invalid username rejected safely without crash/fallback. | Nine `TestValidationTC11` protocol tests passed; `FUNC-14` checks malformed JSON recovery and `FRAME_TOO_LARGE`/close on an unterminated `MAX_LINE_BYTES` frame; `TestChatServer.test_oversized_unterminated_frame_closes_connection` and invalid-name/password handling passed. | **PASS** — protocol unit + real TCP integration. **Limit:** a previous attempt to send `MAX_LINE_BYTES + 1000` bytes did not capture a definitive error; that exact larger-payload attempt is **not** claimed as successful evidence. |
| **TC-12** | Overlapping broadcast, unicast and disconnect preserve recipient isolation and continued operation. | `TestTC12MixedTraffic.test_tc12_mixed_broadcast_unicast_disconnect` uses four real TCP clients and concurrent actions; asserts one broadcast and one private delivery to target, no private-message leak/echo, viewer leave notice and successful follow-up communication. `TC-12_mixed_operations_member7_observed.log`. | **PASS** — dedicated Member 7 real TCP E2E. |
| **TC-13** | Salted SHA-256 authentication; valid administrator/manager/viewer roles; invalid credentials yield `AUTH_FAILED` and socket close. | `FUNC-01` checks three roles; `FUNC-02` checks bad credentials, error and close; `TestSecurityRBAC` protocol tests cover demo credentials and salted hash properties. | **PASS** — real TCP authentication + unit-level hash checks. |
| **TC-14** | Viewer receives broadcast, unicast and user list; sending produces `FORBIDDEN` without disconnect; GUI controls disabled. | `FUNC-06` confirms `FORBIDDEN` and subsequent broadcast; `FUNC-04` delivers private message to viewer; `TestChatServer.test_viewer_cannot_send_or_kick_but_can_still_receive`; `TestChatApp.test_viewer_is_read_only`; `TestTC15Connections.test_forbidden_kick_keeps_connections_open` confirms viewer still receives messages after a forbidden kick; `TC-14_viewer_readonly_member7.png`. | **PASS** — real TCP + server/GUI tests + screenshot. |
| **TC-15** | Administrator kick produces `kicked`, socket closure and updated user list; manager/viewer kick rejected with `FORBIDDEN` while they remain connected. | `FUNC-07` and `FUNC-08`; `TestChatServer.test_admin_kick_removes_only_target_once` asserts target `kicked`, EOF, leave/user-list updates and remaining communication; `TestChatServer.test_viewer_cannot_send_or_kick_but_can_still_receive`; `TestTC15Connections.test_forbidden_kick_keeps_connections_open` verifies manager and viewer forbidden errors and post-error communication; `TC-15_admin_kick_result_member7.png`, `TC-15_manager_no_kick_member7.png`. | **PASS** — real TCP + server/GUI tests + screenshots. |
| **TC-16** | Server, not client payload, decides `sender_id`, `sender_name` and role; spoofed metadata cannot change effective authority. | `TestChatServer.test_client_cannot_assign_its_own_role` supplies forged `role=administrator` for viewer and receives `role=viewer`; `TestChatServer.test_delivery_identity_and_recipient_isolation` supplies forged sender fields and verifies server-corrected ID/name at recipient. Both passed. | **PASS** — server integration (crafted raw payloads). |

## Evidence index

**Final overall test run:** `docs/test-evidence/full_suite_final_member7.log` — **109/109, OK**.  
**Member 7 functional observations:** `docs/test-evidence/functional_observed_member7.log`, `docs/test-evidence/functional_run_member7.log`.  
**Dedicated mixed-traffic observations:** `docs/test-evidence/TC-12_mixed_operations_member7_observed.log`.  
**Additional test files:** `tests/test_tc05_member7.py`, `tests/test_tc08_member7.py`, `tests/test_tc10_member7.py`, `tests/test_tc12_member7.py`, `tests/test_tc15_member7.py`.  
**Other existing tests:** `tests/test_server.py`, `tests/test_protocol.py`, `tests/test_network.py`, `tests/test_gui.py`, `tests/test_routing.py`.

### Manual GUI screenshots supplied by Member 7

| Scenario | File under `docs/test-evidence/` |
|---|---|
| GUI login | `GUI_login_screen_member7.png` |
| TC-01 | `TC-01_admin_connected_member7.png` |
| TC-02 | `TC-02_three_clients_member7.png` |
| TC-03 | `TC-03_broadcast_member7.png` |
| TC-04 | `TC-04_unicast_member7.png` |
| TC-07 | `TC-07_server_shutdown_member7.png` |
| TC-14 | `TC-14_viewer_readonly_member7.png` |
| TC-15 (admin) | `TC-15_admin_kick_result_member7.png` |
| TC-15 (manager) | `TC-15_manager_no_kick_member7.png` |

Screenshot filenames were confirmed from the working-tree listing; image contents should be visually reviewed before final report inclusion. Screenshots complement rather than replace automated assertions.

## Phase I → canonical Phase II ID crosswalk

As required by `docs/TEST_MATRIX_SPEC.md` §3, the earlier Phase I Section 3.9 IDs map as follows:

| Phase I ID | Phase II canonical ID |
|---|---|
| TC-01 | **TC-06** |
| TC-02 | **TC-07** |
| TC-03 | **TC-05** |
| TC-04 | **TC-08** |
| TC-05 | **TC-10** |
| TC-06 | **TC-12** |

Report §4.2 should refer to these **canonical Phase II IDs**, disclose the test layer of each assertion, and cite the named evidence files. Member 9 reviews Issue #9 before merge. Do not treat the successful suite as proof of untested production conditions or of UI behavior beyond the checks described here.

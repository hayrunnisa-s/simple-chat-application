# Chapter 4 — Section 4.1.6 Draft (Owner: Member 6 | Reviewer: Member 8)

> **Status:** Ready for Member 8 peer review (aligned with Protocol Contract v1.2 RBAC Security and `COME413_Group6_Master_Report.docx`).

---

### 4.1.6 Broadcast/Unicast Routing and Integration Workflow

Building on the centralized client–server architecture and message-routing design defined in Phase I (Section 3.6 and Figure 3.1), the message-routing logic for the Phase II prototype was implemented in `server/router.py` in alignment with `docs/PROTOCOL_CONTRACT.md` (v1.2). Rather than coupling routing directly to socket I/O or registry locks, `route_message()` was designed as a pure decision function accepting `sender_id`, the incoming `message` dictionary, and an immutable `ActiveClientsSnapshot` (`dict[str, dict[str, str]]` mapping active `client_id` values to `sender_name` and `role`), returning a frozen `RoutingResult(deliveries, error_for_sender)` dataclass.

Within `route_message()`, incoming chat messages were evaluated in a deterministic sequence to enforce both protocol validity and Role-Based Access Control (RBAC):
1. **Payload and registration check:** Non-dictionary payloads return `INVALID_PAYLOAD`, and any `sender_id` absent from `active_clients` returns `NOT_REGISTERED` without mutating input structures.
2. **Role enforcement:** Before inspecting `recipient_id`, entries with role `"viewer"` are rejected with `FORBIDDEN` (`"Viewer role is read-only and cannot send messages."`), preserving read-only access for viewer accounts.
3. **Recipient validation and routing mode:** Missing `"recipient_id"` keys return `INVALID_PAYLOAD`; whitespace-only or non-string non-`None` targets and self-targeted unicast (`recipient_id == sender_id`) return `INVALID_RECIPIENT`. When `recipient_id` is explicitly `None`, the message is broadcast once to every active client except `sender_id` (yielding an empty delivery list when no other client is active). When `recipient_id` names an active target in `active_clients`, unicast delivery is produced solely for that `client_id`; offline or unknown targets return `INVALID_RECIPIENT` without falling back to broadcast.
4. **Sender and timestamp normalization:** Outgoing chat frames are constructed via `build_chat_message()` using `sender_id` and `sender_name` from `active_clients` (overriding any client-supplied sender fields) and preserving or generating an ISO-8601 `timestamp`. Administrative `kick` commands were kept outside `route_message()` to be handled directly by the server and handler layer.

Unit tests for the routing module were implemented in `tests/test_routing.py` and executed via `python -m unittest tests.test_routing -v` (`8/8` tests passed; archived in `docs/test-evidence/TC-03_TC-05_routing_unit_tests.log`), covering broadcast delivery and sender exclusion (`TC-03`), unicast delivery to a single active recipient (`TC-04`), offline/empty/self recipient rejection without broadcast fallback (`TC-05`), unregistered senders, `viewer` `FORBIDDEN` enforcement, missing `recipient_id` (`INVALID_PAYLOAD`), sender spoofing override, and immutability of input snapshots and payloads. The routing rules and integration responsibilities are summarized in Table 4.3.

**Table 4.3.** Summary of `server/router.py` routing rules and integration coordination responsibilities.

| Scenario / Responsibility | Input / Condition | Router Output / Action | Integration Scope |
|---|---|---|---|
| Broadcast (`TC-03`) | Registered non-viewer, `recipient_id is None` | `(target_id, chat_msg)` for all active `target_id != sender_id` | Server handler sends each frame over TCP |
| Unicast (`TC-04`) | Registered non-viewer, active `recipient_id != sender_id` | Single `(recipient_id, chat_msg)` delivery | Server handler sends frame to target only |
| Invalid/offline target (`TC-05`) | Unknown, offline, empty, or self `recipient_id` | `deliveries=[]`, `error_for_sender` with `INVALID_RECIPIENT` | No broadcast fallback; error returned to sender |
| Read-only `viewer` RBAC | `active_clients[sender_id]["role"] == "viewer"` | `deliveries=[]`, `error_for_sender` with `FORBIDDEN` | Checked prior to `recipient_id` validation |
| Missing `recipient_id` key | `"recipient_id" not in message` | `deliveries=[]`, `error_for_sender` with `INVALID_PAYLOAD` | Prevents accidental broadcast on omitted field |
| Integration coordination | Multi-module assembly (`common`, `server`, `client`, `tests`) | Snapshot handoff and end-to-end routing verification | Module owners integrate own code; Member 6 coordinates checklist |

For system integration, coordination was structured around frozen interface contracts (`common/protocol.py`, `common/validation.py`, and `server/router.py`) so each module owner integrated their component into the shared repository while routing rules and end-to-end acceptance checks (`TC-03`–`TC-05` and multi-client message flow) were verified together. Because `route_message()` is stateless and lock-free, the server handler layer remains responsible for acquiring a consistent snapshot of active clients, dispatching `deliveries` or `error_for_sender`, and cleaning up disconnected sockets.

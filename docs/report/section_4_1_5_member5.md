# Chapter 4 — Section 4.1.5 Draft (Owner: Member 5 | Reviewer: Member 8)

> **Status:** Ready for Member 8 peer review (aligned with Protocol Contract v1.2 RBAC Security, merged in PR #26, and `COME413_Group6_Master_Report.docx`).
>
> **Numbering note for Member 2:** Section 4.1.6 already uses Table 4.4. This draft uses **Figures 4.1–4.3** and **Tables 4.5–4.6** provisionally; please renumber during master integration if Sections 4.1.3–4.1.4 add earlier figures or tables.

---

### 4.1.5 Tkinter Graphical User Interface Design and Implementation

The desktop client interface was implemented in `client/gui.py` using only Python’s standard `tkinter` and `tkinter.ttk` toolkit [11], consistent with the standard-library-only decision described in Section 4.1.1. Following the Phase I design goal of keeping the interface state consistent with the communication state (Section 2.3, [23]) and the usability recommendations reported for instant messaging applications [1], [2], the GUI was organised around two screens: a login screen and a two-pane chat window. The interface does not open sockets itself; all TCP communication is delegated to Member 4’s `ClientNetwork` class (`client/network.py`, Section 4.1.4), and all protocol constants and input validators are imported from `config.py` and `common/validation.py` (Section 4.1.2).

**Threading model and responsiveness.** Tkinter widgets are not thread-safe, so the GUI was restricted to the Tk main thread. `ClientNetwork` runs a background receive thread that places decoded server frames (`welcome`, `message`, `user_list`, `system`, `error`) and client-local events (`status`, `local_error`) into a shared `queue.Queue` [10]. The GUI drains this queue on the main thread every `GUI_POLL_INTERVAL_MS` (`50 ms`) using `root.after()`, and dispatches each event to a dedicated handler method (`_on_welcome`, `_on_user_list`, `_on_message`, `_on_system`, `_on_error`, `_on_local_error`, `_on_status`). Unknown event types are ignored rather than raising exceptions. Because `ClientNetwork.connect()` blocks for up to `CONNECT_TIMEOUT_SECONDS` (`5 s`) during the TCP handshake, the GUI invokes `connect()` and `disconnect()` on short-lived daemon worker threads [9]; their results reach the GUI only through the same event queue. This design keeps the window responsive while connecting, while waiting for the server, and while messages arrive, which supports the GUI responsiveness scenario (TC-10) verified in Sections 4.2 and 4.3.

**Login and authentication.** The login screen (Figure 4.1) contains `Username`, `Password`, `Server host`, and `Port` fields. The password field is masked (`show="*"`) as required by the contract (Section 6.2). Before any connection attempt, inputs are checked locally with `validate_username()`, `validate_password()`, and `validate_host_port()`, and validation messages are displayed under the form without contacting the server. After the server returns `welcome`, the password field is cleared and the server-assigned `client_id` and `role` are displayed in the sidebar and status bar (for example, `Connected as viewer1 (viewer)`). If the server replies with `AUTH_FAILED`, `INVALID_USERNAME`, or `FRAME_TOO_LARGE` and closes the connection, the GUI returns to (or stays on) the login screen and shows the error code and message. Connection failures reported by `ClientNetwork` as `local_error` followed by `status: disconnected` (for example, a refused TCP connection) re-enable the Connect button and display the reason.

**Chat window and recipient selection.** The chat window (Figure 4.2) uses a conversation list on the left and the selected conversation on the right. Recipient selection was mapped directly onto the protocol’s routing modes: the pinned *Everyone* conversation sends `message` frames with `recipient_id = null` (broadcast), while each other online user from the latest `user_list` gets a private conversation that sends frames with `recipient_id` set to that user’s `client_id` (unicast). The user’s own entry is excluded from the list. Incoming messages are assigned to a conversation by `conversation_key()`: frames with `recipient_id = null` go to *Everyone*, and unicast frames go to the sender’s private conversation. Each conversation keeps its own history (bounded to 500 rendered items), last-message preview, timestamp, and unread counter, and the window title shows the total unread count. Because the server does not echo messages back to the sender (Contract Section 2.6), successfully queued outgoing messages are rendered locally as right-aligned bubbles. Messages are drawn on a `tk.Canvas` as rounded bubbles with stable per-sender name colours, and ISO-8601 UTC timestamps are converted to local `HH:MM`. Message length is limited to `MAX_MESSAGE_LENGTH` (`2,000` characters) with a live character counter. A status bar with a coloured connection indicator (connected, connecting, disconnected) and a dark/light theme toggle completes the layout. When a user leaves, an empty private conversation is removed, whereas a conversation with history is kept and marked offline, and sending to it is disabled.

**Role-based user experience.** The GUI reflects, but does not replace, the server-side RBAC enforcement described in Sections 4.1.2 and 4.1.6. For the `viewer` role, the message entry and Send button are disabled and the composer shows `Read-only account (viewer)` (Figure 4.3); incoming broadcast messages, `user_list` updates, and `system` notices are still displayed. For the `administrator` role, a *Kick* button is shown in the header of the open private conversation and calls `ClientNetwork.send_kick(target_id)`; it is disabled for the *Everyone* conversation and for offline users, and hidden for `manager` and `viewer`. If an administrator kicks a client, the target receives `system(event="kicked")`, its connection is closed by the server, and its GUI returns to the login screen showing the kick reason, while remaining clients receive the updated `user_list`. Server responses such as `FORBIDDEN` remain visible as error notices if they occur. The event-to-GUI behaviour is summarised in Table 4.5.

**Table 4.5.** GUI handling of network queue events in `client/gui.py` (Contract v1.2, Section 6.2).

| Queue Event | Source | GUI Reaction |
|---|---|---|
| `status` (`connecting` / `connected`) | `ClientNetwork` (local) | Updates status bar text and indicator colour; Connect button stays disabled while connecting |
| `status` (`disconnected`) | `ClientNetwork` (local) | Ends the session, clears conversations, returns to the login screen with the stored reason |
| `welcome` | Server | Stores `client_id`, `sender_name`, `role`; clears password; opens chat window; applies role UX |
| `user_list` | Server | Creates/updates one private conversation per other online user; marks departed users offline |
| `message` | Server | Appends to *Everyone* (broadcast) or the sender’s private conversation (unicast); updates unread count |
| `system` (`joined` / `left` / `kicked` / `server_shutdown`) | Server | Shows a centred notice in *Everyone*; stores kick/shutdown reason for the login screen |
| `error` (`AUTH_FAILED`, `INVALID_USERNAME`, `FRAME_TOO_LARGE`) | Server | Treated as connection-closing: returns to the login screen with code and message |
| `error` (other codes, e.g. `FORBIDDEN`, `INVALID_RECIPIENT`) | Server | Shown as an inline warning in the active conversation; connection stays open |
| `local_error` | `ClientNetwork` (local) | Before login: shown on the login form; during a session: shown as an inline warning |

**Testing.** GUI behaviour was verified with 28 `unittest` tests [13] in `tests/test_gui.py`, summarised in Table 4.6. Widget tests drive a real `ChatApp` instance with a recording stub that implements the same public methods as `ClientNetwork`, and inject protocol events directly into the GUI queue. Two end-to-end tests start the real `ChatServer` (Section 4.1.3) on an ephemeral port and connect GUI instances through the real `ClientNetwork`, using the demo accounts. All 28 GUI tests passed; the execution log is archived in `docs/test-evidence/TC-10_gui_tests.log`. After the GUI was merged into `main` (PR #26), the complete repository suite (`python3 -m unittest`) ran 90 tests on macOS with result `OK`.

**Table 4.6.** Summary of executed GUI tests in `tests/test_gui.py`.

| Test Class | Verified Scenarios | Tests Run | Observed Result |
|---|---|---|---|
| `TestHelpers` | Conversation mapping (broadcast vs. unicast), user labels (`sender_name`), timestamp formatting, colour/shape helpers, fallback validators | 5 | 5/5 Passed |
| `TestChatApp` | Login validation and masked/cleared password; per-user conversations without self; broadcast vs. unicast send; separate histories, unread counters, previews; offline users; empty messages; `AUTH_FAILED`, refused connection, connection loss; viewer read-only; administrator kick and its absence for manager; kicked client returns to login; theme toggle; Enter-to-send; unknown events ignored | 20 | 20/20 Passed |
| `TestEndToEnd` | Real `ChatServer` + `ClientNetwork` + GUI: administrator broadcast and unicast to a viewer, viewer composer disabled, administrator kick, and wrong password (`AUTH_FAILED`) | 2 | 2/2 Passed |
| `TestFakeNetwork` | Offline demo network (`client/fake_network.py`) event sequence and `INVALID_RECIPIENT` | 1 | 1/1 Passed |
| **Total** | **GUI unit, widget, and end-to-end verification** | **28** | **28/28 Passed** |

**Figure 4.1.** Login screen with username, masked password, server host, and port fields (`docs/test-evidence/TC-10_gui_login.png`).

**Figure 4.2.** Administrator view: conversation list (*Everyone* broadcast and private conversations) and an open private conversation with the *Kick* control (`docs/test-evidence/TC-10_gui_admin_private_kick.png`).

**Figure 4.3.** Viewer view: incoming broadcast messages and join notices are displayed, while the composer is disabled as read-only (`docs/test-evidence/TC-10_gui_viewer_readonly.png`).

---

## Chapter 8 Input (Member 5 — GUI)

**8.1 Conclusion (achieved):**
- A standard-library Tkinter client was integrated with the real TCP networking layer; network I/O runs off the Tk main thread and results are handed over through `queue.Queue` polling, so the interface did not block during connection or message reception.
- The GUI implemented the Contract v1.2 security UX: masked password login, server-assigned role display, read-only viewer interface, and an administrator-only kick control.
- Broadcast and unicast were presented as separate conversations, and all contract error codes were mapped to either a login-screen error (connection-closing codes) or an inline warning.

**8.2 Limitations and future work:**
- Conversations are keyed by the server-assigned `client_id`; a user who reconnects receives a new identifier and therefore appears as a new conversation, while the previous one remains offline. A persistent user identity would allow history to be merged.
- Message history exists only in memory for the current session; it is lost when the client disconnects or closes.
- The GUI shows administrative controls according to the role in `welcome`, but security relies on server-side enforcement; credentials are sent without TLS (see Section 8.2 general limitations).
- GUI testing was automated at widget level and with a local end-to-end server; usability was not evaluated with external users.

---

## Pre-Submission Mini-Checklist (Member 5)
- [ ] **r1:** Heading number (`4.1.5`) and Word Heading style (`Heading 3`) match the master template.
- [x] **r2:** All in-text citations (`[1]`, `[2]`, `[9]`–`[11]`, `[13]`, `[23]`) exist in the unified `REFERENCES` section of `COME413_Group6_Master_Report.docx`.
- [x] **r3:** Tables 4.5–4.6 and Figures 4.1–4.3 have numbered captions and in-text references.
- [ ] **r4:** Test counts match `docs/test-evidence/TC-10_gui_tests.log` (log to be committed with this section).
- [ ] **r5:** Pending peer review sign-off by **Member 8**.

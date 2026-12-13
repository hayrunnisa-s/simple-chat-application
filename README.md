# Simple Chat Application (COME413 — Group 6, Phase II)

Python 3, TCP sockets, and Tkinter desktop GUI based centralized multi-client chat application with **Role-Based Access Control (RBAC)** developed for **COME413 Computer Networks (Phase II)**.

## Fixed Technical Decisions
- **Language:** Python 3 (standard library only: `socket`, `threading`, `queue`, `tkinter`, `json`, `datetime`, `time`, `logging`, `hashlib`, `hmac`, `unittest`)
- **Transport:** TCP stream sockets
- **Architecture:** Centralized server + multiple concurrent desktop clients
- **Concurrency:** Server uses thread-per-client with a synchronized active-client registry; client separates the network thread from the Tkinter GUI main thread using a thread-safe `queue.Queue`
- **Message Framing:** Single-line UTF-8 JSON records delimited by `\n` (newline), `MAX_LINE_BYTES = 16384` including `\n`
- **Security & Access Control (Chapter 8 — Network Security, Prof. Aburas update):**
  - **Authentication:** Clients sign in via `join` with `sender_name` and `password`, verified server-side against in-memory **salted SHA-256** hashes (`config.DEMO_ACCOUNTS`) using constant-time `hmac.compare_digest`.
  - **Authorization (RBAC — Least Privilege):**
    - `administrator`: Broadcast + Unicast messaging, read messages, and `kick` command to disconnect another client.
    - `manager`: Broadcast + Unicast messaging and read messages (`kick` rejected with `FORBIDDEN`).
    - `viewer`: Read-only access — receives messages and `user_list`; attempting to send messages or `kick` is rejected with `FORBIDDEN`.
- **Storage:** In-memory only (no database, end-to-end encryption, file/media transfer, or web/mobile client)

## Demo Accounts (In-Memory RBAC Testing)
*(Stored as salted SHA-256 hashes in `config.py`; passwords below are documented solely for local testing and course demonstration.)*

| Username (`sender_name`) | Demo Password | Assigned Role | Permissions |
|---|---|---|---|
| `admin` | `admin123` | `administrator` | Broadcast, Unicast, Read, `kick` |
| `manager1` | `manager123` | `manager` | Broadcast, Unicast, Read |
| `manager2` | `manager123` | `manager` | Broadcast, Unicast, Read |
| `viewer1` | `viewer123` | `viewer` | Read-only (messages & `user_list`) |

## Repository Structure
```text
simple-chat-application/
├── README.md
├── requirements.txt
├── .gitignore
├── config.py
├── common/
│   ├── __init__.py
│   ├── protocol.py       # Member 2: UTF-8 JSON framing, encoding/decoding, builders
│   └── validation.py     # Member 2: schema/input validation & salted SHA-256 auth helper
├── server/
│   ├── __init__.py
│   ├── server.py         # Member 3: TCP listener, accept loop, registry, auth, kick, shutdown
│   ├── client_handler.py # Member 3: per-client worker thread & lifecycle
│   └── router.py         # Member 6: RBAC-aware broadcast/unicast routing
├── client/
│   ├── __init__.py
│   ├── network.py        # Member 4: client TCP socket, auth join, receive thread, reconnect
│   └── gui.py            # Member 5: Tkinter desktop UI, password login, role display, queue polling
├── tests/
│   ├── __init__.py
│   ├── test_smoke.py     # Gate 1 environment & package verification
│   ├── test_protocol.py  # Member 2: protocol, framing, validation & RBAC auth unit tests
│   ├── test_routing.py   # Member 6: routing & RBAC unit tests
│   └── test_integration.py # Members 6, 7, 8: end-to-end, security & reliability tests
├── docs/
│   ├── PROTOCOL_CONTRACT.md
│   ├── DECISION_LOG.md
│   ├── GITHUB_AND_KICKOFF_GUIDE.md
│   ├── test-evidence/
│   └── report/
└── logs/                 # Runtime logs (gitignored)
```

## Environment Setup (Windows PowerShell)

1. Verify Python 3 is installed:
   ```powershell
   py --version
   ```

2. Create and activate a virtual environment:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   > If PowerShell blocks script execution (`ExecutionPolicy`), run Python directly from the virtual environment without changing system security policy:
   > ```powershell
   > .\.venv\Scripts\python.exe --version
   > ```

3. Upgrade `pip` and install dependencies:
   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. Run tests:
   ```powershell
   python -m unittest discover -s tests -v
   ```

## Running the Application
```powershell
# Start server
python -m server.server

# Start client GUI
python -m client.gui
```

## Git Workflow Rules
1. Open a GitHub Issue before starting any task (goal, acceptance criteria, owner, dependencies, estimate).
2. Never commit or push directly to `main`. Create a feature branch:
   ```powershell
   git switch -c feature/issue-<number>-short-name
   ```
3. Use clear commit prefixes: `feat(<module>): ...`, `fix(<module>): ...`, `test(<module>): ...`, `docs: ...`.
4. Open a Pull Request covering a single logical unit of work with actual test results.
5. **Review requirement:** At least **1 reviewer** for module PRs; at least **2 technical reviewers** for shared protocol (`common/*`), interface, or integration changes.
6. Never merge without passing tests and required approvals.

## Final Submission (Updated 2026-12-10)
Upload the **3 required files** (Full Word Report `.docx`, voiced PowerPoint `.pptx` `<=10` slides, and voiced MP4 demo `1–3` minutes max) to a shared **Google Drive folder named `Group6`** and submit the folder link to the class representative before **18 December 2026, 20:00**.

## Reference Documents
- [Protocol Contract (v1.2)](docs/PROTOCOL_CONTRACT.md)
- [Canonical Test Matrix (TC-01 – TC-16)](docs/TEST_MATRIX_SPEC.md)
- [Decision Log](docs/DECISION_LOG.md)
- [GitHub & Kickoff Guide](docs/GITHUB_AND_KICKOFF_GUIDE.md)
- [Report Submission Guide](docs/report/REPORT_SUBMISSION_GUIDE.md)

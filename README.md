# Simple Chat Application (COME413 — Group 6, Phase II)

Python 3, TCP sockets, and Tkinter desktop GUI based centralized multi-client chat application developed for **COME413 Computer Networks (Phase II)**.

## Fixed Technical Decisions
- **Language:** Python 3 (standard library: `socket`, `threading`, `queue`, `tkinter`, `json`, `datetime`, `time`, `logging`, `unittest`)
- **Transport:** TCP stream sockets
- **Architecture:** Centralized server + multiple concurrent desktop clients
- **Concurrency:** Server uses thread-per-client with a synchronized active-client registry; client separates the network thread from the Tkinter GUI main thread using a thread-safe `queue.Queue`
- **Message Framing:** Single-line UTF-8 JSON records delimited by `\n` (newline)
- **Identity & Routing:** Server-assigned connection IDs + display usernames (not authentication). Broadcast sends to all other active clients; unicast sends only to the selected active connection ID (never falls back to broadcast on error)
- **Storage:** In-memory only (no database, authentication, encryption, file/media transfer, or web/mobile client)

## Repository Structure
```text
simple-chat-application/
├── README.md
├── requirements.txt
├── .gitignore
├── config.py
├── common/
│   ├── __init__.py
│   ├── protocol.py       # Member 2: UTF-8 JSON framing, encoding/decoding, validation
│   └── validation.py     # Member 2: input & message schema validation helpers
├── server/
│   ├── __init__.py
│   ├── server.py         # Member 3: TCP listener, accept loop, registry, shutdown
│   ├── client_handler.py # Member 3: per-client worker thread & lifecycle
│   └── router.py         # Member 6: broadcast/unicast routing & target verification
├── client/
│   ├── __init__.py
│   ├── network.py        # Member 4: client TCP socket, network thread, reconnect
│   └── gui.py            # Member 5: Tkinter desktop UI & queue polling
├── tests/
│   ├── __init__.py
│   ├── test_smoke.py     # Gate 1 environment & package verification
│   ├── test_protocol.py  # Member 2: protocol & framing unit tests
│   ├── test_routing.py   # Member 6: routing unit tests
│   └── test_integration.py # Members 6, 7, 8: end-to-end & reliability tests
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

4. Run tests to verify Gate 1 setup:
   ```powershell
   python -m unittest discover -s tests -v
   ```

## Running the Application
*(Commands will be finalized as Server and Client modules complete Gate 3 & Gate 4.)*
```powershell
# Start server (planned)
python -m server.server

# Start client GUI (planned)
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

## Reference Documents
- [Protocol Contract](docs/PROTOCOL_CONTRACT.md)
- [Decision Log](docs/DECISION_LOG.md)
- [GitHub & Kickoff Guide](docs/GITHUB_AND_KICKOFF_GUIDE.md)

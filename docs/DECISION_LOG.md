# Decision Log — COME413 Group 6 (Phase II)

All team decisions, scope confirmations, role updates, and phase gate sign-offs are recorded here in chronological order.

| ID | Date | Decision | Owner | Deadline / Gate | Status |
|---|---|---|---|---|---|
| D-01 | 2026-12-09 | All 9 members reviewed Phase II Interactive Handbook (v1.4) and confirmed individual roles & deliverables. | All Members (Coord: Member 2) | Gate 1 | Approved |
| D-02 | 2026-12-09 | Public GitHub repository (`simple-chat-application`), Issue Board (`COME413 Phase II Board`), and all 9 collaborator accesses verified. | Member 2 | Gate 1 | Approved |
| D-03 | 2026-12-09 | Python 3.10+ (3.11–3.14 verified across Windows/macOS), `.venv`, and `python -m unittest discover -s tests -v` (`3/3 OK`) verified by all 9 members on Issue #1. | All Members | Gate 1 | Approved |
| D-04 | 2026-12-09 | Single merge strategy standardized to **Squash and merge** with auto-delete merged branches and `main` branch protection enabled. | Member 2 | Gate 1 | Approved |
| D-05 | 2026-12-09 | `docs/PROTOCOL_CONTRACT.md` revised to **v1.1** incorporating all Gate 2 review feedback from Members 3, 4, 5, and 6 (`sender_name` unified field, `RoutingResult` + snapshot types, self-unicast `INVALID_RECIPIENT`, error-vs-disconnect matrix, `MAX_LINE_BYTES` including `\n`, client queue `status`/`local_error` events); awaiting final sign-off on Issue #2. | Member 2 (Reviewers: Members 3–6) | Gate 2 | In Review |
| D-06 | 2026-12-09 | Module issues `#3`–`#14` assigned to all 9 owners with target milestones leading up to `2026-12-18 20:00` final `group6.zip` deadline. | All Members (Coord: Member 2) | Gate 1 / Sprint 1 | Approved |

## Phase Gate Sign-Off Tracker

| Gate | Requirement | Status | Signed Off Date |
|---|---|---|---|
| Gate 1 | Repo access + Python 3 `.venv` + `test_smoke.py` verified by all 9 members (Issue #1) | **Passed (9/9)** | 2026-12-09 |
| Gate 2 | `docs/PROTOCOL_CONTRACT.md` (v1.1) & module interfaces approved by Members 3–6 (Issue #2) | Final Review | - |
| Gate 3 | All modules pass unit tests & required PR reviews (`common/protocol.py` used everywhere) | Pending | - |
| Gate 4 | End-to-end integration works with >= 2 clients (broadcast + unicast via GUI) | Pending | - |
| Gate 5 | Functional, reliability, and performance tests completed with real evidence | Pending | - |
| Gate 6 | Master DOCX assembled, cross-reviewed (Members 1 & 8), formatted, approved | Pending | - |
| Gate 7 | `group6.zip` verified (Word + <=10-slide voiced PPT + 2–3 min MP4) & sent before 18.12.2026 20:00 | Pending | - |

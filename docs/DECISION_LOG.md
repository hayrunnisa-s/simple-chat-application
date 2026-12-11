# Decision Log — COME413 Group 6 (Phase II)

All team decisions, scope confirmations, role updates, and phase gate sign-offs are recorded here in chronological order.

| ID | Date | Decision | Owner | Deadline / Gate | Status |
|---|---|---|---|---|---|
| D-01 | 2026-12-09 | All 9 members reviewed Phase II Interactive Handbook (v1.4) and confirmed individual roles & deliverables. | All Members (Coord: Member 2) | Gate 1 | Approved |
| D-02 | 2026-12-09 | Public GitHub repository (`simple-chat-application`), Issue Board (`COME413 Phase II Board`), and all 9 collaborator accesses verified. | Member 2 | Gate 1 | Approved |
| D-03 | 2026-12-09 | Python 3.10+ (3.11–3.14 verified across Windows/macOS), `.venv`, and `python -m unittest discover -s tests -v` (`3/3 OK`) verified by all 9 members on Issue #1. | All Members | Gate 1 | Approved |
| D-04 | 2026-12-09 | Single merge strategy standardized to **Squash and merge** with auto-delete merged branches and `main` branch protection enabled. | Member 2 | Gate 1 | Approved |
| D-05 | 2026-12-10 | `docs/PROTOCOL_CONTRACT.md` **v1.1** approved 4/4 by Members 3, 4, 5, and 6 on PR #17 and merged into `main`; Issue #2 closed. | Member 2 (Reviewers: Members 3–6) | Gate 2 | Approved |
| D-06 | 2026-12-09 | Module issues `#3`–`#14` assigned to all 9 owners with target milestones leading up to `2026-12-18 20:00` final deadline. | All Members (Coord: Member 2) | Gate 1 / Sprint 1 | Approved |
| D-07 | 2026-12-10 | **Instructor Scope Update (Prof. Aburas — Chapter 8 Network Security):** Added mandatory authentication (salted SHA-256 + `hmac.compare_digest` in-memory demo accounts) and Role-Based Access Control (**RBAC**: `administrator`, `manager`, `viewer`) via Issue #18 and `docs/PROTOCOL_CONTRACT.md` **v1.2**. | Member 2 (Reviewers: Members 3–6) | Issue #18 / Contract v1.2 | In Review |
| D-08 | 2026-12-10 | **Instructor Submission Update (Prof. Aburas):** Replaced `group6.zip` with a shared **Google Drive folder (`Group6`)** containing the 3 final files (Word `.docx`, voiced `.pptx` `<=10` slides, voiced `.mp4` `1–3` min max); folder hyperlink sent to class representative before `2026-12-18 20:00` (Issue #14 updated). | Team Leader + Member 2 | Gate 7 | Approved |

## Phase Gate Sign-Off Tracker

| Gate | Requirement | Status | Signed Off Date |
|---|---|---|---|
| Gate 1 | Repo access + Python 3 `.venv` + `test_smoke.py` verified by all 9 members (Issue #1) | **Passed (9/9)** | 2026-12-09 |
| Gate 2 | `docs/PROTOCOL_CONTRACT.md` (v1.1) approved 4/4 on PR #17; **v1.2 security addendum (#18)** under quick review | **Passed v1.1 / v1.2 Review** | 2026-12-10 |
| Gate 3 | All modules pass unit tests & required PR reviews (`common/protocol.py` + RBAC used everywhere) | Pending | - |
| Gate 4 | End-to-end integration works with >= 2 clients (broadcast, unicast, and RBAC via GUI) | Pending | - |
| Gate 5 | Functional, security/RBAC, reliability, and performance tests completed with real evidence | Pending | - |
| Gate 6 | Master DOCX assembled, cross-reviewed (Members 1 & 8), formatted, approved | Pending | - |
| Gate 7 | Google Drive folder `Group6` verified (Word + `<=10`-slide voiced PPTX + `1–3` min MP4) & link sent before 18.12.2026 20:00 | Pending | - |

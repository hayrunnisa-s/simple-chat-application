# Decision Log — COME413 Group 6 (Phase II)

All team decisions, scope confirmations, role updates, and phase gate sign-offs are recorded here in chronological order.

| ID | Date | Decision | Owner | Deadline / Gate | Status |
|---|---|---|---|---|---|
| D-01 | 2026-12-09 | All 9 members reviewed Phase II Interactive Handbook (v1.4) and confirmed individual roles & deliverables. | All Members (Coord: Member 2) | Gate 1 | Approved |
| D-02 | 2026-12-09 | Public GitHub repository (`simple-chat-application`), Issue Board (`COME413 Phase II Board`), and all 9 collaborator accesses verified. | Member 2 | Gate 1 | Approved |
| D-03 | 2026-12-09 | Python 3.10+ (3.11–3.14 verified across Windows/macOS), `.venv`, and `python -m unittest discover -s tests -v` (`3/3 OK`) verified by all 9 members on Issue #1. | All Members | Gate 1 | Approved |
| D-04 | 2026-12-11 | Merge workflow streamlined to **Squash and merge** with `0` required approvals (conflict-free PRs merge immediately; direct push/force push to `main` remain blocked). | Member 2 | Sprint 1 | Approved |
| D-05 | 2026-12-10 | `docs/PROTOCOL_CONTRACT.md` **v1.1** approved 4/4 by Members 3, 4, 5, and 6 on PR #17 and merged into `main`; Issue #2 closed. | Member 2 (Reviewers: Members 3–6) | Gate 2 | Approved |
| D-06 | 2026-12-09 | Module issues `#3`–`#14` assigned to all 9 owners with target milestones leading up to `2026-12-18 20:00` final deadline. | All Members (Coord: Member 2) | Gate 1 / Sprint 1 | Approved |
| D-07 | 2026-12-17 | **Instructor Scope Update (Prof. Aburas — Chapter 8 Network Security):** RBAC (`administrator`, `manager`, `viewer`) + salted SHA-256 auth (`Contract v1.2`) implemented across all 5 modules (`116/116` tests passing) and demonstrated in `Group6_Demo.mp4`; Issue #18 closed. | Member 2 & Members 3–6 | Issue #18 | Completed |
| D-08 | 2026-12-10 | **Instructor Submission Update (Prof. Aburas):** Replaced `group6.zip` with a shared **Google Drive folder (`Group6`)** containing the 3 final files (Word `.docx`, voiced `.pptx` `<=10` slides, voiced `.mp4` `1–3` min max); folder hyperlink sent to class representative before `2026-12-18 20:00` (Issue #14). | Team Leader + Member 2 | Gate 7 | Approved |
| D-09 | 2026-12-13 | Published canonical `docs/TEST_MATRIX_SPEC.md` (`TC-01`–`TC-16`) with exact Phase I Section 3.9 crosswalk (`PR #30`). | Member 2 | Gate 5 | Approved |
| D-10 | 2026-12-17 | Master Word Report (`COME413_Group6_Master_Report.docx`) Final Pass 3 completed: Phase I+II Abstract & Keywords updated, Abbreviations (`HMAC`, `RBAC`, `SHA-256`) & References `[30]–[32]` added (`0` missing citations), Phase II Roles table added, and Word TOC / Index of Tables (`1.1–4.13`) / Index of Figures (`3.1–4.6`) refreshed via Word COM; Issue #12 closed. | Member 2 | Gate 6 | Completed |
| D-11 | 2026-12-17 | Member 1 deliverables (`PR #36`) merged & technically verified: `Group6_Presentation.pptx` (10 slides, 10/10 audio narrations, consistent with 116 tests & RBAC/benchmark numbers) and `Group6_Demo.mp4` (2:24, video+audio tracks verified); Issue #13 closed. | Member 1 (Verified: Member 2) | Gate 7 | Completed |

## Phase Gate Sign-Off Tracker

| Gate | Requirement | Status | Signed Off Date |
|---|---|---|---|
| Gate 1 | Repo access + Python 3 `.venv` + `test_smoke.py` verified by all 9 members (Issue #1) | **Passed (9/9)** | 2026-12-09 |
| Gate 2 | `docs/PROTOCOL_CONTRACT.md` v1.1 (PR #17) & v1.2 RBAC Security (PR #19) approved and merged | **Passed** | 2026-12-11 |
| Gate 3 | All 5/5 core modules (`common`, `server`, `router`, `client/network`, `client/gui`) merged and passing tests (`#3`–`#7` closed) | **Passed (5/5)** | 2026-12-13 |
| Gate 4 | End-to-end GUI + TCP integration verified (`116/116` tests passing; Issue #8 closed) | **Passed** | 2026-12-14 |
| Gate 5 | Functional (`#9`), Reliability (`#10`), and Performance (`#11`) suites all closed with real evidence (`116/116 OK`) | **Passed (3/3)** | 2026-12-14 |
| Gate 6 | Master DOCX Final Pass 3 complete (`4.1–4.4`, `Ch. 8`, `32` refs, `Table 4.1–4.13`, `Figure 4.1–4.6`, Word TOC/Lists updated; Issue #12 closed) | **Passed** | 2026-12-17 |
| Gate 7 | Final 3 files assembled in `Group6` folder; awaiting Google Drive upload & link submission before `18.12.2026 20:00` (Issue #14) | **Ready to Upload** | - |

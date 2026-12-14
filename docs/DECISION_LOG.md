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
| D-07 | 2026-12-11 | **Instructor Scope Update (Prof. Aburas — Chapter 8 Network Security):** RBAC (`administrator`, `manager`, `viewer`) + salted SHA-256 auth (`Contract v1.2`) approved on PR #19 and implemented across all 5 modules (`main` passing `97/97` tests). | Member 2 & Members 3–6 | Issue #18 / Contract v1.2 | Approved |
| D-08 | 2026-12-10 | **Instructor Submission Update (Prof. Aburas):** Replaced `group6.zip` with a shared **Google Drive folder (`Group6`)** containing the 3 final files (Word `.docx`, voiced `.pptx` `<=10` slides, voiced `.mp4` `1–3` min max); folder hyperlink sent to class representative before `2026-12-18 20:00` (Issue #14 updated). | Team Leader + Member 2 | Gate 7 | Approved |
| D-09 | 2026-12-13 | Published canonical `docs/TEST_MATRIX_SPEC.md` (`TC-01`–`TC-16`) with exact Phase I Section 3.9 crosswalk (`PR #30`). | Member 2 | Gate 5 | Approved |
| D-10 | 2026-12-14 | Master Word Report (`COME413_Group6_Master_Report.docx`) Pass 2 integrated — **all** Chapter 4 (`4.1.1–4.1.6`, `4.2`, `4.3`, `4.4`) & `Chapter 8` sections, `Table 4.1–4.13`, and `Figure 4.1–4.6` merged into `main` (`116/116` automated tests passing). Only Member 1's `REFERENCES` update + PPTX/MP4 and final Word TOC refresh & review (Members 1 & 8) remain. | Member 2 | Gate 6 | Ready for Final Review |

## Phase Gate Sign-Off Tracker

| Gate | Requirement | Status | Signed Off Date |
|---|---|---|---|
| Gate 1 | Repo access + Python 3 `.venv` + `test_smoke.py` verified by all 9 members (Issue #1) | **Passed (9/9)** | 2026-12-09 |
| Gate 2 | `docs/PROTOCOL_CONTRACT.md` v1.1 (PR #17) & v1.2 RBAC Security (PR #19) approved and merged | **Passed** | 2026-12-11 |
| Gate 3 | All 5/5 core modules (`common`, `server`, `router`, `client/network`, `client/gui`) merged and passing tests (`#3`–`#7` closed) | **Passed (5/5)** | 2026-12-13 |
| Gate 4 | End-to-end GUI + TCP integration verified (`116/116` tests passing; Issue #8 closed) | **Passed** | 2026-12-14 |
| Gate 5 | Functional (`#9`), Reliability (`#10`), and Performance (`#11`) suites all closed with real evidence (`116/116 OK`) | **Passed (3/3)** | 2026-12-14 |
| Gate 6 | Master DOCX Pass 2 complete (`4.1–4.4`, `Ch. 8`, `Table 4.1–4.13`, `Figure 4.1–4.6`); awaiting Member 1 `REFERENCES` + final Word TOC refresh & review (Members 1 & 8) | Ready for Final Review | - |
| Gate 7 | Google Drive folder `Group6` verified (Word + `<=10`-slide voiced PPTX + `1–3` min MP4) & link sent before 18.12.2026 20:00 | Pending | - |

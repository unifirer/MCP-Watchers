---
schema: gc.build.requirements.v1
status: draft
date: "2026-12-13"
topic: tasks1-code-review
workflow:
  id: mw-y6t
  formula: compound-build
methodology:
  pack: compound-engineering
  name: ce-brainstorm
producer:
  formula: compound-build
  stage: requirements
  attempt: 1
trace:
  upstream:
    - path: tasks.txt
      hash: "sha256:cad603ba9f17ab7541fa4faf2e50e4831115c2ce3274f96ff1f0ceeb3a3369af"
      ids:
        - R1
        - R2
        - R3
        - R4
        - R5
        - R6
        - R7
        - R8
        - R9
        - R10
        - R11
        - R12
  coverage:
    - id: R1
      status: covered
    - id: R2
      status: covered
    - id: R3
      status: covered
    - id: R4
      status: covered
    - id: R5
      status: covered
    - id: R6
      status: covered
    - id: R7
      status: covered
    - id: R8
      status: covered
    - id: R9
      status: covered
    - id: R10
      status: covered
    - id: R11
      status: covered
    - id: R12
      status: covered
---

# Requirements: tasks.txt #1 Code Review and Fix

## Problem Statement

`tasks.txt` line 1 asks for a code review of this repo and a fix for all issues found. No review scope, severity bar, or fix contract is stated in that line. Without pinned requirements, downstream planning would invent what counts as an issue, which files are in bounds, and when the work is done. This artifact pins those decisions before planning. The workflow root `mw-y6t` is currently blocked on an unsupported review mode (`review_mode=machine`), so the review contract must also record how that block clears.

## W6H

- **What:** A whole-repo code review of MCP-Watchers, followed by fixes for every confirmed issue within the agreed severity bar.
- **Why:** The launcher and its watcher modules carry stage and change history (for example the retired `mcp_proxy.py` :8004 path and repeated launcher fixes) that has not had one consolidated review pass recorded against the current tree.
- **Who:** The repo maintainer as the sole human consumer of the review report and the fixer as the downstream implementing actor. No new user-facing actor is introduced.
- **When:** In this workflow run, before planning and implementation stages. Fixes land in the same workflow, not a follow-up.
- **Where:** The `MCP-Watchers` repo rooted at the launcher entry point `###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1`, its wrapper `###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.bat`, `Modules/`, `###2.llm_fallback_proxy.py`, and `tests/` (50 Pester suites and 31 pytest files per `README.md`).
- **How:** Review findings are confirmed against the live tree, fixed at the shared root cause, and verified by the repo test suites. Every finding is traceable from report entry to fix to test evidence.
- **How much:** All confirmed issues at or above the severity bar defined in R2. Unconfirmed or below-bar items are reported, not silently dropped and not fixed on speculation.

Scope classification: Standard. The target is one sentence, but the repo surface is wide (PowerShell launcher, Python proxy, watcher modules, two test suites), so scope, severity, and verification had to be pinned here rather than left to planning.

## User Stories

- US1. As the maintainer, I want one consolidated review of the current tree so that I can see every confirmed issue in one place instead of scattered notes from past fixes.
- US2. As the maintainer, I want each confirmed issue fixed in this workflow so that the review does not become a report-only exercise.
- US3. As the maintainer, I want fixes verified by the existing Pester and pytest suites so that a fix cannot silently break launcher behavior.
- US4. As the maintainer, I want below-bar and unconfirmed findings listed with reasons so that I can judge what was intentionally left alone.

## Technical Stories

- TS1. The review must cover the launcher entry point, the batch wrapper, `Modules/` watcher helpers, `###2.llm_fallback_proxy.py`, and `tests/` helpers, because issues can hide in any of them.
- TS2. Each finding must cite the file and line evidence that confirms it, so a fixer does not act on a guess.
- TS3. Each fix must add or extend a regression test that fails before the fix and passes after it, following the repo convention of named Pester suites under `tests/`.
- TS4. Fixes must preserve documented launcher contracts in `README.md`, including pane and port wiring, unless the review proves the contract itself is the defect. A contract change is flagged as such, not smuggled in as a fix.

## Behavior Requirements

**Review scope and confirmation**

- R1. The review covers the launcher entry point, the batch wrapper, `Modules/`, `###2.llm_fallback_proxy.py`, and `tests/`.
- R2. Only confirmed issues at or above the severity bar must be fixed. The bar is defects that can break launch, supervision, log tailing, proxying, or test reliability, plus defects that contradict documented behavior in `README.md`.
- R3. A finding is confirmed only when it cites file and line evidence in the current tree that a reader can re-check. Unconfirmed findings are reported as unconfirmed, not fixed.
- R4. Every confirmed issue must be fixed in this workflow. No confirmed issue may be deferred without a recorded reason in the review report.

**Fix quality**

- R5. Each fix addresses the shared root cause once, so the same defect is not patched separately at each call site.
- R6. Each behavior-changing fix ships with a regression test that fails before the fix and passes after it.
- R7. Fixes preserve documented launcher contracts in `README.md` unless the fixed defect is the contract itself. Any such change is named as a contract change in the report.

**Verification and reporting**

- R8. Verification runs the affected suites and then the full repo suites (Pester under `tests/` and pytest under `tests/`), minimized and headless where the repo runner allows it.
- R9. The review report lists every finding with severity, evidence, disposition (fixed, unconfirmed, below-bar, or deferred with reason), and the verifying test for each fix.
- R10. The report records any pre-existing failures seen during verification separately from failures caused by this workflow's fixes, without fixing unrelated pre-existing issues beyond the R2 bar.

**Workflow contract**

- R11. The blocked review mode on workflow root `mw-y6t` (`unsupported-review-mode:machine`) is resolved by relaunching with a supported `review_mode` value (`report`, `agent`, or `interactive`) before the review stage runs. This artifact does not clear that block.
- R12. No fix is merged or pushed by this workflow unless a later stage contract explicitly authorizes it. Sealing, push, and PR handling follow the sync mode recorded for the run, not this artifact.

## Example Mapping

- AE1. **Covers R3, R6.** Given a suspected defect in a watcher module, when the reviewer cannot cite confirming file and line evidence, then the finding is reported as unconfirmed and no fix or new test is produced for it.
- AE2. **Covers R2, R4, R9.** Given a confirmed defect that breaks launcher supervision, when the review completes, then the fix lands in this workflow and the report entry links the finding, the fix, and the passing regression test.
- AE3. **Covers R7.** Given a fix that would change a pane or port contract documented in `README.md`, when the planner encounters it, then the change is flagged as a contract change in the report instead of being treated as a routine fix.
- AE4. **Covers R8, R10.** Given a test failure that exists before any fix in this workflow, when verification runs, then the failure is recorded as pre-existing with its suite and test name, and the workflow does not claim it as fixed or caused by its own changes.

## Acceptance Criteria

- AC1. The review report exists under the build artifact root and accounts for every finding under R9's dispositions, with no confirmed issue left without a fix or a recorded deferral reason (R4).
- AC2. Each fixed issue names its root-cause fix and a regression test that was observed failing before and passing after the fix (R5, R6), or records why a test was not possible.
- AC3. Verification evidence states passed and total counts per suite in full (for example "50 of 52 tests passed; 2 failed"), names any failing suite and test, and marks anything not run as unverified (R8, R10).
- AC4. No documented `README.md` contract changes silently: each contract change, if any, is explicitly flagged in the report (R7).
- AC5. Workflow root metadata records this artifact's path, status, and one-sentence summary, and the requirements step closes with the same outcome recorded on the step bead.

## Out Of Scope

- `tasks.txt` line 2 (multi-repository concurrent run support). That is a separate build target and must not be folded into this review's fixes, except where a line-1 fix unavoidably touches shared launch code without changing line-2 behavior.
- `README.md` items that describe install-resident glue resolved outside this repo (for example `embed_server.py` from the graphiti-mcp install tree). The repo can be reviewed for how it resolves and uses such glue, but the external install tree itself is not in fix scope.
- New features, refactors with no confirmed defect, and style-only changes. Below-bar items are reported under R9/R10, not fixed.
- Provider-native subagents and upstream plugin runtime commands, per the step contract. Review and fix work is done directly in this lane.

## Open Questions

Resolve before planning:

- Q1. Which supported `review_mode` value (`report`, `agent`, or `interactive`) will the relaunched workflow use, given that `machine` blocked the prepare stage on root `mw-y6t`? Planning must not assume a mode until the relaunch records one.
- Q2. Does "fix all issues" include below-bar cosmetic findings that are confirmed but harmless, or does the R2 bar stand as written? The default recorded here is the R2 bar, with below-bar items reported only.

Deferred to planning:

- Q3. Which exact test invocations constitute the full-suite proof on this host (isolated runner versus direct Pester/pytest calls), and what runtime budget applies?
- Q4. Should fixes be split into one commit per finding or grouped by root cause, under the run's sync mode?

## Coverage

| ID | Status |
| --- | --- |
| R1 | covered |
| R2 | covered |
| R3 | covered |
| R4 | covered |
| R5 | covered |
| R6 | covered |
| R7 | covered |
| R8 | covered |
| R9 | covered |
| R10 | covered |
| R11 | covered |
| R12 | covered |

## Sources

- `tasks.txt` — line 1 is the build target for this workflow; line 2 is explicitly out of scope per the Out Of Scope section.
- `README.md` — repo layout, pane and port contracts, and test inventory (50 Pester suites, 31 pytest files) grounded in the current tree.
- Workflow root bead `mw-y6t` metadata — artifact root `plans/2026-12-13-tasks1-code-review`, derived requirements path, and the `unsupported-review-mode:machine` block recorded by the prepare stage.
- `gc.build.requirements.v1` schema and the shared build-artifact validator — front-matter, trace, coverage, and section contract for this artifact.

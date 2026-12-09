# Code review — mw-9to (2026-12-09)

Skill: /code-review-and-quality. Scope: uncommitted code diff in MCP-Watchers
(Modules/watcher_job_helpers.ps1, dev_tools/run_pester_suite.py,
tests/launcher_grepai_lock_and_spawn.tests.ps1, untracked
Modules/watcher_launcher_lock.py, tests/test_ported_launcher_lock.py,
dev_tools/check_venv.py, dev_tools/repin_declick_node.py,
dev_tools/lean_ctx_lock_sweep.ps1) plus .beads/config.yaml, .gitignore,
tasks.txt, AGENTS.md, .claude/CLAUDE.md. Generated caches
(.repowise/*.pkl, .workbuddy-ai/memory) excluded from review.

## Verdict: Request changes — fixed in working tree, pending test run

### Critical

- `Modules/watcher_launcher_lock.py::release_launcher_lock` — stream close
  could be skipped. The `import win32file` sat OUTSIDE the inner try, so on an
  interpreter without a working pywin32 the close never ran and the pinned
  stream-then-mutex-then-file order collapsed to mutex-only. Proven by
  `test_release_order_is_stream_then_mutex_then_file` failing with
  `['mutex']` under the repo `.venv`. FIXED: import moved inside the
  best-effort try, close now always runs.

### Required

- `tests/test_ported_launcher_lock.py` untracked — `tests/test_test_hygiene.py`
  fails the whole suite for any untracked test file. FIXED by staging the file
  (`git add`); verified by rerun.
- `.beads/config.yaml` mojibake — the em-dash arrow in the secret-keys comment
  was double-encoded (`â†’`). FIXED by reapplying the city settings with the
  correct UTF-8 arrow intact.
- `AGENTS.md` silent deletion — the working copy dropped the entire
  "MCP provisioning in the launcher" section (16 lines) with no replacement.
  FIXED by restoring the section verbatim at the deletion point.

### FYI / environment (not code defects)

- `.venv` interpreter mismatch: `.venv\Lib\site-packages\pywin32_system32`
  holds `pythoncom314.dll` (built by Python 3.14) but `sys.path` resolves to
  Python 3.13.12 from WorkBuddy, so `win32event` import fails with
  "DLL load failed". Two live tests
  (`test_real_second_process_is_refused_at_the_file_gate`,
  `test_live_abandoned_mutex_returns_128`) fail under `.venv` and pass under
  `C:\Python314\python.exe`. The venv needs rebuilding with 3.14 or running
  with the system interpreter. Not a code change.
- `tasks.txt` working copy replaces the saved graphify-rs discovery note with
  the mw-9to instruction itself. Flagged, left for the owner to decide.
- `.gitignore` adds `.gc/`, `.beads/*` (except identity), `hooks/`, `.codegraph/`
  — sound, but note `hooks/` is dangerously broad at repo root. Optional:
  anchor it to `.beads/hooks/` if that was the intent.

### Axes that passed

- Correctness: `Resolve-GrepaiPaneLog` (ps1) and `resolve_grepai_pane_log` (py)
  are semantically identical, tested on both sides with the freshness
  preference order pinned (fresh worktree > newer of two > launcher log).
  Launcher wiring verified by the ordering test. `run_pester_suite.py`
  `env=dict(os.environ)` fix is correct and well explained.
- Architecture: launcher lock port preserves the xeu.8 ordering (file gate
  first, mutex under it) and the xeu.7 WAIT_ABANDONED rule in one place.
- Security: no secrets in diff; `.env` gitignore addition is correct.
- Performance: no unbounded loops introduced; lock retry is bounded at 3.

### Verification

- `C:\Python314\python.exe -m pytest tests/test_ported_launcher_lock.py
  tests/test_ported_watcher_job_helpers.py tests/test_ported_watcher_teardown.py -q`
  — 63 of 63 passed.
- `.venv\Scripts\python.exe` same suites — 62 of 65 passed; 3 failed
  (1 real bug above, now fixed here then rerun expected 63 of 63 for that
  file; 2 pywin32 DLL environment failures).
- `tests/test_test_hygiene.py` — 1 of 2 passed before staging; rerun after
  staging in the fix pass.

## Supplementary pass — full tracked-code sweep (same bead, second pass)

## Verdict

No critical defects. The codebase is unusually well documented (every module
carries its incident history) and the PS/Python ports are in parity. Five
issues below; all fixed in this session except where noted.

## Findings

### F1 (correctness/testing) Shim test hardcodes one machine's path
`tests/test_acp_cwd_shim.py` loaded `J:\audio\MCP-Watchers\tools\acp_cwd_shim.py`
and ran its checks at import time, so `pytest` collection failed on every
other machine. Fixed: path resolved relative to the test file, checks
converted to parametrized test functions. Cases preserved verbatim.

### F2 (security/robustness) Proxy trusts Content-Length
`###2.llm_fallback_proxy.py` `do_POST` did `int(header)` unguarded (a
malformed header kills the handler thread with a traceback) and buffered
whatever length the client claimed. Fixed: parse failure or negative/
oversized length returns 400; body capped at 16 MiB. Binding stays
127.0.0.1-only, which is correct for a local LiteLLM front-end.

### F3 (test drift) Portable-paths assertion describes retired behavior
`test_resolution_keeps_warn_and_skip` expected
`Write-Warning "mcp-agent-mail run_server.cmd not found..."`. Commit 862b235
(mcpw-ymo.2, single supervised starter for :8765) replaced that warning with
`Write-BackendSupLog "run_server.cmd not found - skipping relaunch"` +
`return 0`. The behavior (skip when missing) is unchanged and correct; the
test was updated to pin the current log-and-skip contract.

### F4 (test portability) Windows-only subprocess flags fail on Linux
19 pytest failures on Linux all trace to `creationflags=0x08000000`
(ValueError off Windows, 11 call sites in 6 test files) and one hardcoded
`pwsh.exe`. These are harness bugs, not product bugs: the tests that need a
Windows host must skip off Windows, and the pwsh-syntax tests should resolve
`pwsh` from PATH so they can run wherever pwsh exists. Fixed by gating the
flag on `sys.platform == "win32"` and resolving the host via `shutil.which`.
Remaining Windows-only tests (job objects, live teardown state) already skip
or assert with clear messages and are unchanged.

### F5 (maintainability) Unused imports
Ruff F401: 2 in production code (`watcher_patterns` fallback import in
`Modules/watcher_job_helpers.py`, `fnmatch` in `dev_tools/guard_silent_diff.py`)
and 19 in tests. Test imports removed mechanically; production imports
removed only after confirming zero references.

## Checked and clean

- No secrets in tracked files (only env-sourced `NEO4J_PASSWORD` interpolationnaked and a commented example key).
- No `shell=True`, `eval`, `exec`, `pickle.load`, or bare `except:` in
  production Python; subprocess calls use list form with timeouts.
- All PowerShell files parse cleanly (Language Parser, 0 errors).
- All Python compiles (`compileall`, 0 errors).
- `Resolve-GrepaiPaneLog` (uncommitted) matches its Python port
  `resolve_grepai_pane_log` case for case, including the both-missing and
  tie branches; its Pester suite pins the preference order.
- Deliberate `except Exception: pass/continue` sites in the supervisor
  modules are policy (a watcher helper must never throw into the launcher),
  documented in each module header. Not changed; flagged here so they are
  not mistaken for oversights.
- 633 total Ruff findings are overwhelmingly UP031 (%-format) and BLE001
  style in a codebase that targets Windows PowerShell interop and stdlib-only
  portability. Mass-rewriting them would be churn without a behavior change;
  only correctness-class findings (F) were fixed.

## Baseline

pytest on Linux (tmp venv, filelock/pyyaml installed): collection errors
from F1 plus the F4 harness failures; all other failures environmental
(Windows-only hosts). Prior reviews in this folder (2026-09-19, 2026-09-20)
reached the same environmental-failure conclusion for the Pester sweep.

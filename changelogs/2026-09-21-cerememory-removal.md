# cerememory removal — 2026-09-21

**Trigger:** master — "Cerememory has been uninstalled. remove all related code."
**Bead:** `mcpw-418` (closed by this change).
**Commit:** `d5f6422` on `mcpw-beads-sweep-20260921` — 10 files, +46 / −193.
(Amended from `dd2724f`, which missed two `:8420` comment mentions — the
`:50051 / :8420 / :8080` line in the launcher and the port-avoidance note in
`tests\launcher_port_autheal.tests.ps1`. Both are comment-only.)
(`changelogs/` is untracked in this repo, so this summary is deliberately not
part of that commit. `run-wrappers2.js` is also untracked and was left alone.)
**Scope:** code and live docs only. Dated records were left as written.

## What cerememory was in this repo

A port-singleton memory backend on `:8420`. The launcher started it as a
background job (`cerememory.exe serve --config %ProgramData%\cerememory\cerememory.toml`),
gated `:8420` through `Exit-IfPortHeldByLauncherDaemon` (FIRST-WINS / adopt-on-healthy),
gave it a backend auto-heal supervisor, and listed it in the sweep patterns as a
`Persistent = $true` singleton. None of that has a subject any more.

## Removed

| File | What went |
|---|---|
| `###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1` | the whole backend block: `$cerememoryJobScript` (:8420 start + readiness gate), the `Write-Host`/`Exit-IfPortHeldByLauncherDaemon -Port 8420` gate, `$script:cerememoryStartJob` decl and both job starts, `$supCerememoryLog` + `$script:cerememorySupJob`, `Start-CerememoryBackend` inside the supervisor, the `cerememory` relaunch and duplicate-reap branches, and the `cerememory.exe` entry in `$backendDupes` |
| `###1.…ps1` (same file) — `Exclude` plumbing | the `Exclude = 'mcp --server-url'` role-regex escape hatch in the orphan sweep. cerememory's stdio bridge was its only user; with the backend gone the branch could never fire, so the key, the `if ($spec.Exclude)` block and the surrounding comment are gone. The `mcpw-ttl.1` parent/child collapse it guarded against is untouched |
| `Modules\watcher_patterns.ps1` | the `cerememory.exe` / `Persistent = $true` sweep entry |
| `README.md` | the `:8420` row in the supervised-backends table and the name in the prerequisite list |
| `run-wrappers2.js` | `cerememory` in `skipCmds` |
| `tests\backend_sweep_safety.tests.ps1` | the cerememory pattern/command-line assertions, and the `Exclude = 'mcp --server-url'` assertion (replaced by nothing — the rest of the `mcpw-ttl.1` test still guards the parent/child collapse) |
| `tests\launcher_tests.ps1` | `:8420` from the T20 daemon-port probe list, the two comment mentions, and the T25 block-end anchor |
| `tests\run_launcher_tests.ps1` | two comment mentions |
| `tests\test_launcher_portable_paths.py` | `test_cerememory_resolution_is_portable`, the warn-and-skip assertion, the `$env:ProgramData` supervisor assertion, and the `_supervisor_block()` end anchor |
| `tests\test_launch_watcher_teardown.py` | the third FIRST-WINS gate: docstring and `len(gate_calls) >= 3` → `>= 2` (memtrace + claude-mcp remain) |
| `tests\test_teardown_grepai_pid_scoped.py` | `$script:cerememoryStartJob` from the tracked-daemon tuple, plus one comment |
| `C:\Users\yuni\.workbuddy-ai\skills\cerememory\` | the declick-generated skill. Moved to `temp\cerememory-skill-removed-20260921\cerememory\` (not hard-deleted) |

Two anchors that used to point at `$script:cerememorySupJob` as the end of the
backend-supervisor block (T25 in `launcher_tests.ps1`, `_supervisor_block()` in
`test_launcher_portable_paths.py`, and the equivalent in
`backend_sweep_safety.tests.ps1`) now point at `$script:mailSupJob`, the next
line — same extent, minus the removed line.

## Deliberately left alone

- `reports\`, `docs\`, `CODE_REVIEWS\`, `plans\`, `changelogs\` — dated records.
  Rewriting them would falsify what was true when they were written.
- `.repowise\`, `graphify-out\`, `graphenium-out\`, `graft\` — generated mirrors
  and caches; they rebuild.
- `.workbuddy-ai\memory\*` — session logs, same reason as the reports.
- `plans\2026-09-18-codegraph-watch.md:330` — a plan document quoting the old
  prerequisite list. Flagged, not edited.

## Verification

- Launcher parses: 28,092 tokens, **0 errors** (was 28,826 with the block).
  `watcher_patterns.ps1`, `backend_sweep_safety.tests.ps1`, `launcher_tests.ps1`
  all parse with 0 errors.
- `backend_sweep_safety.tests.ps1`: 8 of 8 `[+]`, 0 `[-]`.
- `watcher_patterns.tests.ps1`: 9 of 9 `[+]`, 0 `[-]`.
- `py -3.14 -m pytest test_launcher_portable_paths.py test_launch_watcher_teardown.py
  test_teardown_grepai_pid_scoped.py`: **19 passed, 2 failed**. Both failures are
  `test_no_hardcoded_user_home` / `test_no_generic_user_profile_path` against the
  `C:\Users\yuni\.local\bin\memtrace_mcp_cwd_proxy.py` comment in the launcher —
  present in HEAD before this change (4 occurrences, untouched here), so
  pre-existing, not a regression.
- `launcher_tests.ps1 -SkipSmoke` aborts at T6 with
  `Remove-Item: missing path operand`. **Reproduced on the unmodified HEAD
  launcher** (ran the suite with `git checkout` restored, same abort, same line),
  so it is environmental — the suite collides with the live launcher session —
  not caused by this change. T25's assertions were re-checked by hand against the
  edited launcher instead: all five pass, and the FIRST-WINS gate count is 2.

## Rollback

`git checkout -- ###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1`
restores the launcher (it was clean before this change). A copy of the edited
launcher is at `temp\cerememory-strip-20260921\`. The one-shot strip scripts are
`temp\strip_cerememory_launcher.py`, `temp\strip_cerememory_launcher2.py`,
`temp\strip_cerememory_tests.py`, and the bead-creation batch is
`temp\beads-create-20260921.sh`.

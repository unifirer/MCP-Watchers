# 2026-12-01 — Fold-in of the three duplicate MCP-Watchers folders

Bead: `mcpwcity-7ti` (FOLD-IN: merge the three duplicate MCP-Watchers folders
into main and delete them).

## Scope

Three leftover folders next to the main checkout:

| Folder | Kind |
|---|---|
| `J:\audio\MCP-Watchers-recovered` | real git repo, branch `recovered-20260918-2316` at `074f77f` |
| `J:\audio\MCP-Watchers-wt` | not a git repo; fixture output and test-run transcripts |
| `J:\audio\MCP-Watchers-wt-fixtests-1907` | broken worktree link; `.git` points at a missing gitdir |

## What was merged

**Branch history — kept.** `recovered-20260918-2316` was fetched from the
recovered repo into this repo as a local branch of the same name. The four
commits are now reachable from this repo:

```
074f77f sync: mirror the fixtests-worktree salvage and the mcpw-sr4 correction
01bf789 docs(AGENTS): add git safety rules after the 2026-09-18 object-DB loss
bfb7e9d test(mcpw-sr4): the tripwire only ever probed C:; add a same-volume case
9ea9c1c rebuild: restore working-tree content after the object-DB loss + today's fixes
```

Their base, `0d24fc6`, is already an ancestor of `main`, so history is
preserved without a content merge.

**File content — nothing to port.** Every tracked artifact on the recovered
branch is already present on `main`, and `main` is newer:

- `docs/guides/pytest-environment.md` — `main` has 121 more lines.
- Every other shared file (tests, `dev_tools`, hooks, `AGENTS.md`) is
  byte-identical between `main` and `recovered-20260918-2316`.

## What was dropped, and why

| Artifact | Decision | Reason |
|---|---|---|
| `Modules/graphiti/embed_server.py` (recovered branch re-adds it) | dropped | `main` deleted it in `0d24fc6` ("Remove old Windows graphiti-mcp python bridge, Docker owns :8002"). Restoring it would reverse a deliberate decision. |
| `dev_tools/gm-ollama-bridge.ps1` (`fixtests`, `backup-fixtests`) | dropped | Not part of this checkout. `docs/changelogs/2026-09-19-full-pytest-suite-collateral.md` records it as VAD-only, and `tests/test_launcher_proxy_wiring.py` now skips it on that basis. |
| `Modules/graphiti/README.md` (fixtests) | dropped | Same removal as `embed_server.py`; the module directory no longer exists on `main`. |
| `config.yaml` at fixture root | dropped | Fixture copy of the grepai config; the live config lives at `.grepai/config.yaml`. |
| `final_run*.txt`, `full_fresh.txt`, `launcher_transcript.txt` | dropped | Test-run transcripts. Their failures trace to the fixture snapshot itself (missing `###2.launch_watcher_for_grepai.ps1`; stale `rpg` block in a fixture `config.yaml`), not to product defects. |
| `backup-fixtests-20260918-2255`, `fixtests` trees | dropped | Snapshot copies of the 2026-09-18 working tree. |
| `.pytest_cache`, `__pycache__`, `*.pyc`, `.beads/*.lock`, `.beads.gate.lock` | dropped | Caches and locks. |

## Evidence

- Unique-file check, `MCP-Watchers-wt-fixtests-1907` vs the recovered branch
  tree: 141 snapshot files, 20 absent from the branch. Of those, 9 are locks
  or caches. All 11 real files (`CODE_REVIEWS/fix-tests-environmental-2026-09-19.md`,
  `dev_tools/New-VerifiedGitBranch.ps1`, `dev_tools/run_pester_suite.py`,
  `dev_tools/scan_stale_anchors.py`, `dev_tools/sweep_pester.py`,
  `docs/changelogs/2026-09-19-full-pytest-suite-collateral.md`,
  `docs/changelogs/2026-09-19-pester-sweep.md`,
  `Modules/graphify_ignore_gate.ps1`, `plans/2026-09-18-codegraph-watch.md`,
  `tests/git_branch_guard.tests.ps1`, `tests/launcher_native_operand_guard.tests.ps1`)
  already exist in the `main` working tree.
- Unique-file check, `MCP-Watchers-wt/fixtests` vs the `main` working tree: 125
  files, 5 absent, all covered by the table above.
- Unique-file check, `MCP-Watchers-wt/backup-fixtests-20260918-2255` vs the
  `main` working tree: 12 files, 3 absent (stale fixture config, a `.pyc`, and
  `gm-ollama-bridge.ps1`).
- `MCP-Watchers-wt-fixtests-1907/.git` names
  `.git/worktrees/MCP-Watchers-wt-fixtests-1907`, which does not exist, and
  `git worktree list` does not register the folder. There are no commits to
  recover from it.

## Result

The three folders were removed only after the checks above. No tracked content
was lost.

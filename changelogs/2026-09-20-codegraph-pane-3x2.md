# 2026-09-20 — codegraph gets its own pane; watcher grid goes 2x2 -> 3x2 (mcpw-0sp)

## What changed

The ###1 launcher already *managed* codegraph (it launched `codegraph watch <root>`
headless since 2026-09-19), but the operator could not see it: the launch site said
"headless, no 5th pane; 2x2 grid intact". That decision is reversed.

- **Grid**: 2x2 (4 panes) -> **3x2 (6 panes)**. Row 1 = `grepai | graphenium |
  graphify-rs`, row 2 = `repowise | codegraph | (empty)`. The 6th cell is a
  deliberately reserved slot, so five watchers still fill a rectangle.
- **Build order** (8 `Build-GridStep` wt invocations): `new-tab` -> `split-pane -H
  -s 0.5` -> `move-focus up` -> `split-pane -V -s 0.6667` -> `split-pane -V -s 0.5`
  -> `move-focus down` -> `split-pane -V -s 0.6667` -> `split-pane -V -s 0.5`.
  Anchors stay directional (`move-focus up/down`), never numeric pane ids.
- **Equal thirds need a non-dyadic ratio.** `-s 0.5` alone cannot produce them.
  `-s 0.6667` gives the NEW pane 2/3 of the pane being split, leaving the source
  pane 1/3; halving that 2/3 yields the two remaining thirds. Verified live (below).
- **Modules/watcher_pane_scripts.ps1**: the tailer template's liveness chain ended
  in `else { $alive = $false }`, so any *unrecognised* label with no tracked PID
  exited on its first tick and Windows Terminal closed the pane, re-flowing the
  grid. Added explicit branches: `empty` -> always alive; `codegraph` -> alive when
  no PID was captured (the watcher is optional and may legitimately never start),
  and parks with a marker when a captured PID later dies. The literal
  `else { $alive = $false }` line is preserved (launcher_tests.ps1 T18 asserts it).
- **Launcher**: `$tailCodegraph` (WatchPid = `$script:codegraphProc.Id` or empty)
  and `$tailEmpty` (no WatchPid), both with heartbeats, both added to
  `$script:hbPaths`; `WatcherGridProbe` now expects 6 TermControls at 1/3 x 1/2;
  the reserved cell tails a one-line `empty-pane.log` placeholder so it opens
  showing why it is blank; the non-WT fallback stream list gained codegraph.
- **Tests updated**: launcher_equal_quarters (6 panes, 8 steps, 3 x 0.5 + 2 x
  0.6667), launcher_watcher_panes (6 tailers + a new "reserved panes never
  self-close" runtime test), launcher_tests T8 (6 tailer files, 6 panes) and
  T15/T16 (4 x -V, 8 steps, 6 distinct tailer files), launcher_final_window (last
  step is `empty`), launcher_proxy_wiring, test_launcher_watchers_contract.py
  (codegraph now MUST have a pane; the empty cell must exist).
- **plans/2026-09-18-codegraph-watch.md** carries a superseded-in-part banner; its
  "no 5th pane" lines describe the old decision.

## Verification

- Runtime geometry probe (throwaway WT window, real `wt.exe`, same 8 steps):
  one window, 6 panes, measured **33.1 / 33.0 / 33.1 % wide x 49.6 % tall** for
  both rows. The `-s` convention is confirmed: the new pane gets the fraction.
- `tests/launcher_tests.ps1`: **155 passed, 0 failed** (exit 0).
- Pester: launcher_equal_quarters 15/0, launcher_watcher_panes 7/0,
  launcher_final_window 6/0, launcher_pane_exit_qfy 8/0,
  launcher_grid_reset_attribution / launcher_window_name_keying /
  launcher_wrapper_stack all green.
- pytest: 101 passed, 4 skipped, 1 xpassed, 3 failed — **none caused by this
  change**: two are pre-existing `test_launcher_portable_paths` failures on a
  hardcoded `C:\Users\yuni\...` comment that is present in HEAD (memtrace proxy
  note, from the earlier mcpw-aez work), and one is a flaky T23 file-lock race
  (`Set-Content` on a log the tailer still holds) that passed on re-run.

## Gotcha found while probing

`wt.exe` parses `;` in a pane command line as a **subcommand separator**. A probe
pane command containing `;` silently opened extra windows instead of splitting.
Never put a `;` in a pane command; the launcher never does.

## Live relaunch (07:19–07:31 NZT)

Old session stopped through its own heartbeat path (killed the three pane
tailers; the controller saw no heartbeat for 15 s and ran `Stop-AllWatchers`,
then exited 0 — no force-kill, no orphaned watchers). Launcher relaunched.

- t+67 s: **6 tailers live**, grid up.
- Measured, real window: one window, 6 panes —
  row 1 `grepai | graphenium | graphify-rs`, row 2 `repowise | codegraph | empty`,
  every cell **33.0–33.1 % wide x 49.6 % tall** (client area 1977 x 1018).
- Re-checked ~7 min later: still 6 panes, all 6 tailers alive including
  `tail_codegraph.ps1` and `tail_empty.ps1`. The reserved cell holds.

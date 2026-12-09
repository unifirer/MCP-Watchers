# Graphenium live semantic toggle — design exploration

**Date:** 2026-09-23 · **Bead:** epic `mcpw-b81` (11 issues, 14 dependency edges) ·
**Status:** exploration + filing only. No launcher code was changed.

## What was asked

Find a way to toggle graphenium's semantic analysis on and off while the watcher
program is running — no restart.

## What the code actually does today

Three independent findings, each verified by reading source rather than inference:

1. **Semantic is off by hardcoding, not by choice.** `Invoke-GmSemanticBuild`
   (`###1.watchers_...ps1:2989`) appends `--no-semantic` unconditionally at
   `###1:3077`. The provider flags three lines above it (`--provider
   openai-compatible`, `--api-base .../v1/chat/completions`, `--model nous-proxy`)
   are dead weight, alongside a comment saying they are kept "for the day this
   returns to LLM enrichment". `gm run --help` confirms `--no-semantic` is the
   only lever.
2. **There is a second build site that also hardcodes it.** The stale-graph
   auto-fix in the pane template (`Modules/watcher_pane_scripts.ps1:281`) heals
   the `graphenium-out/needs_update` marker by spawning a full `gm run` with
   `--no-semantic` baked into the command line.
3. **The proxy gate is unconditional and therefore wrong for a toggle.**
   `###1:3001` returns early whenever `Test-LlmProxyReady` fails, skipping the
   *entire* build. With semantic off, the AST rebuild needs no proxy at all — so
   an unreachable proxy currently costs the operator their structural graph too.

`mcpw-96y` (closed) bounds the whole design and must not be re-litigated: the
semantic path is a **chat-completions** call only. `gm run --help` exposes no
embedding flag and gm has no external embedding hook, so semantic extraction
rides the local fallback proxy (`LLM_PROXY_PORT`, default `11436`) and cannot be
fed by an embedding model.

## The design

A per-repo state file at `<launch root>/.mcpw-provision/gm-semantic.mode`
containing `on` or `off`. **Absent file means OFF**, so an operator who never
touches it keeps today's zero-token behaviour byte-for-byte. Env
`MCPW_GM_SEMANTIC` supplies the launch default when the file is absent.

**Why that path and not `graphenium-out/`:** gm cleans its own output directory
(`###1:3026` — "Two builds race on the graphenium-out/ cleanup"), so a control
file placed there can be deleted out from under the daemon. `.mcpw-provision/` is
launcher-owned, already holds per-repo state (`state.json`), and is gitignored.
Critically, its dot-directory segment is skipped by *both* the daemon's FSW
filter (`###1:3692`) and the pane's `Add-RecentChange` exclusions
(`watcher_pane_scripts.ps1:355`), so flipping the switch never triggers a rebuild
storm. It resolves under `$watchersWorkspaceRoot`, not `$scriptDir`, because the
launcher must work when launched from any repo (`mcpw-rkg`).

**Why "live" needs its own work:** the build runs in a background thread-job
(`###1:3669`) with its own runspace, and the control file fires no FSW event
(both watchers skip dot-dirs). Nothing in the 2s poll loop reads any mode state,
so without explicit change-detection the toggle would only take effect on the
next unrelated edit or after the 600s stale timer. That is not a live toggle.

**Why this is not just deleting `--no-semantic`:** semantic extraction is the only
part of the pipeline that costs money and wall-clock (chat calls per node), and
it changes the per-file-change cost profile of the daemon. It has to be opt-in,
observable, and reversible mid-session. A hardcoded flag can be none of those.

## Beads filed

| ID | P | Type | Issue |
|----|---|------|-------|
| `mcpw-b81` | 1 | epic | Live toggle for graphenium semantic analysis |
| `.1` | 1 | feature | Core: conditional `--no-semantic` + conditional proxy gate in `Invoke-GmSemanticBuild` |
| `.2` | 1 | feature | Propagate a live mode flip into the thread-job (no restart) |
| `.3` | 1 | feature | `dev_tools/gm-semantic-toggle.ps1` — flip / inspect / force |
| `.4` | 1 | feature | Make the stale-graph auto-fix obey the same switch |
| `.5` | 2 | task | Tests: lock the toggle, repair the suites the change invalidates |
| `.6` | 2 | task | Docs: changelog + launcher guide |
| `.7` | 3 | bug | OPTIONAL: auto-fix can race the daemon's build (no shared mutex) |
| `.8` | 3 | bug | OPTIONAL: `launcher_gm_semantic_build.tests.ps1` asserts a retired NOUS/proxy contract |
| `.9` | 4 | bug | OPTIONAL: key-leak guard in `test_launcher_gm_wiring.py` is inert |
| `.10` | 3 | task | OPTIONAL: surface the active mode in the graphenium pane |

Dependencies fan out from `.1` (the reader + conditional flag), which is the only
unblocked child. `.5` and `.6` block on all four implementation sites; the
OPTIONAL test-rot beads are sequenced behind `.5` because three of them edit the
same files.

## Optional fixes found while exploring

- **`.7`** — The machine-wide mutex `Global\VAD_GmSemanticBuild_*` is taken in
  `Invoke-GmSemanticBuild` only. `Invoke-GrapheniumAutoFix` spawns a full `gm run`
  with no mutex at all, so the daemon's guard protects it from itself and from
  nothing else. With semantic on, two racers would both issue LLM calls.
- **`.8`** — `NOUS_API_KEY` appears in the launcher exactly once, in a comment
  saying it is no longer consulted (`###1:2997`). The suite asserts it anyway;
  `NOUS_BASE_URL` matches only because a legacy defaults block still sets it
  (`###1:3567`). The assertions pass on strings that no longer drive behaviour —
  the exact rot `dev_tools/scan_stale_anchors.py` exists to catch, missed because
  the literals are still present somewhere in the file.
- **`.9`** — `test_launcher_gm_wiring.py` looks for `gm-semantic] running
  incremental`; the real line is `running FULL non-destructive gm rebuild`
  (`###1:3061`). The key-leak guard's loop never executes and the suite still
  reports green.

## Pitfall recorded for implementers

`tests/launcher_tests.ps1` T24 slices launcher source from
`IndexOf('function Start-WatcherDetached')` to `IndexOf('function
Test-LlmProxyReady')`. The new mode reader must be inserted **after**
`Test-LlmProxyReady`'s closing brace (`###1:2823`), never between the two, or the
T24 slice silently absorbs it.

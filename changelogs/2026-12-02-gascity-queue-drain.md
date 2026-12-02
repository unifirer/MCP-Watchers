# Gas City queue drain — 2026-12-02

Status: **the city queue is empty.** `gc ready` returns `[]`, 0 open beads,
0 open convoys. 12 beads closed this session, 1 session pruned.

## What was closed and why

| Bead | Title | Reason |
| --- | --- | --- |
| `mcpwcity-94d` | mol-dog-stale-db | `gc dolt-cleanup --json --probe`: 0 orphans, 0 drops, 0 reaps |
| `mcpwcity-cbm` | mol-dog-stale-db | same probe, port 18591 |
| `mcpwcity-aet` | mol-dog-stale-db | respawned by the `mol-dog-stale-db` cron order; same probe result |
| `mcpwcity-l3z` | REAL-TASK proof file | `REAL_TASK_PROOF_MCPW.txt` = `OK-MCPW-20261130`, shipped in `484dc78` |
| `mcpwcity-pzr` | Merge duplicate folders | duplicate of `mcpwcity-7ti` (closed) |
| `mcpwcity-oy0` | Merge three duplicate folders | duplicate of `mcpwcity-7ti` (closed) |
| `mcpwcity-xbb` | sling-mcpwcity-l3z | tracked bead closed |
| `mcpwcity-hnm` | sling-mcpwcity-pzr | tracked bead closed |
| `mcpwcity-6fq` | sling-mcpwcity-oy0 | auto-closed by `gc convoy check` |
| `mcpwcity-057` | Startup health bd__dog-1-pool | no failures recorded (`consecutive=0`) |
| `mcpwcity-5sc` | Startup health bd__dog-2-pool | no failures recorded (`consecutive=0`) |
| `mcpwcity-q7y` | Startup health mayor | stale episode from 2026-11-30T22:30:41Z, superseded |
| `mcpwcity-wisp-0qnefh` | nudge:nudge-307f71d9c21b | nudge targeted `mcpwcity-7ti`, closed |
| `mcpwcity-wisp-jbq8ly` | nudge:nudge-de576b0e1d8b | nudge targeted `mcpwcity-7ti`, closed |
| `mcpwcity-0xu` | Report: 5 upstream defects | tracking record only, closed after filing |

`gc order sweep-nudge-mail`: 0 stale nudge beads, 0 stale mail beads.
`gc session prune --state asleep,drained --before 1h`: pruned 1 session
(`mcpwcity-wisp-zsiql8`, drained 14h).

## Durable evidence

- `REAL_TASK_PROOF_MCPW.txt` -> `OK-MCPW-20261130` (tracked, added in `484dc78`).
- Fold-in commit: `484dc78 chore(repo): fold in the three duplicate MCP-Watchers folders (mcpwcity-7ti)`.
- Fold-in changelog: `changelogs/2026-12-01-fold-in-duplicate-folders.md`.
- `recovered-20260918-2316` is still a local branch and `074f77f` is an
  ancestor of `main`, so no history was lost.
- The three duplicate folders are gone.

## Defects left for upstream (not fixed here)

Filed as the closed bead `mcpwcity-0xu`, text preserved in
`changelogs/2026-12-02-gascity-real-task-handover-brief.md`:

1. bd 1.3.4 ignores `BEADS_ACTOR` on `update --claim`.
2. `agent_defaults.session` is silently ignored.
3. Cross-store sling guard compares labels, not store identity (`tr-6s7yx`).
4. `gc beads health` reports port 21393 while the city dolt is on 18591.
5. Rig-scoped agents ignore city-scope `patches.agent`.

## Doctor (gc 1.5.1) — 99 passed, 9 warnings, 1 failed

New failure seen this run, not in the handover brief:

- `dolt-noms-size` — the noms directory for `mcpw` reports
  `7555435381.65 GB`, which is physically impossible. This is a
  unit/overflow bug in the size computation, not real disk usage.
  Hint points at `docs/troubleshooting/dolt-bloat-recovery.md`.

Pre-existing warnings, all previously known and out of scope:
`nudge-unconfirmed` (265), `provider-parity` (3), `formula-requirements` (45),
`order-firing-current`, `jsonl-archive`, `agent-sessions` (53),
`orphan-sessions` (1), `order-tracking-retention`,
`rig:MCP-Watchers:root-branch` (rig stays on `mcpw-beads-sweep-20260921` per doctor).

## Environment notes

- The WSL path for this rig is
  `/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-Watchers`.
  `/mnt/j/...` does **not** exist in this WSL, so `temp/gcrun.sh` must be
  called with the docker-desktop mount path and `cd` into the city first.
- `gc runtime drain-ack` needs `GC_ALIAS`/`GC_SESSION_ID`; it is a no-op
  outside a session context.
- `gc bd close` rejects `--metadata` (unknown flag) and aborts safely.
- Two server reloads interrupted long `gc doctor` runs; re-run to a fresh
  output file rather than reusing the locked one.
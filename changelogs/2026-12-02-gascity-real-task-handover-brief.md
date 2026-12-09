# Gas City real-task handover brief — 2026-12-02

Status: **the routed task completed.** `mcpwcity-7ti` is CLOSED, proof file present,
three duplicate folders gone, work committed on `main` as `484dc78`.

## Acceptance (met)

| Check | Result |
| --- | --- |
| `REAL_TASK_PROOF_MCPW.txt` | `OK-MCPW-20261130` |
| bead `mcpwcity-7ti` | `status: closed`, `closed_at 2026-12-01T11:00:00Z` |
| folders | `MCP-Watchers-recovered`, `-wt`, `-wt-fixtests-1907` all GONE |
| commit | `484dc78 chore(repo): fold in the three duplicate MCP-Watchers folders (mcpwcity-7ti)` |
| manual claim | none — worker claimed and closed it itself |

## What actually unblocked it

1. **ACP transport was never enabled.** gascity defaults to tmux; with no
   `session = "acp"` it typed the startup prompt as raw text into jcode's ACP
   pipe → `-32700 Invalid JSON-RPC request` → `session.crashed`. Fixed with
   `session = "acp"` on the city-scoped `jcode` patch **and** a new rig-scoped
   patch for `MCP-Watchers/jcode` (provider `jcode-med`, which carries the cwd
   shim). Backup: `city.toml.bak-sessionacp-20261201`.
2. **dolt missing from the supervisor PATH.** `ln -sf /root/.local/bin/dolt
   /usr/local/bin/dolt`; identity now resolves.
3. **My own nudge text hijacked the claim.** It said `gc bd update --claim`;
   the worker prompt uses `gc hook --claim --drain-ack`. The wrong command
   assigned the bead to the human bd identity and gc reopened it as a dead
   assignee. Once the nudge was corrected the worker ran natively.

## Defects to report upstream (not fixed here)

1. **bd 1.3.4 ignores `BEADS_ACTOR` on `update --claim`.** With
   `BEADS_ACTOR=zzz-test-actor` the assignee still became `uni.universefire`
   (the row's `owner`). gc then reopens as `dead_assignee_reopened`, the pool
   retries, and the bead never leaves the queue: 337 `bead.claim_rejected`,
   **0** `bead.claimed` in `.gc/events.jsonl`. This is the single highest-value
   fix — it is what made every pool slot cycle without doing work.
2. **`agent_defaults.session` is silently ignored.** Only a per-agent or
   `patches.agent` setting takes effect.
3. **Cross-store sling guard compares labels, not store identity.**
   `city:MCP-Watchers` vs `rig:MCP-Watchers`, ref `tr-6s7yx`; `--force` does
   not override.
4. **`gc beads health` reports port 21393** while the city dolt is on 18591
   (`.beads/metadata.json`, `dolt-state.json`, `dolt-config.yaml` all agree on
   18591). A `gc dolt-state recover-managed ... --port 21393` process appears
   and fails. `native_store_unavailable gate=identity_match reason="database
   project_id could not be confirmed"` is the same store-identity confusion.
5. **Rig-scoped agents ignore city-scope `patches.agent`.** The rig template
   `MCP-Watchers/jcode` kept `provider = jcode` (bare, no shim) until a
   rig-scoped patch was added.

## Left untouched on purpose (out of scope)

Cross-store guard fix, `resume_flag` parity, `order-firing-current`,
`sling --no-formula` title defect, sex-and-culture lock cleanup, `temp/` cleanup.
No git operations were performed by hand; the worker committed.

## Environment facts worth keeping

- gc 1.5.1, bd 1.3.4, dolt 2.7.7 at `/root/.local/bin/dolt`; schema skew
  (db v74 vs binary v66) suppressed with `BD_IGNORE_SCHEMA_SKEW=1`.
- Entry point: `wsl -e bash temp/gcrun.sh <args>`; redirect gc output to
  `temp\` files and read back (PowerShell stdout can be empty).
- Put shell logic with quotes/loops in `temp\*.sh`, never inline `bash -c`.
- Rig stays on branch `mcpw-beads-sweep-20260921` per doctor.
- Never `taskkill /f /im jcode.exe`.
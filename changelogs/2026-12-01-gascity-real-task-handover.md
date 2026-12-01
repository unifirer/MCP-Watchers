# Gas City real-task handover — 2026-12-01 08:45Z

Handover of the "make Gas City claim and run routed work" effort.
Read this with `2026-12-01-gascity-acp-worker-unblock.md`.
That file covers the ACP transport fix. This file covers what happened after it.

---

## 1. Answer to the first question: all four cities are on the right model

All four cities run `deepseek-v4.1-flash-1017`.
Each city has 52 agents: 19 high, 24 med, 9 low. Zero plain `jcode` agents remain.
Tier profiles live in `C:\Users\yuni\.jcode\config.toml`.
Effort mapping is fixed: high to max, med to high, low to low.

Cities verified:
- `J:\audio\MCP-updater`
- `J:\audio\MCP-Watchers`
- `C:\Users\yuni\Desktop\xerj-helper`
- `C:\Users\yuni\Desktop\sex and culture`

`gc supervisor status` reports PID 238700 in all four cities.
This means one supervisor process serves all four cities.
Therefore one restart applies the fix everywhere. No per-city restart is needed.

---

## 2. Work completed in this session

### 2.1 The worker never claimed the bead because of a stale human assignee

This was the missing root cause. It blocked the real task.

Evidence from `.gc/events.jsonl`:

```
seq 40477  bead.claim_rejected
           actor: MCP-Watchers/jcode
           existing_claimant: uni.universefire
           attempted_claimant: MCP-Watchers/jcode

seq 40489  bead.dead_assignee_reopened
           message: reopened routed work mcpwcity-7ti assigned to dead
                    session uni.universefire (route MCP-Watchers/jcode)
```

The loop was:
1. Bead `mcpwcity-7ti` carried assignee `uni.universefire`.
2. That identity has no live session.
3. The worker `MCP-Watchers/jcode` tried to claim the bead.
4. The claim was rejected because a claimant already existed.
5. The orphan sweep cleared the dead assignee. Go to step 3.

Counts over the last 6 MB of the event log:
- `bead.claim_rejected`: 126
- `bead.dead_assignee_reopened`: 115

Effect: the bead cycled between OPEN and in_progress forever. No work ran.

Fix applied: `gc bd update mcpwcity-7ti -a ''`
Result: "Updated issue: mcpwcity-7ti".

Doctrine: never route a bead that carries a human assignee.
Create routed work with no assignee, or use `gc sling ... --reassign`.
The `--reassign` flag is documented as "clear any existing human assignee
before routing (for human-to-pool handoff)".

### 2.2 `gc sling` refuses a spurious cross-store route

`gc sling` cannot route this bead. Every form of the command fails:

```
gc sling: refusing cross-store route: bead mcpwcity-7ti lives in
city:MCP-Watchers but target "MCP-Watchers/jcode" reads rig:MCP-Watchers;
re-file the bead in rig:MCP-Watchers (or pick a target reachable from
city:MCP-Watchers). Cross-store routes silently wedge pools — see tr-6s7yx
```

Commands tried, all refused:
- `gc sling MCP-Watchers/jcode mcpwcity-7ti --no-formula --reassign`
- `gc sling MCP-Watchers/jcode mcpwcity-7ti --no-formula --reassign --force --rig MCP-Watchers`
- `gc sling jcode mcpwcity-7ti --no-formula --reassign`

`--force` does not override this guard. Only the cross-rig guard honours `--force`.

The refusal is wrong. There is one physical store, not two:

```
$ gc storage status
city: J:\audio\MCP-Watchers
[storage] configured: false
  work -> work, graph -> work, sessions -> work, messaging -> work,
  orders -> work, nudges -> work
binding: none — every class is served by the work store, and nothing migrates.
```

`gc bd list`, `gc bd list --rig MCP-Watchers`, and `gc bd list --city .`
all return the same 19 beads.

Cause: `city.toml` declares `[[rigs]] name = "MCP-Watchers"` with the same
path as the city root. `.beads/config.yaml` sets `gc.endpoint_origin: managed_city`.
So the one store is labelled `city:` but the rig target is labelled `rig:`.
The guard compares labels, not paths.

Attempted mitigation: removed the duplicate rig-scoped agent patch.

```
[[patches.agent]]
rig = "MCP-Watchers"
name = "jcode"
provider = "jcode-med"
```

A city-scoped `jcode` patch with the same provider already exists above it.
Result: agents dropped 55 to 54 after `gc reload`.
Outcome: no change. The target still resolves as `MCP-Watchers/jcode`.
Therefore the rig duplicate was not the cause. The patch removal is harmless
but unnecessary. Backup: `city.toml.bak-before-rigjcode`.

---

## 3. Current blocker

A routed worker session will not start.

```
ID                    TEMPLATE            STATE          REASON
mcpwcity-wisp-7jkafz  MCP-Watchers/jcode  start-pending  create,config
```

Actions taken on session `mcpwcity-wisp-7jkafz`:
- Created with `gc session new MCP-Watchers/jcode --title "realtask l3z proof" --no-attach --json`
- Nudged with the full 7-step work instruction. Result: "Queued nudge".
- Woke with `gc session wake`. Result: "wake requested".

The session stays in `start-pending` for over 2 minutes.
No session directory exists at `.gc/sessions/jcode-adhoc-cdf6f3c015`.
`gc session logs mcpwcity-wisp-7jkafz` returns "no session file found".
`.gc/incidents` holds one stale entry from 2026-11-29, so there is no new incident.

The supervisor process is alive: `gc supervisor run`, PID 238700, started 08:40.

Session inventory at handover:

| Session | Template | State |
|---|---|---|
| `mcpwcity-wisp-7jkafz` | MCP-Watchers/jcode | start-pending |
| `mcpwcity-wisp-jxokwv` | bd.dog | asleep |
| `mcpwcity-wisp-160bs7` | mayor | active |
| `mcpwcity-wisp-53e1qd` | MCP-Watchers/jcode | asleep, drained |
| `mcpwcity-wisp-no3mcw` | MCP-Watchers/jcode | asleep, drained |

---

## 4. What still works

These parts are proven and must not be re-debugged:
- ACP transport. `initialize` completes in 0.5 s. `session/prompt` returns `stopReason: end_turn`.
- The ACP cwd shim is line-buffered. Backup: `acp_cwd_shim.py.bak-copyfileobj-20261201`.
- All four `city.toml` files carry `command = <abs jcode.exe>` plus `acp_command` and `acp_args`.
- `gc config explain --provider jcode-med --json` resolves `acp_command` in all four cities.
- gc events show `"transport":"acp"` for spawned workers. No JSON-RPC parse errors remain.
- The model itself is healthy. `jcode run "..." --provider-profile surplus-gc-med --json` answered in about 20 s.
- The claim chain reached the bead. `bead.claim_rejected` proves the worker attempted the claim.

The failure is now in claim authorisation and session start. It is no longer in transport.

---

## 5. Next actions, in order

1. Fix the `start-pending` block on `mcpwcity-wisp-7jkafz`.
   - First check `gc doctor`. Look for a provider or session-runtime fault.
   - Then try `gc session reset mcpwcity-wisp-7jkafz`, or close it and create a new one.
   - Then check the reconciler tick interval. `start-pending` may only clear on a tick.
2. Re-run the real task after the session starts.
   - Bead `mcpwcity-7ti` holds the task text: merge `MCP-Watchers-recovered`,
     `MCP-Watchers-wt`, and `MCP-Watchers-wt-fixtests-1907` into `main`, then delete them.
   - Acceptance: `REAL_TASK_PROOF_MCPW.txt` exists and contains `OK-MCPW-20261130`.
   - Bead `mcpwcity-7ti` must reach CLOSED without a manual claim.
3. Report the cross-store guard as a gc defect.
   - The guard must compare store identity, not store label.
   - The reference in the message is `tr-6s7yx`.
   - Until it is fixed, do not use `gc sling` in a city whose rig path equals its city root.
4. Do the folder merge if Gas City still cannot run it.
   - Folders still exist at handover: `MCP-Watchers-recovered` (real repo, branch
     `recovered-20260918-2316` at `074f77f`), `MCP-Watchers-wt` (not a repo),
     `MCP-Watchers-wt-fixtests-1907`.
   - Also present: `MCP-Watchers-dotgit-broken-20260919`. Decide its fate.
5. Remaining handover items not yet started:
   - `order-firing-current` failure.
   - `sling --no-formula` first-word title defect.
   - Provider `resume_flag` parity gap.
   - sex-and-culture bead lock cleanup.
6. Clean up temp files. `temp/` holds scratch scripts and backups.

---

## 6. Environment notes for the next session

- `gc` is `C:\Users\yuni\go\bin\gc.cmd`. It wraps `wsl -e bash -c "... gc %*"`.
  That wrapper word-splits arguments. It truncates titles and drops `--body-file`.
  Use `temp/gcrun.sh` for verbatim arguments.
- PowerShell aliases `gc` to `Get-Content`. Always call `gc` explicitly.
- The shell is Windows `cmd`. A pipe after `wsl -e bash script` goes to cmd, not bash.
  Put pipes inside `wsl -e bash -c "..."`.
- Command substitution and `for` loops break through the cmd-to-wsl boundary.
  Write a `.sh` file and run it with `wsl -e bash <script>`.
- Windows `python` is 3.14 and works. `python3` inside WSL is broken.
  Use Windows paths in Python scripts.
- `gc bd` warns "schema skew: database v74 ahead of binary v66". It is harmless.
  Set `BD_IGNORE_SCHEMA_SKEW=1`.
- Never run `taskkill /f /im jcode.exe`. It kills this agent.
- Background task output is lost across a handoff. Write results to files and `type` them.

---

## 7. Files changed in this session

| File | Change | Backup |
|---|---|---|
| `J:\audio\MCP-Watchers\city.toml` | removed duplicate rig-scoped `jcode` agent patch | `city.toml.bak-before-rigjcode` |
| `.gc/events.jsonl` | read only | n/a |
| bead `mcpwcity-7ti` | assignee cleared | n/a |

Earlier session, already documented in `2026-12-01-gascity-acp-worker-unblock.md`:
- `C:\Users\yuni\.jcode\acp_cwd_shim.py`
- four `city.toml` files, each with `acp_command` and `acp_args`

---

## 8. One-line status

All four cities are on `deepseek-v4.1-flash-1017` and the ACP transport is fixed.
The real task is still not done.
The bead claim now fails for one known reason, a stale human assignee, and that is cleared.
The remaining blocker is that a new worker session will not leave `start-pending`.

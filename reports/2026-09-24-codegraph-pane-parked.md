# 2026-09-24 — "codegraph watcher not running - pane parked" — diagnosis

Reported symptom (pane text, 10:52 NZT):

```
=== codegraph watcher not running - pane parked (grid slot held; queries still served from the last build) ===
```

## Verdict

The marker was **correct**: that session's watcher really had been terminated. The pane it
belonged to was the **08:17 launcher run** (`$watchPid = 59412`); a peer session has since
replaced that launcher (new lock written **11:27:02.97**, PID 74668), and **codegraph is
healthy again in the current session** — PID 36244 (`node.exe`, ppid 74668) was still
committing rebuilds at 11:44.

Two real defects are what made the failure **invisible and permanent**, and both are on our
side of the fence:

1. **The codegraph pane tails a stream codegraph never writes to.** `codegraph.log` is
   0 bytes in every run; the watcher's entire output (banner, every `Updated:`/`Removed:`,
   every warning) goes to **stderr**, which the pane is not given. The pane is blank while
   healthy and blank while broken — the parked marker is the only thing it can ever show.
2. **Nothing restarts codegraph.** It has no supervisor and no health check (grepai is the
   only watcher with a heal), and the pane's codegraph branch is deliberately park-only.

## Evidence

### 1. The pane was not lying

- `C:\Temp\vad-watchers\ad90e3fb\panes\tail_codegraph.ps1:102` — `$watchPid = '59412'`.
- Park branch: `Modules/watcher_pane_scripts.ps1:971-985` (reached only when a **captured**
  PID is dead — an empty PID takes the `:929` branch and never parks).
- PID 59412: `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION)` **succeeds**, yet the PID is
  **absent from the toolhelp process snapshot and has 0 threads** → terminated, with the PID
  still pinned by an open handle (the launcher's `$script:codegraphProc` /
  `teardown-state.json` `RootPids`). Siblings from the same launch were alive at the same
  time: repowise 59368, grepai 83356, launcher powershell 17056.
- `J:\audio\MCP-Watchers\.codegraph\graph.db.lock` still contained `59412` — **never
  released**. A clean exit runs `closeDb` → `releaseAdvisoryLock`
  (`src/db/connection.ts:133-142`); a `TerminateProcess` does not. So this was not the CLI's
  own Ctrl+C path.
- The 08:17 session processed **zero** changes: `change-events.ndjson`, `changes.journal` and
  `graph.db` all still carried 09-23 23:49 mtimes; the only file ever written was the startup
  banner — `codegraph.log.err`, 272 B, mtime 08:18:35:
  `Watch mode using native engine (v3.17.0)` … `Polling 1496 tracked files every 2000ms`.

### 2. Why the reason was never visible — wrong stream

- Launcher `###1.…ps1:5746` passes `-ErrPath ""` for codegraph, so the pane tails only
  `codegraph.log`.
- codegraph writes **everything** to stderr — `src/infrastructure/logger.ts:10-24`
  (`info`/`warn`/`error` all call `process.stderr.write`).
- Measured, both workspaces: `codegraph.log` = **0 bytes**; `codegraph.log.err` = the banner
  and every rebuild line. The VAD-keyed workspace (77442b14) shows the same, with a full
  session of `Updated:`/`Removed:` history in `.err`.

### 3. Nothing restarts it

- No `Invoke-CodegraphHealthCheck` exists. `Start-BackendSupervisor` (launcher `:5578-5599`)
  covers port-bound backends only — mail, claude-mcp, graphiti-embed, lean-ctx,
  headroom-proxy, neo4j. The only watcher heal in the stack is grepai's.
- `Modules/watcher_pane_scripts.ps1:971-985` parks and forces `$alive = $true`; it never
  relaunches. One silent death = the graph stays stale for the rest of the session, with a
  marker every ~2 min (240 ticks) as the only signal.

### 4. A kill path exists that matches our own watcher exactly

- `Modules/watcher_patterns.ps1:42`:
  `@{ Name = 'node.exe'; Pattern = 'codegraph\dist\cli.js watch' }`
- Consumed by `Stop-PriorLauncherInstances` (launcher `:360-394`) on **every** launcher
  start, gated by workspace attribution (the command line carries the workspace root).
- **Reproduced:** a standalone `node <…>\@optave\codegraph\dist\cli.js watch
  J:\audio\MCP-Watchers` started 11:25:32 died at **11:26:59 — exit code 0, no output,
  advisory lock left behind**. A peer session relaunched the launcher at that moment (new
  lock 11:27:02.97). WMI `Terminate` passes `Reason = 0`, so a swept victim's exit code is
  **0** — the same signature as the 08:17 death.
- Controls, all post-takeover: 6 further watcher runs (11:28–11:45, polling and `--native`)
  **all survived** ≥100 s, and `--trace-exit --trace-uncaught` never caught a
  `process.exit()`. The observed death correlates with a launcher takeover, not with the
  watcher's own code.

## Proven vs inferred

**Proven.** The park was a true positive; the watcher was terminated abnormally (no cleanup,
exit code 0, lock left behind) while its siblings lived; the pane cannot display any
codegraph output; nothing restarts codegraph; the sweep pattern matches our own watcher's
command line and a launcher takeover kills such a process with exit code 0.

**Inferred.** *Which* actor killed PID 59412. No takeover is visible in the lock file before
11:27:03, so it was either a launcher start that ran the sweep and then lost the lock, or a
test/tooling path invoking the same sweep. Not provable from the artifacts — the launcher's
console output is not persisted anywhere, and the pane's scrollback is gone.

## Proposed fixes (NOT applied)

1. **One line, contract-safe.** Launcher `:5746`: `-ErrPath ""` → `-ErrPath "$codegraphLog.err"`.
   No test pins codegraph's `-ErrPath` (`tests/launcher_watcher_panes.tests.ps1:97` pins only
   grepai's). The pane then shows the banner, every update, and every warning — including the
   `FOREIGN KEY constraint failed` warnings the current session is already emitting.
2. **Bounded heal, mirroring grepai.** On park, relaunch `codegraph watch <root>` once, with
   a one-starter guard and backoff, instead of only printing a marker. Bigger change: touches
   `watcher_pane_scripts.ps1:971-985`, needs a single-writer rule, and updates
   `launcher_pane_exit_qfy` / `launcher_watcher_panes`.

## Scratch files left in the repo root (delete when done)

`_cg_repro_watch.py`, `_cg_repro_matrix.py`, `_cg_trace_exit.py`, `_cg_probe_pslist.py`
plus their `_cg_m_*.out/.err`, `_cg_t_*.out/.err`, `_cg_repro_watch.out/.err` evidence.

# 2026-09-23 — Start-ThreadJob's 5-job throttle was silently disabling five of six backend supervisors

## Summary

`###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1` registers
six backend auto-heal supervisors near the bottom of the script (mail :8765,
claude-mcp :8080, graphiti-embed :8003, lean-ctx :4444, headroom-proxy :8787,
neo4j :7474). Only the **first** one ever ran. The five after it — including
`headroom-proxy`, added earlier today for `mcpw-a5q` — had never executed a
single line.

The registration code was correct. The jobs were created and then queued
forever, because `Start-ThreadJob` throttles a session to five concurrent jobs.

## The mechanism

Measured, not assumed (`temp/threadjob-throttle-probe.ps1`, PowerShell 7.6.6):

```
8 long-running ThreadJobs, each from its own Start-ThreadJob call:

  1.txt: 1 started 15:55:20.056
  2.txt: 2 started 15:55:20.119
  3.txt: 3 started 15:55:20.213
  4.txt: 4 started 15:55:20.239
  5.txt: 5 started 15:55:20.361
  started count = 5 / 8

  Id State
  -- -----
   1 Running
   ...
   5 Running
   6 NotStarted
   7 NotStarted
   8 NotStarted
```

Jobs 6-8 stay `NotStarted` indefinitely — the queue is not revisited while a
long-running job holds a slot.

The launcher starts four long-running ThreadJobs *before* it reaches the
backend supervisor block:

| Line | Job |
| :--- | :--- |
| 2239 | grepai crash-restart supervisor |
| 3517 | litellm supervisor |
| 3811 | gm-semantic incremental loop |
| 4695 | memtrace heal job |

Four slots taken, one free. `mail` is registered first and takes it. The other
five queue forever.

## Evidence that this was pre-existing, not caused by today's edit

| Log | Last write before the fix |
| :--- | :--- |
| `%LOCALAPPDATA%\mcp-agent-mail\supervisor.log` | today (flapping) |
| `%LOCALAPPDATA%\claude-mcp-server\supervisor.log` | 2026-09-21 22:47:37 |
| `%LOCALAPPDATA%\graphiti-embed\supervisor.log` | 2026-09-21 22:47:39 |
| `%LOCALAPPDATA%\lean-ctx\supervisor.log` | 2026-09-21 22:47:39 |
| `%LOCALAPPDATA%\headroom\supervisor.log` | **never existed** |
| `%LOCALAPPDATA%\neo4j-atlas\supervisor.log` | **never existed** |

This also explains why `mcpw-ymo.3`'s duplicate-reaper grace window, though
correct and present in the file, produced none of its new log strings.

## Fix

One line, immediately before the first `Start-ThreadJob` call (line 1177; the
first call is at 1179):

```powershell
$PSDefaultParameterValues['Start-ThreadJob:ThrottleLimit'] = 32
```

Verified (`temp/threadjob-throttle-fix-probe.ps1`): with `ThrottleLimit=32`
all 8 probe jobs reach `Running`.

## Verification

Launcher restarted 23:06:10 (PID 40640). At **23:07:26** five of six
supervisors wrote `supervisor started` in the same second — including
`headroom-proxy` for the first time:

```
[2026-09-23T23:07:26] headroom-proxy supervisor started (port 8787, Option A: exits with launcher, backend persists)
```

Then the heal path was exercised by killing the proxy (PID 91112):

```
[23:08:48] headroom-proxy reap skipped PID 55308 (kin of keep PID 91112 - same chain, not a duplicate)
[23:09:07] headroom-proxy port 8787 dead - relaunching (failure 1)
[23:09:07] relaunched headroom proxy (PID 70868) on :8787 log=...\proxy-8787.20260923-230907-755.log
[23:09:43] headroom-proxy relaunch PID 70868 bound :8787 within 90s - failure counter reset
```

`:8787` was DOWN immediately after the kill and LISTENING again ~53 s later.
`GET /livez` → `200 {"service":"headroom-proxy","status":"healthy","alive":true,"version":"0.36.5","loop_health":{"status":"healthy","known_failures":0}}`.

The mail supervisor simultaneously began emitting the `mcpw-ymo.3` markers:

```
[15:36:46] relaunched mail backend (PID 87528) log=C:\...\serve.20260923-153646-451.log
[15:37:18] mail relaunch PID 87528 bound :8765 within 90s - failure counter reset
[15:38:09] mail reap skipped PID 69116 (age 78s < 90s grace) - keeping PID 56932
```

## Files changed

- `###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1`
  — added `$PSDefaultParameterValues['Start-ThreadJob:ThrottleLimit'] = 32`
  with a comment block recording the measurement.
- `tests\backend_sweep_safety.tests.ps1`
  — new guard test `'raises the Start-ThreadJob throttle before the first
  ThreadJob'`, asserting the default exists *and* appears before the first
  `Start-ThreadJob -ScriptBlock`. Suite went 8/8 → 9/9.

## Still open

- **neo4j** (6th) still has no supervisor log — filed as `mcpw-hzh`. Different
  cause: `%LOCALAPPDATA%\neo4j-atlas` does not exist, so `Write-BackendSupLog`'s
  `Out-File -Append` throws on the first write and the job dies silently before
  logging. neo4j itself is not running (:7474 / :7687 both down).
- `mcpw-anb` (autostart after Windows restart) — no decision taken.
- `mcpw-ymo.2` (single-starter patch) — still unapplied; the readiness gate
  would have to move across ~650 lines and git is unusable as a revert here
  (`mcpw-lom`), so file-level backup is the only way back.

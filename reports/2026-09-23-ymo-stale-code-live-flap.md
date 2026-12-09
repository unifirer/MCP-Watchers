# mcp-agent-mail `:8765`: the crash loop is UNLOADED code, not unfixed code

**2026-09-23.** Findings for `mcpw-ymo.2` and `mcpw-ymo.3`. The headline: the
`mcpw-ymo.3` grace window is already implemented and has **never executed**,
because the running launcher predates it. The 70-second flap is still running
right now, on the old code.

## 1. The flap is live

`%LOCALAPPDATA%\mcp-agent-mail\supervisor.log`, last five cycles:

```
[15:09:28] relaunched mail backend (PID 65444)
[15:10:00] mail alive again - resetting failure counter after 2
[15:10:18] reaped duplicate mail PID 68200 - keeping PID 49952 on :8765
[15:10:35] mail port 8765 dead - relaunching (failure 1)
[15:10:35] relaunched mail backend (PID 85504)
[15:10:55] mail port 8765 dead - relaunching (failure 2)
[15:10:55] relaunched mail backend (PID 82140)
[15:11:27] mail alive again - resetting failure counter after 2
[15:11:44] reaped duplicate mail PID 91724 - keeping PID 93844 on :8765
[15:12:02] mail port 8765 dead - relaunching (failure 1)
...
[15:13:12] reaped duplicate mail PID 14904 - keeping PID 87052 on :8765
```

That is exactly the shape `mcpw-ymo.1` diagnosed: relaunch → alive → **reap** →
port dead → relaunch. The port dies only *after* a reap, never before one. Log
totals: 25,608 lines, **6,617 relaunches**, 6,314 dup-reaps, 5,801 "alive again".

## 2. The fix is in the source, complete

Every clause of `mcpw-ymo.3`'s suggested fix is present in
`###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1`:

| clause | where |
|---|---|
| grace window (90 s) exempts a young process | `reap skipped PID X (age Ns < 90s grace)` |
| the relaunch's own PID exempt outright | `reap skipped PID X (our relaunch, still in grace)` |
| unknown age exempt — cannot prove redundancy | `reap skipped PID X (age unknown - cannot prove redundant)` |
| every reap logs both PIDs and ages | `reaped duplicate PID X (age Ns) - keeping PID Y (age Ns, owner of :Port; owner identified: yes)` |
| shared across all three backends | one block covers mail, claude-mcp `:8080`, graphiti-embed `:8003` |

The `mcpw-ymo.1` root causes are gone too: the keeper is now the confirmed
`:Port` listener and, when no match owns the port, the reap is **SKIPPED**
(`reap SKIPPED - owner identified: no`) instead of falling back to "oldest wins".

## 3. Proof none of it has ever run

The running launcher is **PID 19756, started 2026-09-23 09:34**; the fix landed
in the file after that. Four independent signals:

1. The live log emits the **pre-fix** reap string
   `reaped duplicate mail PID 14904 - keeping PID 87052 on :8765`.
   No emitter in the repo produces that; the current one is
   `mail reaped duplicate PID X (age Ns) - keeping PID Y (age Ns, owner of :8765; owner identified: yes)`.
   Note the word order differs too (`reaped duplicate mail PID` vs `mail reaped duplicate PID`).
2. `relaunched mail backend (PID X)` carries no ` log=...` suffix; the current
   code appends the per-attempt log path.
3. Across **all 25,608 lines**, `reap skipped`, `reap SKIPPED` and `bound :8765`
   occur **zero** times. The new code emits those on its very first cycle.
4. The `:8765` port probes LISTENING throughout — only the log reveals the churn,
   which is why this has been invisible.

## 4. `mcpw-ymo.2` — the doc conflict is resolved

The bead asks which half of a contradiction is wrong. Measured, not inferred:

| candidate starter | verdict |
|---|---|
| `\MCPAgentMail8765` scheduled task | exists but **Disabled** |
| `MCPHttpWatchdog` scheduled task | **does not exist** — enumerated every task in every path; the 2026-09-20 log records it was DELETED, task + script |
| `MCPAgentMailServer.lnk` (logon shortcut) | not in either Startup folder |
| HKCU/HKLM Run entries | none |
| launcher mail start job (`$mailMcpJobScript`, `:4773-4864`) | **starter 1** |
| `Start-BackendSupervisor -Name 'mail'` (`:5414`, via `Start-MailBackend`) | **starter 2** |

So the standing "MCPHttpWatchdog is the ONLY starter for :8765/:8080" line was
the wrong half — that task no longer exists at all. Corrected in
`.workbuddy-ai/memory/MEMORY.md`.

Nothing awaits `$script:mailMcpStartJob` (grep finds only the `$null` init, the
assignment, and comments), so its "readiness gate" blocks no other launcher step
— it is launch plus console logging.

The race is real but narrow: the supervisor sleeps 30 s before its first probe
and the start job launches first, so a duplicate can still be created once per
launcher start. The grace window stops the *reaper* from killing the fresh
instance, which is what breaks the loop.

## 5. The patch, and why it is not applied yet

`mcpw-ymo.2`'s option 1: delete `$mailMcpJobScript` and its `Start-ThreadJob`
call so the supervisor is the single owner, and re-home the readiness gate after
the supervisor spawn. It cannot simply stay put: with the start job's launch
gone and the supervisor's 30 s initial sleep, a 25 s gate at `:4773` would
**always** time out.

Not applied, and the reasons are concrete:

- the launcher is the live control room, and **git is not a usable revert here**
  (`mcpw-lom`: damaged object store — `git log`/`diff` fail);
- the only file-level way back, `_cnc_launcher_backup_20260923-1452.ps1`, was
  taken **before** both the neo4j work (`mcpw-cnc.2/.3`) and the headroom work
  (`mcpw-a5q`) — restoring it would silently drop both;
- the patch moves a readiness gate across ~650 lines of ordering, and getting
  that wrong degrades the launcher's startup log rather than failing loudly;
- a peer session edited this same file today and `mcpw-cnc.4` is still open.

**Recommended order:** restart the launcher first. That one action activates
`mcpw-ymo.3` (ending the live 70 s flap), activates the neo4j supervision, and
closes `mcpw-a5q`'s first acceptance clause. Then patch `mcpw-ymo.2` against a
fresh backup.

## 6. Close criteria

- `mcpw-ymo.3`: after a restart, the log shows `reap skipped ... (age Ns < 90s
  grace)` lines and the 70 s cycle stops.
- `mcpw-ymo.2`: exactly one launcher-owned starter for `:8765`, with the
  readiness gate still reporting.

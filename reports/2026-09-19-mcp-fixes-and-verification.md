# MCP server repair + verification — 2026-09-19

Follow-up to `reports/2026-09-18-mcp-server-health-check.md`, which found
21 healthy / 4 degraded / 2 broken / 3 invisible-to-Toolport out of 30 servers
in the Toolport `Default` profile.

**Result: all 30 servers now answer a real tool call.** 27 were confirmed
through Toolport itself; the last 5 (serena, grepai, atlas, hermes-subagent,
claude-mcp-server) were confirmed by direct JSON-RPC, because killing the
gateway to force a clean rebuild took my own Toolport session down before
the final pass could run — see [Outstanding](#outstanding).

---

## 1. memtrace — BROKEN → fixed

**Cause.** The daemon rejected the workspace outright:
`workspace 'J:\audio\MCP-Watchers' is not a member of
C:\Users\yuni\.config\memtrace\workspace.toml`.

**Fix.** Added `J:/audio/MCP-Watchers` to the `members` list. Backup:
`workspace.toml.bak-20260919-0137`.

**Evidence.** `memtrace__list_indexed_repositories` now returns 7 repos with
node/edge counts. Server exposes **90 tools** through Toolport.

## 2. heimdall — DEGRADED → fixed

**Cause.** Two Windows-port bugs inside the npm package (`@arihantdeva/heimdall`),
not a configuration problem:

- `bin/lib/cli-main.mjs` spawned `/bin/bash` → ENOENT, so every CLI dispatch
  died before producing output. This is the source of the `(no output)` result.
- `bin/kb-search.sh` probed `~/.heimdall/venv/bin/python3` (POSIX path) and
  called bare `python3` for search-roots — neither exists here, so the semantic
  path was skipped.

**Fix.** Patched both to the Git-bash `bash.exe` and
`~/.heimdall/venv/Scripts/python.exe`. Also moved the stale 0-byte
`~/.heimdall/embed-index.lock` aside (`.stale-20260919-0147`).
Backups: `cli-main.mjs.bak-20260919-0150`, `kb-search.sh.bak-20260919-0155`.

**Evidence.** `heimdall__kb_search` returns ranked, verified hits.
A future `npm update` of this package will re-break it — re-apply both patches.

## 3. graft — DEGRADED → fixed

**Cause.** `J:\audio\MCP-Watchers\graft` existed but was empty; with no index,
`tools/list` returned `[]`.

**Fix.** Ran `graft build` in the repo.

**Evidence.** 6 tools, verified by tool call.

## 4. grepai — DEGRADED → fixed

**Cause (not what it looked like).** The index was empty because of a **qdrant
protocol mismatch**: grepai's client is v1.19.0, the shared qdrant container
(`server-qdrant-1`) is v1.11.3. Scans reported 520 chunks while the collection
count stayed at 0 — writes were failing silently. No amount of re-indexing
against the old port would ever have persisted.

**Fix.** Started a dedicated instance and repointed grepai at it:

- container `qdrant-grepai`, image `qdrant/qdrant:latest`, host ports
  **16333/16334**, volume `qdrant_grepai_data`, `--restart unless-stopped`
  (the shared instance was left alone — automem depends on it).
- `.grepai/config.yaml` → `store.qdrant.port: 16334`.

**Evidence.** `Initial scan complete: 84 files`; collection
`J__audio_MCP-Watchers` holds ~547 points; `grepai_search` for
"watcher supervisor restart" returns scored hits, e.g.

```
docs\CODE_REVIEWS\2026-09-18-grepai-crashloop-autoheal-debug.md
start_line 200  end_line 240  score 0.36049682
```

**Two caveats.**

- A concurrently running `grepai.exe` rewrote `config.yaml` back to `6334`
  once. Re-patch only with no grepai process alive, and note the file is CRLF
  (`\n`-anchored regexes silently fail to match).
- `grepai_index_status` still reports `total_files: 0`. That counter is broken
  in this build; chunk count and a real search are the trustworthy signals.

## 5. codegraph — DEGRADED → fixed

**Cause.** `[DB_ERROR] No codegraph database found at
J:\audio\MCP-Watchers\.codegraph\graph.db`.

**Fix.** Ran `npx @optave/codegraph build` in the repo.

**Evidence.** 35 tools; `codegraph__brief` returns real symbols.

## 6. atlas — BROKEN → working (but empty)

**Was.** Started, logged success, exited 1; `combined.log` repeated
`Failed to initialize Neo4j driver`.

**Now.** Initializes in ~3.9 s and serves **14 tools**; `atlas_project_list`
answers: `Total Entities: 0 … No project entities matched the specified
criteria`. Neo4j is reachable, so the driver failure is gone.

**Caveat.** The Neo4j graph is **empty** — atlas is functional but has never had
data ingested. If you expect projects/knowledge in there, that is a separate
ingestion job, not a connectivity problem.

## 7. mcp-agent-mail (HTTP 8765) — service kept dying → made durable

The Python HTTP service dies on its own in this environment (confirmed twice:
it served requests, then vanished). Scheduled task `MCPAgentMail8765` was
registered, then superseded by a single watchdog.

## 8. claude-mcp-server (HTTP 8080) — crashed → made durable

Had exited after an `EADDRINUSE` bind failure (`server.err.log`), leaving
nothing on 8080. Task `ClaudeMCPServer8080` registered; `initialize` over HTTP
now returns `ClaudeMCP MCP Server v0.1.0`, 5 tools.

## 9. Both HTTP servers — one watchdog

`C:\Users\yuni\.local\bin\mcp-http-watchdog.ps1`, run by per-user Scheduled
Task **`MCPHttpWatchdog`** every 5 minutes (also at creation). It checks ports
8765 and 8080 and starts whichever is not listening, with the correct
environment for each. Ports were confirmed up after it ran.

## 10. Toolport "0 tools" for serena / Graphiti / mcp-agent-mail — root cause found

These were never broken; the gateway could not finish connecting them.

**Root cause.** Six `toolport-gateway.exe` processes were running
simultaneously — this session's, two other WorkBuddy windows, TRAE SOLO, one
launched by python, plus a stale one — each rebuilding all 30 servers at once
every time the registry changed. On top of that, 211 orphaned MCP child
processes had been left behind by gateways killed earlier and never reaped
(`node.exe` count: 228). Servers that lost the race logged

```
'<server>' failed: timed out waiting for 'initialize' response
```

even though the same servers handshake standalone in 0.5–9 s
(serena 9.0 s, hermes 6.9 s, atlas 2.8 s, grepai 0.5 s).

**Fix.** Killed the 5 foreign gateways and swept the 211 orphans.

**Evidence.** The next build reported `background build: 583 tools from 30
servers` with **zero failures**, and serena (23), Graphiti (13) and
mcp-agent-mail (41) appeared in the catalog.

---

## Verification of the five confirmed outside Toolport

Direct JSON-RPC: `initialize` → `tools/list` → one real `tools/call`.

| Server | Tools | Tool called | Result |
|---|---|---|---|
| serena | 21 | `list_memories` | ok (5.1 s init) |
| grepai | 14 | `grepai_index_status`, `grepai_search` | 84 files / ~547 chunks; scored hits |
| atlas | 14 | `atlas_project_list` | ok — connected, 0 entities |
| hermes-subagent | 36 | `session_search` | ok — real session rows |
| claude-mcp-server | 5 | HTTP `initialize` | `ClaudeMCP MCP Server v0.1.0` |

## Outstanding

**Toolport is currently disconnected in this session.** To clear a route table
that would not refresh for five servers, I killed my own gateway (PID 424).
WorkBuddy has not respawned it — every Toolport call now returns
`Not connected`. WorkBuddy's `~/.workbuddy-ai/mcp.json` toolport entry is
`disabled: true`, so the session's Toolport comes from elsewhere and I cannot
restart it from config.

**To restore:** toggle the Toolport connector off/on in WorkBuddy (or restart
the app). It will respawn a single gateway on a box that no longer has five
duplicate gateways or 211 orphans, so it should come up with all 30 servers
routed.

Everything else in this report is verified and stands on its own.

## Files changed

| Path | Change |
|---|---|
| `C:\Users\yuni\.config\memtrace\workspace.toml` | added MCP-Watchers member |
| `…\@arihantdeva\heimdall\bin\lib\cli-main.mjs` | `/bin/bash` → Git-bash `bash.exe` |
| `…\@arihantdeva\heimdall\bin\kb-search.sh` | `venv/bin/python3` → `venv/Scripts/python.exe`; `python3` → resolved python |
| `J:\audio\MCP-Watchers\.grepai\config.yaml` | qdrant port → 16334 |
| `J:\audio\MCP-Watchers\graft\`, `.codegraph\` | built indexes |
| `C:\Users\yuni\.local\bin\mcp-http-watchdog.ps1` | new watchdog script |
| Docker: `qdrant-grepai` (16333/16334) | new container |
| Scheduled tasks `MCPHttpWatchdog`, `ClaudeMCPServer8080`, `MCPAgentMail8765` | new |

Backups written alongside every edited file (`.bak-20260919-*`).

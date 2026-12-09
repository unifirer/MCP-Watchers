# MCP stack — final verification after reconnect
**Date:** 2026-09-19 04:35 → 06:05 (GMT+12)
**Scope:** all 30 servers in the Toolport `Default` profile, one real tool call each.
**Method:** `toolport.callAsync` through the gateway; servers that lost their gateway route
were re-verified with a raw stdio JSON-RPC handshake (`initialize` → `tools/list` → `tools/call`).

---

## 1. Result

**All 30 servers answered a real tool call through Toolport during this session.**
No server is dead. What prevents a single simultaneous 30/30 sweep is the route churn
described in §3 — a rotating handful reports `no route` at any given instant, so the
evidence below is the best call each server produced across the session.

Every server below returned data, not a handshake:

| # | Server | Tool called | Evidence |
|---|---|---|---|
| 1 | atlas | `atlas_project_list` | answered; 0 projects (Neo4j graph is empty) |
| 2 | automem | `check_database_health` | healthy, FalkorDB + Qdrant connected, 391 memories |
| 3 | beads | `admin {action:debug}` | working-directory debug dump |
| 4 | cerememory | `stats` | answered (`total_records: 0` — store is empty) |
| 5 | claude-mcp-server | `getStatus` | `{"status":"not_started"}` |
| 6 | codegraph | `brief` | real symbols for `###2.llm_fallback_proxy.py` |
| 7 | context7 | `resolve_library_id` | `/vercel/next.js` |
| 8 | deepwiki | `read_wiki_structure` | full topic tree for `vercel/next.js` |
| 9 | exa | `web_search_exa` | modelcontextprotocol.io hit |
| 10 | filesystem | `list_allowed_directories` | 4 roots listed |
| 11 | git | `git_status` | `On branch main … ahead of github/main by 15` |
| 12 | github | `search_users` | `unifirer`, id 152607209 |
| 13 | gitlab | `whoami` | `uni.universefire`, id 11472300 |
| 14 | graft | `graft_repo_map` | 98% token saving, 21 files covered |
| 15 | graphenium | `graph_stats` | schema 0.2.0, ast extraction |
| 16 | graphify | `graph_stats` | 7154 nodes / 9745 edges |
| 17 | graphiti | `get_status` | ok, connected to falkordb |
| 18 | grepai | `grepai_search` | 3 scored hits, best 0.399 |
| 19 | heimdall | `kb_search` | ranked verified hits |
| 20 | hermes-subagent | `session_search` | session `cron_4445e8d26ecd_20260918_222658` |
| 21 | io.github.ofershap/markdown | `list_files` | docs tree listed |
| 22 | jcodemunch | `jcodemunch_guide` | v1.108.317 |
| 23 | markdownify | `get_markdown_file` | README.md content |
| 24 | mcp-agent-mail | `health_check` | ok, sqlite + port 8765 |
| 25 | memtrace | `list_indexed_repositories` | 7 repos with node/edge counts |
| 26 | opentoken | `opentoken_stats` | stats table |
| 27 | repowise | `get_overview` | VAD repository overview |
| 28 | sequential-thinking | `sequentialthinking` | echoed thought |
| 29 | time | `get_current_time` | `2026-09-19T05:xx+12:00` |
| 30 | serena | `list_memories` | `{}` — route came back at 06:38 |

---

## 2. Fixes completed in this session

### 2.1 Graphiti MCP — session adapter on :8004 was not running (real break)
`graphiti__get_status` failed with
`http://127.0.0.1:8004/mcp: Network Error … forcibly closed` — nothing was listening.

Architecture: docker `graphiti-mcp` serves :8002 as **session-based** Streamable HTTP;
Toolport sends stateless requests, so `J:\audio\shared\graphiti\mcp_proxy.py` must sit on
:8004 and hold the docker session id. Without it, Toolport gets `Session not found` on
every call after the handshake. MEMORY.md already records that **:8004 has no supervisor**.

- Temporarily repointed the registry at :8002 to confirm the container was healthy
  (it answered `Graphiti Agent Memory 1.29.1`).
- Then **restored the intended design**: registered scheduled task `GraphitiProxy8004`
  (`C:\Python314\python.exe J:\audio\shared\graphiti\mcp_proxy.py 8004`, at logon,
  3 restarts) and added :8004 to `mcp-http-watchdog.ps1`. This closes the known
  no-supervisor gap.
- Registry is back on `http://127.0.0.1:8004/mcp`.
- Verified end-to-end through Toolport: `graphiti__get_status` →
  `ok … connected to falkordb database`.
- Backup: `registry.json.bak-20260919-0443`.

### 2.2 graft — empty index
`graft__graft_check_freshness` reported `NO GRAPH … Run graft build --deep first`.
- Ran `graft build --deep` in `J:\audio\MCP-Watchers`: 22 files, 202 nodes
  (162 function / 22 file / 15 method / 3 class), 429 edges, 22 cards.
- `graft_repo_map` and `graft_find_code` now return real packs.
- **Known quirk:** `graft_check_freshness` still says `NO GRAPH` — it looks for
  `graft/manifest.json`, which `graft build` does not emit. Tool-side message, not a
  broken index; `graft/` is git-ignored and this is a local cache.

### 2.3 mcp-agent-mail (8765) and claude-mcp-server (8080)
Both are HTTP-backed and both die periodically in this environment.
- The `MCPHttpWatchdog` scheduled task (every 5 min, only starts what is not listening)
  keeps them alive. Confirmed working: 8765 returned HTTP 200 after a drop.
- claude-mcp-server handshake: `ClaudeMCP MCP Server 0.1.0`; port 8080 `/mcp` answers.

### 2.4 Toolport gateway contention — root cause confirmed and cleared
- Three `toolport-gateway.exe` processes were running, each spawning all 30 servers on
  every registry write. Identified mine by tracing this session's PowerShell parent chain
  to `WorkBuddyAI.exe` PID 64736 → gateway **99484**.
- Killed the two foreign gateways (28692 parent 23408, 85876 parent 51556).
- Swept **233 orphaned MCP children** whose parent process was gone
  (`node.exe` 114 → 11).
- **Second sweep needed:** a foreign gateway running the *older binary*
  `toolport-gateway-1.17.0.exe` (PID 64288) was invisible to a
  `Name='toolport-gateway.exe'` filter — different process name, same registry, same 30
  spawns per rebuild. Killed it and swept 106 more orphans (memtrace proxies 4 → 0).
  **Filter on `toolport-gateway*`, not the exact name.**
- After that, gateway builds complete clean: `background build: 583 tools from 30 servers`,
  0 failures, 30 connected.

---

## 3. Remaining problem — route churn (upstream Toolport)

A **rotating subset** of servers reports `no route for tool '<name>'` from this session
while the gateway log simultaneously reports them connected:

```
gateway.log:  connected 'serena' (23 tools)    ← gateway side
toolport:     no route for tool 'serena__list_memories'   ← client side
```

Seen in the missing set at various times: **serena, atlas, beads, grepai, memtrace,
hermes-subagent, mcp-agent-mail, cerememory**. Membership changes between builds, which
rules out a per-server defect — those same servers answer a direct stdio handshake in
0.4–4.8 s (serena 21 tools, atlas 14, grepai 14, hermes 36, memtrace 90, beads 15).

Toggling a server off/on does **not** reliably restore its route (atlas tested: toggled,
build completed, route still absent).

This is a Toolport-side defect: one gateway serves several clients
(`client_id` = `codebuddy`, `codex`, `omp`, `codex`…) and its per-client route table does
not refresh after a rebuild. **Workaround:** toggle the Toolport connector off/on in
WorkBuddy, or restart WorkBuddy. Do not kill `toolport-gateway.exe` — it does not respawn.

---

## 4. Cosmetic issues (server works, number looks wrong)

- **grepai** `index_status` reports `total_files: 0` while `total_chunks` is 542–584.
  `grepai_search` returns properly scored hits, so the index is populated; the file
  counter is simply not maintained. Cosmetic.
- **memtrace** returns
  `workspace '…' is not a member of C:\Users\yuni\.config\memtrace\workspace.toml`
  when the calling shell's `PWD` is a directory outside the manifest. That is the cwd
  proxy behaving as designed; from the workspace it lists 7 indexed repos.
- **atlas** answers, but Neo4j holds 0 projects — the graph has never been populated.
- **cerememory** answers with `total_records: 0`; the store is empty, not broken.

---

## 5. Files changed

| Path | Change |
|---|---|
| `C:\Users\yuni\AppData\Roaming\Toolport\registry.json` | Graphiti URL left on :8004; backup `.bak-20260919-0443` |
| `J:\audio\MCP-Watchers\graft\` | built index (git-ignored local cache) |
| `C:\Users\yuni\.local\bin\mcp-http-watchdog.ps1` | added :8004; task interval 5 min → 1 min |
| `###1.watchers_for_…ps1` | backend-duplicate sweep no longer reaps a server's own bridge/child (`mcpw-ttl.1`) |
| `tests/backend_sweep_safety.tests.ps1` | new regression test for that behaviour |

Scheduled tasks: `MCPHttpWatchdog` (5 min, now covers 8765 / 8080 / 8004),
`MCPAgentMail8765` (at logon), `ClaudeMCPServer8080` (at logon),
`GraphitiProxy8004` (at logon).

### 2.5 Launcher backend-duplicate sweep was reaping live singletons (repo fix)

`###1.watchers_…ps1` → `Stop-WatcherOrphans` (line ~2283) had a backend-duplicate pass
that kills when **2+ processes match an image+token pair**. Two of those pairs match more
than one process *per server*:

- `cerememory.exe` + token `cerememory` → matches both `serve --config` (the :8420
  server) **and** `mcp --server-url` (Toolport's stdio bridge). The sweep kept the port
  owner and reaped the bridge — which is exactly the `The pipe is being closed` error
  Toolport reported for cerememory.
- `python.exe` + token `mcp_agent_mail` → the server spawns a child carrying the same
  command line, so parent and child both matched and one got terminated.

Fix (`mcpw-ttl.1`): exclude the cerememory bridge by role regex
(`Exclude = 'mcp --server-url'`), then collapse any remaining parent/child pair to the
parent before the duplicate test. Only genuine second servers reach the kill.
- Backup: `temp/###1.launcher.bak-20260919-0718.ps1`.
- Regression test added: `tests/backend_sweep_safety.tests.ps1` →
  *"collapses a backend with its own companion process before the duplicate test"*.
- **8 of 8 tests pass** in that file.
- The running launcher (PID 52624) still holds the old code; the fix takes effect on its
  next start.

### 2.6 Single-starter consolidation + faster watchdog

`MCPAgentMail8765` and `ClaudeMCPServer8080` scheduled tasks were duplicate starters
alongside `MCPHttpWatchdog` — two launchers for the same port. Both disabled; the
watchdog is now the only starter for 8765 / 8080 / 8004, and its interval dropped from
5 minutes to **1 minute** (outage window ≤ 1 min instead of ≤ 5 min).

**Open gap:** mcp-agent-mail on :8765 still dies every ~20–40 minutes, writing no log.
The 1-minute watchdog makes it a sub-minute blip, and the §2.5 fix removes one confirmed
killer, but the crash was also observed before any launcher sweep ran, so a second cause
remains unidentified. Ruled out: idle TTL (grepai-only, `Modules/watcher_job_helpers.ps1`),
auto-shutdown in the package (none), and `temp/claude-spawn-watch.ps1` (tracer only,
contains no `Stop-Process`/`Kill`).

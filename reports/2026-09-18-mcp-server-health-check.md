# MCP stack health check — 2026-09-18 23:31–23:58 (GMT+12)

Scope: every server in the Toolport `Default` profile — **30 enabled servers**, at
least one real tool call each.

Method:

1. `toolport_status` → enumerated all 30 servers and their tool counts.
2. One Toolport code-mode fan-out (`toolport.callAsync` + `Promise.all`) calling one
   tool per server for the 25 servers that expose tools.
3. For the 5 servers Toolport lists with **0 tools**, a direct JSON-RPC
   `initialize` + `tools/list` handshake (HTTP POST for the http transports, raw
   stdio for the stdio ones) to prove whether the server itself is alive.

## Result summary

| Outcome | Count | Servers |
|---|---|---|
| Healthy — tool returned real data | 21 | automem, beads, cerememory, claude-mcp-server, context7, exa, filesystem, git, github, gitlab, graphenium, graphify, hermes-subagent, io.github.ofershap/markdown, jcodemunch, markdownify, opentoken, repowise, sequential-thinking, time, deepwiki |
| Degraded — transport works, no usable data | 4 | codegraph, grepai, heimdall, graft |
| Broken | 2 | atlas, memtrace |
| Alive but invisible to Toolport (0 tools in its catalog) | 3 | serena, Graphiti MCP, mcp-agent-mail |

**21 of 30 fully verified through Toolport. 3 more are healthy but Toolport
exposes none of their tools. 6 have real problems.**

## Healthy (21)

| Server | Tool called | Evidence |
|---|---|---|
| automem | `check_database_health` | `healthy`; FalkorDB + Qdrant connected; 391 memories / 391 vectors; synced |
| beads | `admin{action:debug}` | returned working-directory debug block |
| cerememory | `stats` | 17 records (all semantic), 2 raw journal pending; decay + dream enabled |
| claude-mcp-server | `getLogs` | real log entries returned (`명령 시작: echo hello`) |
| context7 | `resolve_library_id` | resolved `/vercel/next.js` |
| deepwiki | `read_wiki_structure` | `vercel/next.js` → full topic tree (our repo is not indexed — see note) |
| exa | `web_search_exa` | returned MCP spec page, searchTime 443 ms |
| filesystem | `list_allowed_directories` | `J:\audio\VAD`, `C:\Users\yuni`, `C:\Users\yuni\.zcode`, … |
| git | `git_status` | `On branch main… ahead of 'github/main' by 2 commits` |
| github | `search_users` | `total_count: 1`, `unifirer` (id 152607209) |
| gitlab | `whoami` | `uni.universefire`, id 11472300, state active |
| graphenium | `graph_stats` | schema 0.2.0, ast mode, js/py/ts |
| graphify | `graph_stats` | 7154 nodes, 9745 edges, max degree 159 |
| hermes-subagent | `session_search` | `success: true`, browsed recent sessions |
| io.github.ofershap/markdown | `list_files` | listed `CODE_REVIEWS\*.md` etc. |
| jcodemunch | `jcodemunch_guide` | returned guide v1.108.317 |
| markdownify | `get_markdown_file` | returned `README.md` content |
| opentoken | `opentoken_stats` | counters returned |
| repowise | `get_overview` | `Repository Overview: VAD` + architecture map |
| sequential-thinking | `sequentialthinking` | echoed thought 1/1 |
| time | `get_current_time` | `2026-09-18T23:37:36+12:00`, Friday |

Note on **deepwiki**: `unifirer/MCP-Watchers` is not indexed upstream
(`Repository not found. Visit https://deepwiki.com/... to index it`). The server
itself is fine — `vercel/next.js` returns a full structure.

## Degraded (4)

| Server | Symptom | Detail |
|---|---|---|
| codegraph | No graph DB for this repo | `[DB_ERROR] No codegraph database found at J:\audio\MCP-Watchers\.codegraph\graph.db. Run "codegraph build" first.` With `repo:"VAD"` it answers but `results: []`. |
| grepai | Index is empty | `grepai_index_status` → `total_files: 0, total_chunks: 0`, provider ollama / `nomic-embed-text`, last_updated 23:37. Server responds; there is nothing indexed. |
| heimdall | Search never returns | `kb_search` returned `(no output)` for three different queries, yet `~/.heimdall/global.db` holds **6091 cards** in `cards` / `vec_rowids`. A stale 0-byte `embed-index.lock` (2026-09-17 06:29) is the prime suspect. |
| graft | No tools at all | stdio handshake succeeds (`graft` v0.18.0, "This repo is indexed by graft…"), but `tools/list` returns `{"tools":[]}`. |

## Broken (2)

**atlas** — the process starts, logs
`ATLAS MCP Server initialization sequence completed successfully` and
`running with stdio transport`, then exits 1 with no stdout. Root cause is in
`J:\Programs\npm-global\node_modules\atlas-mcp-server\logs\combined.log`,
repeated on every launch:

```
"name":"Neo4jError","retriable":false},"level":"error",
"message":"Failed to initialize Neo4j driver","operation":"Neo4jDriver.initDriver.error"
```

There is no `.env` beside the package, so Neo4j credentials are missing.
**Fix: supply Neo4j connection config (or start Neo4j) before atlas can serve.**

**memtrace** — the proxy starts and answers a raw stdio handshake with 90 tools,
but every call through Toolport fails:

```
memtrace daemon unavailable: workspace 'J:\audio\MCP-Watchers' is not a member of
C:\Users\yuni\.config\memtrace\workspace.toml; memtrace would refuse the store scope.
Add it to the manifest or run a separate daemon for it.
```

Two other calls (`read_doc`, `fleet_status`) timed out instead.
**Fix: add `J:\audio\MCP-Watchers` to the memtrace workspace manifest and
restart the daemon.**

## Alive but showing 0 tools in Toolport (3)

Toolport's status line says "may still be connecting, or may need
authentication". All three answered a direct handshake, so the servers are up —
this is a Toolport-side discovery gap, not a dead server.

| Server | Transport | Handshake result |
|---|---|---|
| serena | stdio | `Serena 1.28.1`, **23 tools** (`find_symbol`, `get_symbols_overview`, `replace_symbol_body`, …). It takes roughly two minutes to boot its language servers — long enough that Toolport gives up. |
| Graphiti MCP | http `127.0.0.1:8004/mcp` | `Graphiti Agent Memory 1.29.1`, **13 tools** (`add_memory`, `search_nodes`, `search_memory_facts`, `build_communities`, …) |
| mcp-agent-mail | http `127.0.0.1:8765/api/` | `mcp-agent-mail 2.13.0.2`, **41 tools** (`health_check`, `ensure_project`, `register_agent`, `whois`, …) |

## Environment gotchas hit while probing

- `HTTP_PROXY=http://127.0.0.1:6438` is set. Python `urllib` honours it and
  returns **502 Bad Gateway** for `127.0.0.1`. Use `curl --noproxy '*'` or clear
  the proxy vars. `rtk` cannot resolve `curl` — call `curl.exe` directly.
- `/tmp` is not writable from Git Bash here; scratch files went to
  `C:\Temp\mcpprobe`.
- Toolport code mode has no `setTimeout`, and `listTools()` returns plain name
  strings rather than objects.

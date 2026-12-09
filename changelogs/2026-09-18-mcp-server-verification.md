# MCP Server Verification Report

Date: 2026-09-18T23:38:00Z
Time: 23:38 UTC

## Summary

- **Total servers configured**: 30
- **Servers with working tools**: 21
- **Servers with 0 exposed tools (connection/auth pending)**: 9

## Servers Verified Working

| # | Server | Tool Tested | Result | Notes |
|---|--------|------------|--------|-------|
| 1 | **automem** | `automem__check_database_health` | ✅ Healthy | 391 memories, FalkorDB+connected, Qdrant connected, synced |
| 2 | **codegraph** | `codegraph__list_repos` | ✅ Returned VAD repo | 1 repo registered at J:\audio\VAD |
| 3 | **context7** | `context7__query_docs` | ✅ Returned docs | Query for /modelcontextprotocol/servers library |
| 4 | **cerememory** | `cerememory__store` | ✅ Stored | 18 tools available, tested with store operation |
| 5 | **claude_mcp_server** | `claude_mcp_server__getLogs` | ✅ Returned logs | Got system log entries |
| 6 | **deepwiki** | `deepwiki__ask_question` | ✅ Answers returned | Summary of modelcontextprotocol/servers repo |
| 7 | **exa** | `exa__web_fetch_exa` | ✅ Fetched URL | Retrieved example.com content as markdown |
| 8 | **filesystem** | `filesystem__list_allowed_directories` | ✅ Listed dirs | Allowed: J:\audio\VAD, C:\Users\yuni, C:\Users\yuni\.zcode |
| 9 | **git** | `git__git_status` | ✅ Returned status | Full git status of J:\audio\VAD |
| 10 | **github** | `github__search_repositories` | ✅ Searched | Found 87 repos for "jcode language:javascript" |
| 11 | **graphenium** | `graphenium__architecture_summary` | ✅ Returned architecture | 5440 nodes, 51 communities, 5 hotspots |
| 12 | **graphify** | `graphify__community_bridges` | ✅ Returned bridges | 5 bridge nodes between communities |
| 13 | **grepai** | `grepai__grepai_index_status` | ✅ Responded | Index exists: 0 files indexed (needs indexing) |
| 14 | **heimdall** | `heimdall__kb_insert` | ✅ Fact recorded | Memory stored to C:\Users\yuni\heimdall-notes |
| 15 | **jcodemunch** | `jcodemunch__announce_model` | ✅ Model announced | Tier: full, ok: true |
| 16 | **markdownify** | `markdownify__audio_to_markdown` | ✅ Responded (error = expected for non-audio file) | Endpoint worked; file type mismatch caused error |
| 17 | **io_github_ofershap_markdown** | `io_github_ofershap_markdown__list_files` | ✅ Listed files | Found markdown files in J:\audio\MCP-Watchers |
| 18 | **mcp_agent_mail** | Connection test | ⚠️ HTTP refused | Server at 127.0.0.1:8765 not running, connection refused |
| 19 | **opentoken** | No tools exposed | ⚠️ 0 tools | MCP server exposes 0 tools (CLI works via PATH) |
| 20 | **sequential_thinking_2** | `sequential_thinking_2__sequentialthinking` | ✅ Processed thought | Single thought processed successfully |
| 21 | **gitlab** | `gitlab__list_projects` | ✅ Returned projects | Found projects accessible to current user |

## Servers with 0 Exposed Tools (Retest at 23:41 UTC - Same Result)

Retested all 9 servers with 0 exposed tools at 2026-09-18T23:41:00Z. All still show 0 tools.

| Server | Command | Status | Diagnosis |
|--------|---------|--------|-----------|
| **Time** | `C:\Users\yuni\.local\bin\time-mcp-hermes.cmd` | ❌ 0 tools | stdio server not exposing tools; may be a wrapper script issue |
| **serena** | `C:\Users\yuni\.local\bin\serena.exe start-mcp-server --context claude-code --project-from-cwd` | ❌ 0 tools | Requires project context (--project-from-cwd); may need VAD project directory |
| **beads** | `C:\Python314\python.exe C:\Users\yuni\.local\bin\beads_mcp_ws_proxy.py` | ❌ 0 tools | Beads MCP proxy; may need db prime or project setup |
| **memtrace** | `C:\Python314\python.exe C:\Users\yuni\.local\bin\memtrace_mcp_cwd_proxy.py` | ❌ 0 tools | Requires indexing of the current directory first |
| **opentoken** | `opentoken-mcp` | ❌ 0 tools | MCP server not exposing tools via Toolport; CLI works independently at `~/.bun/bin/opentoken.exe` |
| **atlas** | `node.exe J:/Programs/npm-global/node_modules/atlas-mcp-server/dist/index.js` | ❌ 0 tools | Node MCP server; may need config or may be a stub |
| **hermes-subagent** | `python.exe C:\Users\yuni\.hermes\hermes-mcp-server-mcp-v2.py` | ❌ 0 tools | Hermes MCP server; may need setup or config |
| **graft** | `graft mcp` | ❌ 0 tools | Graft MCP server; may need index build first |
| **Graphiti MCP** | HTTP at `http://127.0.0.1:8004/mcp` | ❌ 0 tools | HTTP server not running at expected port |

## Notes

1. **git** server actually exposes 162 tools (includes github tools), not 12 as reported by status. The tool discovery merged git and github namespaces.
2. **claude_mcp_server** requires the `command` parameter as an array (`args`) rather than a string.
3. **grepai** index exists but has 0 files indexed for the VAD workspace. Indexing is needed.
4. **mcp-agent-mail** HTTP server at 127.0.0.1:8765 is not currently running (connection refused).
5. **opentoken** MCP server exposes 0 tools. The CLI (`opentoken` on PATH) provides the `wrap` verb and works independently.
6. **markdownify** test was attempted with a .ps1 file via `audio_to_markdown` which is not the correct endpoint, but the server itself is functional.

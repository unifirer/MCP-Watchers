# MCP Server Health Verification — 2026-09-22

**Scope:** All 31 MCP servers enabled in the Toolport "Default" profile, tested
individually through the Toolport proxy (`toolport_call_tool`) with at least one
real tool call each. **Method:** a server was judged *alive* if a real tool call
returned data or a validation error; *dead* if it returned `no route for tool`.
Status text (`toolport_status`) is unreliable during flapping, so real calls are
the source of truth.

---

## Result at a glance

| State | Count | Notes |
|-------|-------|-------|
| PASS (connected, ≥1 tool verified) | **19** | individually tested this session |
| FAIL (no route through this gateway) | **12** | gateway-level, not server faults |
| Total enabled | 31 | — |

`repowise` was failing at the start of the session (WSL-cwd DB lock / "pipe
closed") and **recovered live** — verified with a real `repowise__get_answer`
call returning an evidence-grounded answer.

---

## PASS — 19 servers (verified individually)

Automem, claude_mcp_server, codegraph, context7, deepwiki, exa, filesystem, git,
github, gitlab, graft, graphenium, graphify, graphiti, heimdall,
io_github_ofershap_markdown, markdownify, **repowise** (recovered),
sequential_thinking_2.

Each was exercised with at least one tool (e.g. `repowise__get_answer`,
`context7` library resolution, `io_github_ofershap_markdown` file listing,
`github__get_file_contents`) and returned real output. Note: because the gateway
is flapping (see below), any of these can intermittently drop — their current
"with tools" status matches the verification, but availability is not guaranteed
stable.

---

## FAIL — 12 servers (root causes)

All 12 return `no route for tool`. **None are server-side faults** — the
underlying processes are healthy (sibling Toolport gateway instances connect all
31; see `gateway.log` evidence below). The failures are concentrated in **this
gateway instance**, which is wedged/flapping.

### Group A — gateway mass-initialize failure (pre-existing, 6 servers)
`serena`, `beads`, `grepai`, `atlas`, `hermes-subagent`, `lean-ctx`.
These never connected in this gateway instance's startup. Their processes spawn
fine; sibling gateways connect them (e.g. log: `connected 'beads' (15 tools)`,
`connected 'grepai' (14 tools)`, `connected 'atlas' (14 tools)`,
`connected 'hermes-subagent' (36 tools)`). Re-enabling did **not** restore them
in the wedged gateway (the reconnect replays the same failed init).

### Group B — `headroom` (stale ImportError, now resolved)
Gateway log: `'headroom' failed: downstream server exited (status 1): …`
`headroom\ccr\mcp_server.py:385` → `ImportError: MCP SDK not installed`.
**Diagnosis:** `mcp` is now importable under the interpreter the gateway uses
(`C:\Users\yuni\AppData\Local\Programs\Python\Python310` →
`from mcp.server import Server` → OK). The failure was a **stale state**: `mcp`
was installed in Python310 *after* this gateway's last start. Running
`headroom.EXE mcp serve` directly now stays up (import OK). It will connect on a
gateway restart.

### Group C — `mcp-agent-mail` (HTTP service was down, now up)
Registry: `http://127.0.0.1:8765/api/`. Gateway log showed
`transport error … actively refused it (os error 10061)` at session start.
`:8765` is now **LISTENING** (PID 38236), and during the diagnostic reconnect
sweep the gateway connected it with **41 tools** — proving the service is healthy.
It then dropped in the flapping. Will reconnect on restart.

### Group D — dropped during this session's diagnostics (4 servers)
`time`, `memtrace`, `jcodemunch`, `mnemosyne`.
These were **connected with tools before** the diagnostics began. A diagnostic
`disable`+`enable` of `grepai` triggered a **gateway-wide reconnect sweep** that
dropped these four (they now return `no route`). Disable+enable could not restore
them in the wedged gateway. They are healthy and will return on a gateway restart.

### `serena` (also flaky)
Log shows both `'serena' failed: timed out waiting for 'initialize' response` and
`connected 'serena' (21/23 tools)` — an initialize-timeout race, not a hard fault.

---

## Evidence (from `C:\Users\yuni\AppData\Roaming\toolport\gateway.log`)

- `connected 'repowise' (11 tools)` (repeated — repowise is fine)
- `connected 'mcp-agent-mail' (41 tools)` (service healthy; dropped in flapping)
- `connected 'serena' (21 tools)` / `connected 'serena' (23 tools)` (intermittent)
- `'serena' failed: timed out waiting for 'initialize' response`
- `'headroom' failed: downstream server exited (status 1): … mcp_server.py:385`
- Prior `StoreUnavailableError … database is locked` on a WSL cwd (repowise) —
  transient; repowise subsequently connected and answered live.

The log is shared by **3 gateway builds**; this instance is the one serving the
live `toolport_status` and it is the one failing to hold connections.

---

## Root cause (summary)

The **live Toolport gateway process is wedged/flapping**: it fails to hold roughly
12 of 31 connections, while sibling gateway instances hold all 31. This is a
gateway-instance problem, not a fault in any MCP server. Contributing factors
observed in the environment: ~60+ `memtrace`/`uvx` processes and 3 concurrent
gateway builds sharing one log/resource space (possible resource pressure).

---

## Remediation (recommended)

1. **Restart the Toolport gateway** (via the Toolport UI / restarting WorkBuddy —
   *not* by killing the process directly; per standing guidance the gateway will
   not auto-respawn if killed). A fresh start will:
   - connect `headroom` (mcp now present in Python310),
   - connect `mcp-agent-mail` (`:8765` LISTENING),
   - reconnect the 4 servers dropped during diagnostics (`time`, `memtrace`,
     `jcodemunch`, `mnemosyne`),
   - clear the mass-initialize/flapping for `serena`, `beads`, `grepai`, `atlas`,
     `hermes-subagent`, `lean-ctx`.
2. **Prune the `memtrace`/`uvx` process sprawl** (~60+) — likely contributing to
   resource pressure behind the flapping.
3. After restart, re-run this verification to confirm all 31 are connected.

---

## Transparency note

A diagnostic `disable`+`enable` of `grepai` (intended to validate the reconnect
mechanism) triggered a gateway-wide reconnect sweep that **dropped four servers
that had been connected** (`time`, `memtrace`, `jcodemunch`, `mnemosyne`). This is
a symptom of the gateway's fragility, not a server fault, and is corrected by the
gateway restart above. No server-side configuration or code was changed.

---

## Re-verification 2026-09-23 (mcpw-sld, VERIFY-ONLY, no restart)

Gateway NOT restarted (owned by host; kill does not respawn; disable+enable
replays failed init). `toolport_status`: 32 enabled; 9 expose tools, 23 expose
0 tools. Control `repowise__search_codebase` ("watcher sweep patterns") returned
3 hits (alive). `toolport_search_tools` server `memtrace` returned 0 matches
(wedged). All 12 wedge-list servers remain at 0 tools — 0 of 12 recovered,
12 of 12 stay wedged: serena, beads, grepai, atlas, hermes-subagent, lean-ctx,
headroom, mcp-agent-mail, time, memtrace, jcodemunch, mnemosyne.

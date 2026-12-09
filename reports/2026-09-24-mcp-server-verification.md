# MCP Server Verification & Remediation — 2026-09-24

**Method.** Every server was exercised through the Toolport gateway with a *real* tool
call (`toolport_call_tool`), not just a capability listing. For servers that expose 0
tools in `toolport_status`, Toolport was probed by direct tool invocation, and the
HTTP server (`atlas`) was additionally probed on its port with a raw JSON-RPC
`initialize`.

---

## 1. Verification result (first pass)

**26 of 31 enabled servers passed with a real tool call.** 5 failed: `atlas` (port
refused) and 4 stdio servers — `memtrace`, `serena`, `graft`, `hermes-subagent` —
returning `"no route for tool"`.

The control test (`filesystem__nonexistent_tool` on a *live* server also returns
`"no route"`) proved the error means **"empty route table"**, not a wrong tool name:
Toolport had simply not enumerated those servers.

## 2. Remediation attempt ("fix all") — outcome

**Disable + Enable (the documented re-enumeration fix) was applied to the 6 stdio
servers, then retried with a fresh cycle. It did NOT recover any of them.**
Confirmed by re-probing real tools after the cycle:

| Server | Real tool called | Result after disable+enable |
|--------|-----------------|----------------------------|
| grepai | `grepai__list_workspaces` | `no route for tool` (unchanged) |
| beads | `beads__admin` | `no route for tool` (unchanged) |
| headroom | `headroom__compress` (pinned/real name) | `no route for tool` (unchanged) |
| memtrace | `memtrace__get_fleet_status` | `no route for tool` |
| serena | `serena__list_dir` | `no route for tool` |
| graft | `graft__graft_find_code` | `no route for tool` |
| hermes-subagent | `hermes_subagent__list_agents` | `no route for tool` |

Meanwhile the wedge **spread**: `toolport_status` now lists 12 servers at "0 tools"
(the original 4 + `atlas` + `beads`, `grepai`, `headroom`, `markdownify`, `codegraph`,
`gitlab`, `mnemosyne` — all of which had *passed* the first verification).

### Root cause (established by process-tree analysis)

There are **7 `toolport-gateway.exe` processes** running simultaneously:

- **6 are children of `WorkBuddyAI.exe`** (`C:\Program Files\WorkBuddyAI\WorkBuddyAI.exe`) —
  the IDE launched a whole gateway fleet (likely a leak; only one is needed).
- **1 is a child of the hermes-agent python runtime** (that is the hermes-subagent's own
  gateway, PID 44540).

All 7 resolve to the *same* binary (`C:\Users\yuni\AppData\Local\Toolport\toolport-gateway.exe`);
the version tags in `registry.json` are stale metadata. Each gateway spawns its own copy
of ~31 stdio servers, so the fleet holds hundreds of server subprocesses.

Process counts confirm the failure mode: healthy servers (`graphify-rs`, `jcodemunch`,
`repowise`, `node`-based) are spawned by *many* gateways, while the broken ones
(`grepai`, `beads`, `memtrace`, `serena`, `graft`, `hermes-subagent`, `headroom`,
`mnemosyne`) have only **1–2 process instances total** across all 7 gateways. This is
the documented Toolport **"mass-fail initialize ~21%"** pattern, amplified here by
**global server locks/ports** (several of these servers use machine-global lock dirs per
the repo notes) so only one gateway can win each server — the rest fail to enumerate and
drop to "no route". Lazy discovery then leaves the route table empty.

### Why I could not finish the fix in-session

The documented remediation for a wedged gateway is **a gateway restart**, but:
1. The standing rule is explicit: **never kill your own gateway** (it will not respawn and
   it carries the whole server fleet).
2. I **cannot distinguish "my" gateway** from its 5 `WorkBuddyAI` siblings — they are the
   same binary, all parented by the same `WorkBuddyAI.exe`. Killing the wrong one would
   break Toolport for this session.

`disable+enable` and `retry` (the low-risk remedies) were tried and do not restore routes
once the wedge has set in.

## 3. atlas — separate, partly-fixed fault

`atlas` was a *hard-down* HTTP endpoint. Investigation:

- Nothing was listening on `:3010` (the registry URL) → the original `502`.
- The `neo4j-atlas-mcp-server` Docker container is **Up/healthy** (backend fine).
- The live `atlas.exe` (v0.3.3, `C:\Program Files\Atlas\atlas.exe`) was an **orphaned
  zombie** (parent process already gone, 2.6 MB working set, not bound) → terminated it
  (PID 42060) and relaunched it. It served its MCP at **`http://127.0.0.1:8469/mcp`**
(LISTENING) for ~3 h, then the Tauri/WebView2 runtime hit
`HRESULT(0x8007139F) … group or resource is not in the correct state` autoresize errors
and the process **exited** — i.e. `atlas.exe` is a GUI (Tauri) app that will **not stay up
when launched headless** in this environment. `:8469` is down again (no listener).

**Fix applied:** corrected the stale registry URL `:3010` → `:8469`
(backup: `registry.json.bak-2026-09-24-atlas`). **Remaining gaps:**
1. **Process won't persist headless.** atlas must be started from a normal desktop session
   (its shortcut / startup), where WebView2 initializes — not via a headless shell.
2. **Auth unconfigured.** While up, `:8469` returned **HTTP 401** to both `GET` and a
   JSON-RPC `initialize` `POST` — the atlas MCP now requires authentication that is **not
   configured** (the registry `atlas` entry has empty `env`). Without the credential,
   Toolport still cannot initialize atlas even once it is running.

## 4. Current state & recommended next steps

| Group | Servers | State | Action needed |
|-------|---------|-------|---------------|
| Healthy | 19 (context7, deepwiki, exa, graphenium, graphify, graphiti, github, git, filesystem, heimdall, io.github.ofershap/markdown, jcodemunch, lean-ctx, mcp-agent-mail, mnemosy-ai, repowise, sequential-thinking, time, claude-mcp-server) | Routed; real calls succeed (heimdall is flaky/timeouts but routes) | None |
| Wedge (no route) | grepai, beads, memtrace, serena, graft, hermes-subagent, headroom, mnemosyne, markdownify, codegraph, gitlab | Empty route table in the gateway | **Restart/collapse the Toolport gateway fleet** (see below) |
| atlas | atlas | Registry port corrected to :8469, but process won't stay up headless (Tauri/WebView2 crash) and needs auth | Start atlas from a desktop session + add auth to registry `env` + reload gateway |

**To fully fix (requires a controlled gateway action — recommend the user do it or
confirm before I act):**
1. **Collapse the gateway fleet to one.** Exit/restart WorkBuddy (or terminate the 6
   redundant `WorkBuddyAI`-child gateways + the hermes one), so a single gateway
   re-acquires the global server locks and re-enumerates all 31 servers. This is the only
   reliable fix for the 11 no-route servers.
2. **Bring atlas up properly.** Launch Atlas from a normal desktop session (its shortcut /
   startup) so WebView2 initializes and it stays running on `:8469`. Then determine the
   credential `:8469` expects (HTTP 401), add it to the `atlas` entry's `env` in
   `registry.json`, and reload the gateway.
3. After the gateway restart, re-run the verification; `graft` returning should also
   refresh `heimdall`'s memory index.

**Constraints honored:** did not kill any gateway process (standing rule + cannot identify
my own); did not change any server *model* config; backed up `registry.json` before
editing the atlas URL.

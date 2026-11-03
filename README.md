# MCP-Watchers

Standalone repository for the watcher launcher. Extracted from `J:\audio\VAD`
on 2026-09-17. Renamed from `MCP Watchers` to `MCP-Watchers` the same day.

Repo: `J:\audio\MCP-Watchers`
Issue tracker: beads, database `mcpw`, server mode on `127.0.0.1:43413`.
Issues are named `mcpw-<hash>`.

The launcher opens a four-pane Windows Terminal grid. Each pane tails the live
log of one MCP service:

| Pane | Service | Port |
|------|---------|------|
| TL | grepai | - |
| BL | graphify-rs | - |
| TR | graphenium | - |
| BR | repowise | - |

The launcher also supervises the backends:

| Service | Port |
|---------|------|
| litellm (LLM fallback proxy) | 4000 |
| mcp-agent-mail | 8765 |
| claude-mcp | 8080 |
| memtrace | 3030 |
| graphiti embed proxy | 8003 |

`graphiti-mcp` (:8002) is a Docker container (`restart: always`, native HTTP
container :8000 -> host :8002). Toolport reaches it at
`http://127.0.0.1:8002/mcp`. The launcher does not spawn or supervise the
container. It still depends on the host embed proxy (:8003), litellm (:4000)
and FalkorDB (:6379) via `host.docker.internal`.

Toolport talks to the container's HTTP endpoint directly. The former host-side
MCP proxy (`mcp_proxy.py`, :8004) existed to pin the docker `Mcp-Session-Id`
for a stateless client. It was retired on 2026-09-20: an isolated probe showed
Toolport 1.18.0 negotiates the session id itself and connects straight to
:8002 (13 tools). The launcher no longer spawns or supervises it, the
`MCPHttpWatchdog` target for :8004 was removed, and the `GraphitiProxy8004`
scheduled task is disabled.

## Layout

```
###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1   entry point
###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.bat   double-click wrapper
###2.llm_fallback_proxy.py                                             litellm fallback proxy
Modules\watcher_job_helpers.ps1                                        parent-death jobs
Modules\watcher_log_tail.ps1                                           incremental log reader
Modules\watcher_pane_scripts.ps1                                       pane script builder
Modules\watcher_patterns.ps1                                           regex patterns
Modules\watcher_teardown.ps1                                           tree-kill and sweep
tests\                                                                 50 Pester suites, 31 pytest files
docs\                                                                  guides, reviews, plans, changelogs
```

The graphiti glue is install-resident, not repo code. `embed_server.py`
(:8003) is resolved from the graphiti-mcp install tree at runtime:
`%LOCALAPPDATA%\Programs\graphiti-mcp\mcp_server\embed_server.py`. The former
shared copy (`J:\audio\shared\graphiti`) was retired on 2026-09-20 - it was a
byte-identical duplicate of the install copy and has been deleted.
`mcp_proxy.py` (the old :8004 adapter) is also retired and unused since
2026-09-20 (see above).

## Run

Double-click the `.bat`, or run the `.ps1` directly:

```powershell
pwsh -NoProfile -ExecutionPolicy Bypass -File "###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1"
```

The launcher is a single-instance program. A second launch exits silently while
the first one holds the lock.

## Autostart, and who owns :8787

The launcher is **not** autostarted. It starts only when you start it (see
"Run" above). An HKCU Run entry used to launch it at logon through a repo
`###1...autostart.cmd`; both were removed on request — it must not start
unconditionally at every logon.

If you start it from your own launcher or script, `cd` into the repo root first:
the launcher watches the current working directory (see below), and a logon
trigger inherits an unpredictable one.

**Why the proxy itself is not autostarted either.** `:8787` (headroom proxy) has
exactly ONE supervised starter: the launcher's backend supervisor, registered as
`Start-BackendSupervisor -Name 'headroom-proxy' -Port 8787`. Giving the proxy
its own autostart entry would put two starters on one singleton — the shape
that produced the memtrace flap and `mcpw-ymo`. The same rule already holds for
the other launcher-owned ports: the `\MCPAgentMail8765`, `\ClaudeMCPServer8080`
and `\GraphitiProxy8004` logon tasks are all **Disabled**.

So: the launcher runs only when started, and while it runs it starts and heals
`:8787`. Do not add a second `:8787` starter — disable or delete it.

## Workspace root

The launcher watches the **current working directory**. The Windows Terminal
panes open with `-d .`, so every pane, indexer, and log directory resolves
against the directory the launcher started in.

This makes the tool reusable across repositories. To watch another repository,
place a shortcut in that repository and set the shortcut's *Start in* field to
the repository root. Do not copy the `.ps1` itself.

`$env:VAD_WORKSPACE_ROOT` is an optional fallback. The launcher uses it only to
locate `Modules\watcher_*.ps1` when the module folder is not next to the
launcher. Leave it unset for normal use.

## MCP provisioning

The launcher provisions six MCPs in whatever repository it is launched from,
before any watcher spawns: `graphenium`, `repowise`, `graphify-rs` (optional),
`graft`, `memtrace`, `grepai`. It creates the per-repo artifacts each server
needs — workspace config, wiring graph, store membership, vector index. It does
not install the tools; see Prerequisites.

Two modules split the job:

- `Modules\watcher_mcp_detect.ps1` — the read side. `Test-<Mcp>Initialized`
  answers "is this repo already provisioned?" and
  `Get-McpInitializationReport` prints one row per MCP.
- `Modules\watcher_mcp_provision.ps1` — the write side. Walks
  `Get-McpProvisionPlan` in order and invokes each tool.

It is idempotent. Each completed step is recorded in `.mcpw-provision/state.json`
at the repo root (gitignored, regenerable), so a second launch runs no tool and
costs well under a second. `-Force` re-runs everything. Every step is gated on a
detection probe both before and after its command, so a tool that exits 0 without
producing its artifact is reported as skipped rather than recorded as provisioned.

A provisioning problem never aborts the launch: a missing binary, an
unsatisfiable probe or a failed command degrades to a logged `skipped` row and
the launcher continues with the remaining steps.

### Previewing a run with `-ReportOnly`

`Invoke-McpProvisionForRepo -ReportOnly` answers "what would this do?" without
doing it. It runs the six detection probes and returns one row per MCP:

- `stamped` — the probe already reports this repo provisioned; nothing would run.
- `skipped` — no runnable tool, or an optional step's opt-in file is missing.
- `planned` — this step would execute its command.

No provisioning command runs and no stamp is written. It reports ground truth
from the probes, **not** from the stamp, so a step whose stamp says done but
whose artifact is gone comes back `planned` — the case the stamp gate cannot see.

It is not free: a probe whose artifact already exists shells out to confirm it
(`grepai status`, `repowise doctor`), measured at ~40s on this repo. A probe
whose artifact is absent short-circuits without spawning anything. That is still
far cheaper than the memtrace index and grepai first scan a real run spends.

`dev_tools\mcp_provision_report.ps1` is the runnable wrapper — it prints the
per-MCP table and names what a real launch would run:

```powershell
.\dev_tools\mcp_provision_report.ps1 -Path J:\audio\VAD
```

It takes `-Path` (default: the current directory) and pauses before closing when
it is double-clicked from Explorer.

## Prerequisites

The launcher does not bundle the watchers it supervises. Install these
separately and keep them on `PATH`:

`memtrace`, `grepai`, `gm` (graphenium), `repowise`, `codegraph`, `litellm`,
`ollama`, `node`, `python`, and Windows Terminal (`wt.exe`).

`codegraph watch` is opt-in freshness only: `codegraph build` creates
`.codegraph/graph.db` once and every query works without the watcher (data just
goes stale). The launcher runs `codegraph watch <root>` headless when `codegraph`
is on PATH; otherwise it warns and continues. If the graph looks stale, run
`codegraph build` (or `codegraph update <files>`) manually.

Three install shapes are handled. A native `codegraph.exe` is spawned directly.
An npm bin shim of the **real CLI** (`npm install -g @optave/codegraph`) is not a
PE image, so it is re-expressed as `node.exe <cli.js> <args>` - the launcher parses
the shim and expands its `%dp0%` entrypoint rather than hardcoding a package path.
A **declick adapter shim** (`~/.declick/bin/codegraph`, created by wrapping the
codegraph MCP server) is re-expressed as `node.exe <run.mjs> codegraph <args>`.
That adapter exposes only the MCP query surface and has **no `watch` verb**
(verified 2026-09-19: 35 verbs, none of them watch/build/update - `codegraph watch .`
returns `unknown verb watch` and exits 2), so the launcher warns and skips instead of
registering a dead PID. `PATH` must resolve the real shim first;
`J:\Programs\npm-global` (index 58) already precedes `~/.declick\bin` (index 95) here.
On a box where the real CLI is missing, the adapter shim owns the bare name and
`codegraph build` fails with `unknown verb build` - install the real CLI to fix it.
A stale shim whose entrypoint no longer exists is refused rather than spawned.

## Tests

Two gates, and **both are required** — neither is a superset of the other, so a
green run of one says nothing about the other. mcpw-xeu.11: this section used to
call the Pester gate "canonical, no pytest needed" while documenting the pytest
run twenty lines later, which read as "pytest is optional". It is not.

**Pester is authoritative for the PowerShell launcher** — `###1...ps1`,
`Modules\*.ps1`, and every `tests\*.tests.ps1` suite:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tests\run_launcher_tests.ps1
```

Exit code 0 means all checks pass for that gate.

**pytest is authoritative for the Python modules** — `Modules\*.py`,
`dev_tools\*.py`, and the `tests\test_*.py` files. Use the pinned repo venv;
bare `python` has no pytest here:

```powershell
cd tests
..\.venv\Scripts\python.exe -m pytest -c pytest.ini test_launcher.py -q
```

`tests\run_pytest.ps1` picks the interpreter for you (venv first, then
machine-wide candidates) and applies the `-c` rule. Create the venv with
`uv venv --python 3.14 .venv` and install
`psutil pywin32 pytest filelock pyyaml` into it; verify it with
`dev_tools\check_venv.py`. See `docs\guides\pytest-environment.md` section 8.

`tests\pytest.ini` is intentionally minimal. It does not inherit the VAD audio
suite configuration. Some tests skip when a service such as grepai is not
running. That is by design. Do not start a service just to make a test run.

## Origin

Source: `J:\audio\VAD`, revision of 2026-09-17. The first commit is a verbatim
copy. See `docs\` for the extraction plan, the prior code reviews, and the
change log.

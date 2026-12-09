# headroom proxy: isolated venv + launcher supervision — 2026-09-23

The headroom `:8787` proxy could not start at all, and nothing supervised it.
Both are fixed here. Two beads, one chain: `mcpw-llj` → `mcpw-jbc` → `mcpw-a5q`.

## `mcpw-llj` — the shared Python310 interpreter is not repairable by pinning

Found while chasing the proxy start failure. `C:\Users\yuni\AppData\Local\Programs\Python\Python310\Lib\site-packages`
has lost files to interrupted pip runs:

- 30 `~`-prefixed orphan directories (pip's rename-then-replace interrupted;
  numpy appears 4 times, torch 5 times)
- 18 dist-info directories with no METADATA (7 of them empty)
- 8 completely empty top-level package directories
- `aiohttp` and `async_timeout`: dist-info present, importable code absent

Blast radius is every Python310 consumer, not just headroom. Measured directly
on 2026-09-23: `import litellm` in Python310 dies with
`ModuleNotFoundError: No module named 'aiohttp'` — after pydantic had already
been bumped to 2.13.4 in an earlier attempt. That is the cascade the bead
predicted, which is why the decision taken is **route 1: isolate the consumer**,
not route 2 (targeted `--force-reinstall`).

### The decision, and what it costs

| | |
|---|---|
| Chosen | dedicated venv for the headroom proxy |
| venv | `C:\Users\yuni\.headroom\proxy-venv` (CPython 3.10.6, `uv venv`) |
| install | `uv pip install "headroom-ai[proxy]==0.36.5"` (uv 0.9.6, 1m23s) |
| version | deliberately the same 0.36.5 as the broken install — the goal was to fix the environment, not to change the product |
| extras | `[proxy]` only. The Python310 install also carries html/reports/evals/image extras (trafilatura, openpyxl, sentence-transformers, datasets, scikit-learn, rapidocr, pillow, sentencepiece); the proxy does not need them |

**Nothing was deleted and nothing was repaired.** The 30 orphans, the 18
metadata-less dist-info dirs and the 7 empty ones are all still there. Other
Python310 consumers are still broken. That is the deliberate trade: bounded and
reversible over machine-wide repair, per the bead's own preference.

Verified by running, not reading:

- `import litellm`, `from litellm import completion` → OK (aiohttp 3.14.3, pydantic 2.13.5)
- `headroom.pricing.litellm_pricing` and `headroom.providers.anthropic` import OK —
  the exact two modules that died in Python310
- isolation is real, not assumed: the venv's `sys.path` contains only Python310's
  **stdlib** directories (`python310.zip`, `DLLs`, `lib`, the Python310 root).
  `Python310\Lib\site-packages` is not on it

## `mcpw-jbc` — the proxy starts, and answers `/livez`

Acceptance from the bead: *the proxy binds 127.0.0.1:8787 and `GET /livez`
returns 200*. Met:

```
GET /livez   → 200 {"service":"headroom-proxy","status":"healthy","alive":true,"version":"0.36.5",...}
GET /health  → 200 ready=true, upstream https://api.anthropic.com healthy, rust_core loaded
GET /readyz  → 200
```

Fix 1 from the bead (bump pydantic inside Python310) had already been applied
and did not converge — the next blocker was the missing `aiohttp`. Fix 2
(`headroom update` to 0.38.0) was not taken. Fix 3 (venv) is what shipped.

`headroom doctor`'s "nothing routes through :8787" note still stands: the proxy
is up, no client is pointed at it. That is a routing decision, not a start
failure, and it is out of scope here.

## `mcpw-a5q` — the launcher owns `:8787`

`###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1`:

- `Start-HeadroomProxyBackend` added inside `$backendSupervisorScript`. Runs
  `<USERPROFILE>\.headroom\proxy-venv\Scripts\headroom.exe proxy`, overridable
  via `HEADROOM_PROXY_EXE`; a missing exe is a logged skip, never a throw;
  per-attempt logs under `%LOCALAPPDATA%\headroom` (the `New-BackendAttemptLog`
  pattern, so no attempt's output is overwritten by the next).
- dispatch: `elseif ($BackendName -eq 'headroom-proxy') { $newPid = Start-HeadroomProxyBackend }`
- duplicate-reap token: image `python.exe`, token `proxy-venv` — unique to that
  venv, so the every-4th-loop reaper can only ever see our own processes.
- registration:
  `Start-BackendSupervisor -Name 'headroom-proxy' -Port 8787 -Health 'http://127.0.0.1:8787/livez' -Log $supHeadroomLog`
  — the health probe is `/livez`, per the bead, not a bare TCP connect.
- comments updated: the supervisor header and the SINGLE-OWNER INVARIANT now
  name `headroom-proxy` as the `:8787` owner, and the teardown block lists it
  among the persistent singletons excluded from `RootPids`.

Verified:

- whole file parses with **0 errors** under PS 7.6.6; the new function appears
  exactly once
- `tests\backend_sweep_safety.tests.ps1` → **8 passed, 0 failed**
- the two assertions `launcher_tests.ps1` T25 makes about the supervisor block
  were replicated against the edited source (dot-source present, no inlined
  `Test-LauncherAlive` / `Limit-LogSize` / `Get-LitellmBackoffDelay`): all pass.
  T25 was not run from the harness itself — `launcher_tests.ps1` terminates real
  tailers by name and was left alone
- **the acceptance test itself**: the extracted `$backendSupervisorScript` was
  run for real against a killed `:8787`. Log:

```
[14:54:12] headroom-proxy supervisor started (port 8787, Option A: exits with launcher, backend persists)
[14:54:47] headroom-proxy port 8787 dead - relaunching (failure 1)
[14:54:48] relaunched headroom proxy (PID 73740) on :8787 log=...\proxy-8787.20260923-145447-681.log
[14:56:02] headroom-proxy relaunch PID 73740 bound :8787 within 90s - failure counter reset
```

### Scope corrections, recorded rather than silently dropped

- **Step 1 of the bead does not apply as written.** `watcher_mcp_detect.ps1` and
  `watcher_mcp_provision.ps1` implement a **per-repo** initialization contract —
  the detect header states the probes answer *"is this repo already initialized
  for that tool?"*. headroom has no repo-local initialization state: it is a
  machine-wide proxy plus a Toolport-registered stdio MCP. There is nothing
  per-repo to detect or provision.
- **No pane cell.** The Windows Terminal grid is 3x2 and all six cells are taken
  (five watchers + heimdall).
- **Toolport registry not edited.** It is master-owned configuration. Ownership
  is recorded in the launcher comments and here.
- **`Modules\watcher_patterns.ps1` not touched, deliberately.** The proxy's
  command line matches none of the existing sweep patterns, so the takeover
  sweep already leaves it alone — correct for a persistent singleton. Adding a
  `Persistent = $true` entry would only churn `watcher_patterns.tests.ps1`.

### Not verified

The launcher was **running** (PID 19756) throughout this change and was not
restarted, so the registration line has not executed inside a real launcher
start. It takes effect on the next launcher start.

## Related: the headroom proxy is not the headroom MCP server

They are different processes and stay that way. `headroom mcp serve` is a
Toolport stdio entry (Toolport owns its lifecycle); the `:8787` proxy is a
long-lived daemon now owned by the launcher. The proxy must **not** also be
registered through `headroom install apply` — two managers for one daemon is the
memtrace flap class that `mcpw-ymo.2` exists to prevent.

`mcpw-ita` closed in the same pass: `Get-ScheduledTask` answers again (the
2026-09-23 sandbox block is gone), and **no** scheduled task references
`headroom` or `8787`. The only MCP-Watchers task is
`\MCPWatchers\ClaudeSpawnWatch`, a logon-triggered process tracer.

`mcpw-anb` stays open with its answer recorded: the launcher is started from
Explorer by hand (parent PID 7592 = `explorer.exe`), so after a reboot nothing
starts the stack — and therefore nothing starts the proxy. Making the proxy
survive a reboot without the launcher would need a logon trigger for the
launcher itself (or a second starter for `:8787`, which the single-owner rule
forbids). That is master's call and was not taken.

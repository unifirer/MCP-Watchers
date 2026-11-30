# Gas City ACP cwd defect: fixed with a Windows-side cwd shim (2026-12-01)

Companion to `2026-11-30-gascity-acp-cwd-fix-handover.md`. Also completes the
model tiering prerequisite across all four cities.

## The defect

`gc` runs inside WSL (`gc.cmd` wraps `wsl -e bash -c`). It launches the
Windows `jcode.exe acp` and sends ACP `session/new` with a WSL work_dir:

```
{"method":"session/new","params":{"cwd":"/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-Watchers"}}
```

`jcode.exe` rejects it:

```
{"error":{"code":-32602,"message":"ACP cwd must be absolute: /tmp/docker-desktop-root/..."}}
```

The adapter stays alive at 0.0% CPU, never opens a session, and every nudge
queues forever.

## Root cause in source

`internal/runtime/acp/protocol.go` builds the request verbatim:

```go
func newSessionNewRequest(workDir string, mcpServers []runtime.MCPServerConfig) (JSONRPCMessage, int64) {
        return newRequest("session/new", SessionNewParams{
                Cwd:        workDir,
```

`workDir` arrives from `internal/runtime/acp/acp.go:293`
(`p.handshake(hsTimeoutCtx, sc, cfg.WorkDir, cfg.MCPServers)`) and `cfg.WorkDir`
is GC's WSL city path. There is no path translation anywhere, and the repo has
no WSL-path handling at all (`git grep -i "wsl|docker-desktop-root|mnt/host"`
over `*.go` returns nothing).

The launch command itself is assembled in
`internal/config/provider.go` `ACPCommandString()` as
`command + " " + shellquote.Join(args)`, then executed by
`internal/runtime/acp/acp.go` as `exec.Command("sh", "-c", command)`. That is
the seam used here.

## Fix applied

A transparent ACP proxy on the Windows side. It rewrites `params.cwd` from the
WSL host-mount form to the Windows drive form and passes every other byte
through unchanged.

```
/tmp/docker-desktop-root/run/desktop/mnt/host/<d>/<rest>  ->  <D>:\<rest>
```

The golden path (upstream) is a `Cwd` translation in
`newSessionNewRequest`, gated on a Windows-executable provider command. The
stock gc binary is 135 MB, Linux ELF, and no v1.5.1 source or Go toolchain is
available in this WSL distro, so a source patch cannot be built here. The shim
implements the same translation at the provider-command seam, which needs no
gc rebuild.

### Files

| Path | Role |
|---|---|
| `C:\Users\yuni\.jcode\acp_cwd_shim.py` | installed shim (machine path, used by every city) |
| `J:\audio\MCP-Watchers\tools\acp_cwd_shim.py` | repo copy |
| `J:\audio\MCP-Watchers\tests\test_acp_cwd_shim.py` | 11 mapping and rewrite unit cases |
| `J:\audio\MCP-Watchers\tests\e2e_acp_cwd_shim.py` | positive end-to-end proof |
| `J:\audio\MCP-Watchers\tests\e2e_acp_cwd_negative.py` | negative control without the shim |

### Provider wiring (all four cities)

```toml
[providers.jcode-high]
command = "/tmp/docker-desktop-root/run/desktop/mnt/host/c/Python314/python.exe"
args = ["C:/Users/yuni/.jcode/acp_cwd_shim.py", "acp"]
args_append = ["--socket", "...jcode-gc-high.sock", "--provider-profile", "surplus-gc-high"]
```

Two path-form constraints, both load-bearing:

1. `command` must be the **WSL** path. gc resolves the command through
   `sh -c`, and a Windows path in `command` fails with
   `provider not found in PATH: provider "jcode-high" command "C:/Python314/python.exe"`.
2. the shim argument must be the **Windows** path. `python.exe` resolves its
   script argument against Windows path rules, so
   `C:/Users/yuni/.jcode/acp_cwd_shim.py` works while a `mnt/host` path does not.

## Proof

Mapping unit test, 11/11 pass:

```
PASS '/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-Watchers' -> 'J:\audio\MCP-Watchers'
PASS '/tmp/docker-desktop-root/run/desktop/mnt/host/c/Users/yuni/Desktop/sex and culture' -> 'C:\Users\yuni\Desktop\sex and culture'
PASS '/home/user/project' -> None (untouched)
PASS '/tmp/docker-desktop-root/run/desktop/mnt/host/1bad' -> None (untouched)
failures: 0
```

Positive end-to-end, a WSL cwd that jcode rejects directly:

```
session/new -> OK sessionId='session_macaque_1796064088396_34ceb703485b1a6e'
RESULT: PASS
```

Negative control, same call straight to `jcode.exe`:

```
session/new -> ERROR: {"code": -32602, "message": "ACP cwd must be absolute: /tmp/docker-desktop-root/..."}
RESULT: PASS (defect reproduced without shim)
```

Live city, launched from WSL by gc:

```
$ gc session list
ID                    TEMPLATE  STATE   REASON          LAST ACTIVE  LAST NUDGE
mcpwcity-wisp-tfsesg  bd.dog    active  session,config  9m ago       -
mcpwcity-wisp-cqo     mayor     active  session,config  46s ago      46s ago
```

Both sessions run the shim command, `last_nudge` and `last_active` advance
together, and the ACP children consume CPU (2.2 s and 2.8 s) instead of
sitting at 0.0%. `.gc/nudges/state.json` drains to `{}`, so the queued
dispatcher delivers.

## Second defect fixed: dolt missing from the WSL PATH

`gc doctor` reported `✗ dolt:check-dolt — dolt binary not found` and
`⚠ dolt-version — dolt binary not in PATH`, which also blocked `gc start`.
Dolt 2.7.7 exists at `/root/.local/bin/dolt` but `/etc/profile.d/dolt-path.sh`
never runs for `wsl -e bash -c`.

`C:\Users\yuni\go\bin\gc.cmd` now prepends `/root/.local/bin` (backup
`gc.cmd.bak-doltpath-20261201`). Result:

```
✓ dolt:check-dolt — dolt available (dolt version 2.7.7), flock ok, lsof ok
98 passed, 10 warnings, 1 failed
```

Remaining failure is `order-firing-current` (stale scheduled orders), unrelated
to ACP.

## Model tiering (prerequisite, completed)

52 agents per city, identical distribution, zero on plain `jcode`:

| Tier | Effort | Count |
|---|---|---|
| `jcode-high` | max | 19 |
| `jcode-med` | high | 24 |
| `jcode-low` | low | 9 |

Tier carriers are `surplus-gc-high/med/low` in `C:\Users\yuni\.jcode\config.toml`,
each pinning model `deepseek-v4.1-flash-1017` with
`supports_reasoning_effort = true` and a model-level `reasoning_effort`.

### Rig patch schema (was the earlier blocker)

Nested `[[patches.rigs.agent]]` blocks are silently dropped. `RigPatch` in
`internal/config/patch.go` has only `name`, `path`, `prefix`, `default_branch`,
`suspended`, `suspended_on_start`, `formula_vars`. Rig-scoped agent patches are
a flat `[[patches.agent]]` list with a `rig = "<rig name>"` targeting key
resolved by `qualifiedNameFromPatch(rig, name)`; `rig = "*"` matches all rigs
plus city scope.

## Operational notes

- A running supervisor caches config from its own start time. `supervisor
  reload` and `gc session reset` are not enough after a provider-command
  change: sessions keep their stored `command`. Do
  `kill -9 <supervisor pid>` then `gc supervisor start`.
- `gc` collides with the PowerShell `Get-Content` alias. Call
  `C:\Users\yuni\go\bin\gc.cmd` explicitly, and pass the city via
  `-WorkingDirectory` rather than `--city` (spaces in `sex and culture`).
- `gc session nudge` reports `live delivery is unsupported for jcode-high`
  because the gate keys on the exact provider name `jcode`. Delivery still
  works through the queued dispatcher, verified above. Making the gate
  provider-family-aware is the clean follow-up.
- `taskkill /f /im jcode.exe` kills this agent's own process. Never run it.

## Next

The handover's remaining items are unchanged: the `order-firing-current`
failure, the `sling --no-formula "<text>"` first-word title defect, the
provider `resume_flag` parity gap, and the sex-and-culture bead lock cleanup.

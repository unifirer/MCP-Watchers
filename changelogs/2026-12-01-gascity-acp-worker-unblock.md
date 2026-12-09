# Gas City ACP worker-blocked fix, 2026-12-01

## Symptom

Gas City spawned jcode agents that never executed routed beads.
All four Jcode cities showed agents stuck in `creating` or `start-pending`.
The mayor and every pool worker received nudges but produced zero tool calls.
Beads stayed `open` forever, so no routed work was ever claimed.

## Root causes (three, all required)

### 1. The ACP cwd shim swallowed every agent reply

`C:\Users\yuni\.jcode\acp_cwd_shim.py` forwarded agent stdout with
`shutil.copyfileobj`. That function reads in large blocks and blocks until
a block is full. ACP replies are a few hundred bytes, so they never left the
buffer. Every ACP request appeared to hang.

Evidence: `initialize` timed out at 120s; `session/prompt` timed out at 300s;
`session/new` returned in 0.5s (a fresh session needs no model reply).

Fix: forward per line with a flush after each write.

Result: `initialize` 120s to 0.5s, `session/prompt` 6s to `end_turn`.

### 2. gc could not identify the tier providers as ACP

The three tier providers (`jcode-high`, `jcode-med`, `jcode-low`) set
`command` to `python.exe` (the shim). gc derives the provider family from
`command`, so `python.exe` gave no `jcode` family. gc fell back to terminal
text delivery and wrote raw scrollback text (leading byte `\x15`) into the
agent stdin. The agent answered every write with
`Invalid JSON-RPC request: expected value at line 1 column 1`.

Fix: keep `command` pointing at `jcode.exe` so the family is detected, and
move the ACP transport to the dedicated `acp_command` and `acp_args` fields.
`command` must be an absolute path because `jcode.exe` is not on the WSL PATH.

Result: gc reports `"transport":"acp"`, and no JSON-RPC parse errors appear.

### 3. The supervisor cached the old provider config

The supervisor reads `city.toml` when it starts. Editing providers needs a
supervisor restart. `gc reload` alone leaves sessions in `start-pending`.

Fix: `kill -9 <supervisor pid>` then `gc supervisor start`.

## Files changed

- `C:\Users\yuni\.jcode\acp_cwd_shim.py` - line-buffered passthrough.
  Backup: `acp_cwd_shim.py.bak-copyfileobj-20261201`.
- `city.toml` in all four cities - tier providers use `command = <abs jcode.exe>`
  plus `acp_command` and `acp_args`. Backup: `city.toml.bak-before-acpcmd`.

## Verification

- ACP probe (`temp/acp_long.py`): init 0.5s, prompt 6.0s, `stopReason: end_turn`.
- `gc config explain --provider jcode-med --json` resolves `acp_command`
  and `acp_args` with `provenance` from `providers.jcode-med`.
- gc event shows `"transport":"acp"` for the spawned worker.
- Bead `mcpwcity-7ti` moved from `open` to `in_progress` with no manual claim.

## Config note

`builtin_ancestor` is an output field of `gc config explain`, not an input
key. `base = "builtin:jcode"` fails with "unknown base". `process_names` is
accepted but does not affect ACP transport selection. Use `acp_command`.

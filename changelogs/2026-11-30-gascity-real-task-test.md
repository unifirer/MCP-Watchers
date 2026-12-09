# MCP-Watchers Gas City Real Task Test - 2026-11-30

## Task

Created real task `mcpwcity-pzr` routed to `mayor`, telling the agent to:

- Read `J:/audio/MCP-Watchers/tasks.txt`.
- Inspect the three duplicate folders (`MCP-Watchers-recovered`, `MCP-Watchers-wt`, `MCP-Watchers-wt-fixtests-1907`).
- Merge unique or useful work into the main `J:/audio/MCP-Watchers` repo.
- Remove those folders only after safe merge, without deleting unmerged work.
- Create `REAL_GAS_CITY_TASK_PROOF.txt` with token `OK-MCPW-REAL-20261130` and close the bead.

## Result

Gas City did NOT work correctly. The task is still OPEN after more than four minutes. No proof file was created. No folder merge or cleanup happened.

## Evidence

- `bd show mcpwcity-pzr` shows status OPEN with the full description intact.
- `gc hook mayor` discovers `mcpwcity-pzr` as routed work.
- `gc session list --json` shows `mayor` and one `bd.dog` session as `active`, but `last_active` was hours old (`11:42:53Z` and `13:51:54Z`).
- `gc session nudge mayor ...` queued the nudge with message: "live delivery is unsupported for jcode; the queued dispatcher delivers it". The nudge state file later showed `{}` with no execution.
- Six `jcode.exe acp` adapter processes are alive but all at 0.0% CPU.
- No `REAL_GAS_CITY_TASK_PROOF.txt` in the city root.

## Environment restored during this test

The WSL `docker-desktop` distro had reset again. The following were missing: `bash`, Dolt on PATH. Restored:

- Installed `bash` via `apk add --no-cache bash`.
- Added `/etc/profile.d/dolt-path.sh` with `export PATH=/root/.local/bin:$PATH`. Dolt 2.7.7 binary was still cached at `/root/.local/bin/dolt`.

After restore, `gc status --json` reported `beads_store: NativeDoltStore`, `native_store_eligible: true`, controller `running`, and `health.usable: true`.

Also recreated two malformed tasks (`mcpwcity-4g8`, `mcpwcity-fpo`) that were caused by `gc sling` taking only the first word as title; closed them and their convoys, then created the proper task via `gc sling mayor --stdin`.

## Root cause

Same defect as documented in `2026-11-30-real-task-test-defects.md`: Gas City passes a WSL-style `cwd` to the Windows `jcode.exe acp` binary. Jcode rejects it with `ACP cwd must be absolute`. The adapter processes stay alive but never create an ACP session, so routed work is never claimed or executed.

## Conclusion

Gas City routing and Beads storage work. The claim-and-execute path does not. The city is NOT working correctly until the ACP cwd incompatibility is fixed (pass a Windows-style absolute cwd to `jcode.exe acp`, or run a native Linux jcode ACP binary inside WSL).

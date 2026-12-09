# Handover Brief - Fix Gas City ACP cwd defect - 2026-11-30

## 1. Objective

Make Gas City actually claim and execute routed work in the four Jcode cities.

Acceptance criteria for one city:

1. A bead routed to `mayor` moves from OPEN to IN_PROGRESS to CLOSED without manual help.
2. The agent creates the requested proof file in the city root.
3. No ACP adapter sits idle at 0.0% CPU with an unclaimed bead.

## 2. Current status

Gas City routing and Beads storage work. The claim-and-execute path does not.

Test beads remain OPEN with no proof file:

| City | Bead |
|---|---|
| MCP-updater | mcpu-5a5 |
| MCP-Watchers | mcpwcity-l3z, mcpwcity-pzr |
| xerj-helper | xerjcity-ltl |
| sex-and-culture | snccity-c4l |

## 3. Environment inventory

| Item | Value |
|---|---|
| gc | stock v1.5.1 at `C:\Users\yuni\go\bin\gc.exe` |
| gc launcher | `C:\Users\yuni\go\bin\gc.cmd` runs gc inside WSL |
| bd | recommended v1.3.4 (`7ef2fd05e`) at both PATH locations |
| Agent | `jcode.exe acp`, Windows binary, version 1.0.3 |
| Runtime | WSL distro `docker-desktop` |
| Supervisor | `gc supervisor run` inside WSL, example PID 579576 |
| Dashboard | `http://127.0.0.1:8372/` |
| Cities | MCP-updater, MCP-Watchers, xerj-helper, sex-and-culture |

Key fact: `gc.cmd` runs gc inside WSL. Every agent `work_dir` is therefore a WSL path such as
`/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-Watchers`.

## 4. Root cause (confirmed)

Gas City launches the Windows `jcode.exe acp` and sends `session/new` with the WSL `work_dir` as ACP `cwd`.
Jcode rejects any cwd that is not a Windows absolute path.

Direct protocol evidence:

- `initialize` succeeds.
- `session/new` with `cwd=/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-updater` fails:
  `{"error":{"code":-32602,"message":"ACP cwd must be absolute: /tmp/docker-desktop-root/..."}}`
- `session/new` with `cwd=J:\audio\MCP-updater` succeeds and returns a session object.

Effect: the ACP adapter stays alive but never opens a session. It uses 0.0% CPU. Nudges queue and are never executed.
The mayor pane stays at the startup `init` prompt.

Evidence files from the earlier test: `temp/probe-acp-full-out.txt`, `temp/probe-acp-wincwd-out.txt`, `temp/probe-acp-gc-cwd-out.txt`.

## 5. Fix options

### Option A (recommended): translate cwd to a Windows path before session/new

In the Gas City ACP launch or session creation path, convert the WSL work_dir to its Windows form and send that as ACP `cwd`.

Mapping rule: replace the prefix
`/tmp/docker-desktop-root/run/desktop/mnt/host/<drive>/`
with `<DRIVE>:\`
and replace remaining `/` with `\`.

Example: `/tmp/docker-desktop-root/run/desktop/mnt/host/j/audio/MCP-Watchers`
becomes `J:\audio\MCP-Watchers`.

Keep the agent process and its file operations on the Windows path. The WSL and Windows forms point at the same mount, so file results are identical.

Apply the translation only for providers whose binary is a Windows executable. Keep native Linux providers unchanged.

### Option B: run a native Linux jcode ACP binary inside WSL

Use a Linux build of jcode for ACP sessions. Then the WSL work_dir is already valid.
This removes the path mismatch entirely. It requires a supported Linux jcode build and a provider spec change.

### Option C: launch jcode.exe on the Windows side

Run the entire city or the ACP adapter outside WSL, so Gas City passes Windows paths natively.
Large blast radius. Use only if A and B are not viable.

Recommendation: implement Option A first. It is small and keeps the stock binaries.

## 6. Where to look

1. Find the ACP session creation call that sets `cwd` in the Gas City source.
   - Search the gc source for the ACP `session/new` request and the `cwd` field.
   - Search for the provider spec for `jcode` and the adapter launch command `jcode.exe acp`.
2. Find where `work_dir` is computed for a session.
   - It currently holds the WSL path from the `gc.cmd` launch context.
3. Add a path translator near the ACP request builder.
   - Detect a `jcode.exe` or `.exe` provider command.
   - Convert WSL host-mount paths to Windows drive paths.
   - Leave other paths unchanged.
4. Add a unit test for the translator and an integration test that the ACP `cwd` is a Windows path.

Note: the `gc` source may not be present locally. `where gc` shows only the binary and `gc.cmd`.
Obtain the matching Gas City v1.5.1 source from `gastownhall/gascity` before editing.

## 7. Verification plan

Run from `J:\audio\MCP-Watchers` after the fix:

```
gc status --json
gc session list --json
gc sling mayor --stdin --no-formula < temp\real-task-stdin.txt
bd show <new-bead-id>
```

Expected results:

1. `gc status --json` shows `beads_store: NativeDoltStore`, `native_store_eligible: true`, `health.usable: true`.
2. `gc session list --json` shows a jcode session whose `last_active` advances after routing.
3. One `jcode.exe acp` process shows CPU above 0.0% while it works.
4. The bead status changes from OPEN to CLOSED.
5. `REAL_GAS_CITY_TASK_PROOF.txt` exists with the expected token.

Then repeat the same steps in MCP-updater, xerj-helper, and sex-and-culture.

## 8. Adjacent defects to handle in the same fix window

1. WSL docker-desktop is not durable.
   - After a server reload it lost `bash`, Dolt PATH, `tmux`, `jq`, `git`, and the schema-skew profile.
   - Durable fix: move tooling to a persistent distro, or script a full reinstall on start.
   - Current workaround scripts: `/etc/profile.d/dolt-path.sh` and `/etc/profile.d/bd-schema-skew.sh`.
2. `gc session nudge` has no live delivery for jcode.
   - It queues to `.gc/nudges/state.json` and says the queued dispatcher delivers it.
   - With the ACP session fix, verify the queued dispatcher actually delivers.
3. Model rate limiting.
   - The jcode log shows heavy HTTP 429 fair-share errors for `tencent/hy4-flash:free`.
   - The user requires the default model. Do not change it. Expect slow work under load.
4. Provider parity gap.
   - `gc doctor` reports one provider capability gap. Populate `resume_flag` or `resume_command` in the provider spec.
5. sex-and-culture may need a lock cleanup.
   - It reported `.beads.gate.lock: Incorrect function` and a missing bd schema. Re-init or clear the lock after the ACP fix.
6. `gc sling --no-formula "<text>"` stores only the first word as title and leaves the description empty.
   - Use `gc sling <target> --stdin --no-formula < file` with line 1 as title and line 2 as description.

## 9. Safety and rollback

- Do not delete the three duplicate folders (`MCP-Watchers-recovered`, `MCP-Watchers-wt`, `MCP-Watchers-wt-fixtests-1907`) until their content is merged.
  - `MCP-Watchers-recovered` is a valid repo on branch `recovered-20260918-2316074f77f`.
  - `MCP-Watchers-wt` is not a git repo.
  - `MCP-Watchers-wt-fixtests-1907` has a broken worktree gitdir link.
- Keep stock binaries. Back up any patched binary before replacing.
- Keep `BD_IGNORE_SCHEMA_SKEW=1` while the store is v74 and the binary reads v66.

## 10. Reference documents

- `J:\audio\MCP-updater\changelogs\2026-11-30-stock-gc-recommended-bd.md`
- `J:\audio\MCP-updater\changelogs\2026-11-30-real-task-test-defects.md`
- `J:\audio\MCP-Watchers\changelogs\2026-11-30-gascity-real-task-test.md`

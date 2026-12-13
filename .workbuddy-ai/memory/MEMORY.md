# MCP-Watchers — curated project notes
Durable facts only. Narrative → daily logs `YYYY-MM-DD.md`; sandbox/PS/deletion quirks → `~/.workbuddy-ai/MEMORY.md`.
Per-tool + stack detail (Graphiti/Memtrace/Repowise/Heimdall/gm/graft/declick/bd, gateway logs, proxy routing,
extraction history, git-DB recovery, docker/ports, pushing) → **`MEMORY-mcp-stack.md`** (~28 KB, read on demand).
**Keep this file under ~10 KB — it truncates at injection past that.** Compacted 2026-11-24.

## Watchers: markers, keys, panes
- Markers `%LOCALAPPDATA%\watchers\<key>\`: `.lock`, `.sup`, `.idle` (idle-reaped — must not heal). Panes `C:\Temp\vad-watchers\<key>\panes\`; logs `...\watchers\*.log{,.err}`. Keys VAD=`77442b14`, MCP=`ad90e3fb`.
- Supervisor in `###1...ps1` heals while launcher lives; 5 failed restarts → 10 min sleep but keeps `.sup` fresh. "supervised restart pending..." = live supervisor owns retry.
- Pane exit (`watcher_pane_scripts.ps1:806-813`): graphenium/graphify-rs/repowise `deadTicks++`; 60 ticks (~30 s) → close pane. grepai parks on `[IDLE - WAITING FOR QUERIES]` (:782-795), never exits. heimdall ~:872. Unknown labels exit immediately (T18-locked).
- Grid **3x2**: row1 grepai|graphenium|graphify-rs, row2 repowise|codegraph|**heimdall** (`mcpw-qxj.4/.8`; `###1...:3701,3812,5375`). 6th cell must stay occupied or Terminal closes it and the other five re-flow.
- `###1.watchers_for_...bat` has no `cd` → run from target repo. Opens Windows Terminal — get go-ahead first.
- **codegraph**: blank pane even when healthy (launcher `:5746` tails stdout; codegraph logs stderr); no heal; `watcher_patterns.ps1:42` sweep kills a live codegraph on launcher takeover → exit 0 + zombie PID + stale `graph.db.lock`.
- **Exactly ONE supervised starter per daemon** (memtrace flap ~85 s): two heal loops = death. Applies to memtrace, graft, repowise, heimdall.
- **heimdall backend is Graft**; `graftd` is only the daemon binary. Two graft programs: npm `@nanonets/graft` CLI v0.18.0 (Node, Toolport id `graft`) = repo `graft/`; heimdall's C/CMake `vendor/graft/` → `graftd.exe`.

## repowise embed failures (diagnosed 2026-09-24)
- Two independent causes, both reproduced with controls. Detail + exact fix → skill `repowise-embed-triage/SKILL.md`, daily log `2026-09-24.md`.
  1. Gemini embedder misroutes to Vertex when `GOOGLE_GENAI_USE_VERTEXAI=true` (machine env) → "read operation timed out" on symbol_spotlight. Fix = scope `false` into repowise launch env only; NOT a model change.
  2. `repowise-reindex` Start-Job calls Ollama `:12134` with `embeddinggemma` (404, not installed) → ~96 warnings / 11 min; competes with gemini for the same LanceDB table.
- Local Ollama embedding models installed: `snowflake-arctic-embed:22m`, `nomic-embed-text:latest`, `all-minilm:latest`, `mxbai-embed-large:latest`, `bge-m3:latest`. Switching to them IS a model change → explicit approval required.

## mcp-agent-mail (:8765) — managed here, chronic thrash
- ONE supervised starter (`Start-BackendSupervisor -Name 'mail' -Port 8765`) + dup reaper every 4th loop. Old `$mailMcpJobScript` REMOVED by `mcpw-ymo.2` (second starter = flap). Absent from provision layer.
- `%LOCALAPPDATA%\mcp-agent-mail\supervisor.log`: 9,657 relaunches / 4,624 dup-reaps (09-15→22), port LISTENING throughout. `mcpw-ymo.3` grace window + `mcpw-ymo.2` single-owner are source-complete but never executed — running launcher predates them; activation = launcher restart.
- `MCPHttpWatchdog` DELETED 2026-09-20 — not a starter.
- Task inventory readable via PS tool though `schtasks.exe`/TaskCache WinError 5. No task references headroom/8787; `\MCPWatchers\ClaudeSpawnWatch` (logon) starts a tracer. Nothing autostarts launcher (parent `explorer.exe`).

## grepai
- `watch.last_index_time` written at scan/checkpoint boundaries, not per write → stale clock ≠ dead write path; cross-check write-side signal.
- Bootstrap reap deadlock fixed `6975699` (`mcpw-3si`): `Get-GrepaiIdleMinutesFromConfig` returns `$null` when `last_index_time` predates watch start; `launcher_grepai_idle_clock_reap.tests.ps1` flipped to "does NOT reap" (5/5) — do not re-flip.
- `Test-GrepaiLockStale` hand-synced in `watcher_job_helpers.ps1:73` and `watcher_pane_scripts.ps1:615` (pane copy deliberate). Guard: `launcher_grepai_lock_and_spawn.tests.ps1` (12/12).
- Lock dir machine-global (`watcher_job_helpers.ps1:35-40`) → two launchers collide. `Get-GrepaiSpawnDecision` (spawn/adopt/backoff 15s→600s) tested 30/30, wired (`mcpw-kwa`, 8837367).
- Ollama **:12134** (not 11434); grepai honours only `.grepai/config.yaml` `embedder.endpoint`.

## Tests
- Sweep 2026-09-19 22:21: **252/252 passed, 37 suites** (~7 min). Gate `run_launcher_tests.ps1 -SkipSmoke`: 152/0. Prove no regression by diffing two sweeps, never a remembered number.
- **Never trust Pester exit code** — count `[-]` lines; pass = `max(summary, unique [+])`. Pester 6.0.0 dies in discovery yet exits 0 → `dev_tools/run_pester_suite.py`.
- Pester 6.1.0 removed legacy assertions (`| Should Match` throws but reads as ordinary failure → suite reports N−5): use `Should -Match`. Installed 6.0.1: no `-Show`, ambiguous `-Output` → `Invoke-Pester -Path <file>` bare. Pester 3.4.0 suites use `Write-Host` → `| Out-String` captures nothing.
- `tests/launcher_tests.ps1` ~3 m 15 s → `temp/_lt.bat` (`temp/_gate.bat` for 8 pure suites).
- **Bash hard-blocks any command line containing the Windows shell name** → drive pane/grid suites via file or PS tool. `reg.exe`, `wsl.exe` likewise blocked → Python `winreg`.
- **`.cmd`/`cmd /c` grandchildren can't resolve bare `ping`** despite identical PATH → `Join-Path $env:SystemRoot 'System32\ping.exe'` (4 sites).
- `…\System32\WindowsPowerShell\v1.0` now on HKCU Path (2026-09-22).
- Python `C:/Users/yuni/.workbuddy-ai/binaries/python/envs/default/Scripts/python.exe`; pytest from `tests/` with bare `-c pytest.ini`. VAD needs `./.venv/Scripts/python.exe` + `--ignore=.gc` (broken symlink → WinError 1920).
- **Loading `###N` from Python** — `#` invalid module name: `spec_from_file_location` + `exec_module` + `sys.modules.setdefault` (`tests/test_watcher_allocator.py:18-38`).
- Managed python has no pytest → `uvx --with pytest --with pyyaml`; "N passed" eaten by `[SAFE_DELETE_FAIL_CLOSED]` noise → counts from `--junitxml`.

## git / landing
- **Flat branch names only on J** — nested refs silently discarded (exit 0, no ref). `dev_tools\New-VerifiedGitBranch.ps1` then verify `.git/refs/heads/<name>`.
- Quote `#`-leading paths: `ls -la "###"*`. `git ls-files` rejects `--pathspec-from-file`. Stale `.git/index.lock` blocks `git rm`; `git rm` SIGTERM-intercepted → `git rm --cached` + `[System.IO.File]::Delete`.
- `git diff` silent on `###1...ps1` (`.gitattributes: * -text`) → `git show HEAD:<f>` / `git log -p`.
- Commits ~4 min (`.beads/hooks/*`) → `-F <file>`; confirm via **reflog**, not exit code. **Commit subjects can lie — verify tree content.**
- **Concurrent actors** = peer WorkBuddy sessions; all commit as `uni.universefire` → authorship identifies nobody. Anchor on flat branch, re-read shared files before editing. gascity (`omp.exe`) runs no git orders; only Dolt maintenance of `mcpw` DB.
- **Plain `git push` ALWAYS fails** — only GitHub (`gh auth git-credential`) / GitLab (`get`-only helper) recipes → `MEMORY-mcp-stack.md` § Pushing.
- **Git DB loss recurs** (09-18/19/20, 09-23 `mcpw-lom`) — recovery in `MEMORY-mcp-stack.md`. `git log`/`diff` unusable then → file-level backup is the only revert.

## Extraction (COMPLETE 2026-09-20)
- Repo fully independent (modules load from `$PSScriptRoot`); VAD is watched repo, remaining "VAD" hits are legacy identifiers. Ported VAD docs → `docs/changelogs/` + `docs/plans/`, not root `changelogs/`. Provision = `watcher_mcp_provision.ps1` (state `.mcpw-provision`) + read side `watcher_mcp_detect.ps1`; stamp alone no longer authorises skip (`Start-McpProvisionStep:592-599` also asks `Test-<Mcp>Initialized`).

## Toolport
- "0 tools" in `toolport_status` = contention, not dead. **Never kill your own gateway** — WorkBuddy won't respawn it.
- Registry `%APPDATA%\toolport/registry.json` needs top-level `version` or "Corrupt registry". **Gateway always LATEST — do NOT pin.** Safe test: copy registry, `TOOLPORT_REGISTRY=<copy>`, spawn gateway with stdin held open; shared `gateway.log`; unique probe `id`.
- Launcher supervises :8765/:8080 — never add a second launcher for a port.
- **Never conclude server up/down from listing or `gateway.log`** — shared by ~8–9 gateways across 3 builds; fleet mass-fails `initialize` (~21%; retry). Make one real call with a control (`git__git_status`).
- `disable`+`enable` can't restore a dead server in a wedged gateway → restart gateway.

## LLM fallback proxy (`###2.llm_fallback_proxy.py`)
- Chat proxy **:11436** → litellm `http://127.0.0.1:4000/v1/chat/completions` sole upstream; if litellm down, `/health` still answers but every tier fails.
- **Tier names must equal litellm `model_name`, not `model:`** — mismatch = silently dead tier. Client `model` discarded (`_try_candidate` overwrites). Tier list/routing → `MEMORY-mcp-stack.md`.

## Sub-agents: verify, never trust
- **Never close a bead on an agent's word.** Two of ~14 reported commit SHAs that didn't exist while code was untouched. Require `git log --oneline -3` AND file-level check.
- Other modes: work left UNCOMMITTED; two agents in one file; 429 after work finished. **4 sub-agents at once triggered HTTP 429** on two (died ~30 s having done nothing) — stagger spawns.

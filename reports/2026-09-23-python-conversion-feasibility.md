# Can the launcher be converted to Python? — feasibility report

Date: 2026-09-23
Subject: `###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1`
plus `Modules\watcher_*.ps1`.

Assumption, stated up front: "this program" is read as **the launcher** — the
PowerShell entry point and its module set. The other non-Python files in the
repo are out of scope and noted at the end.

## Verdict

**Yes, technically feasible. No missing capability on this machine.** Every
Windows primitive the launcher depends on has a first-class Python equivalent,
and I verified the three that actually gate the decision (single-instance lock,
exclusive lock file with share-read, kill-on-close job object) by running them,
not by reading docs.

The blocker is not capability. It is **volume and accumulated edge-case
knowledge**: ~6,600 lines of shipped code plus ~10,700 lines of Pester tests,
where a large fraction of the code exists to defend specific past failures
(`mcpw-*` issues). That is a port with real regression risk, not a rewrite with
upside.

## Size of the job

| Item | Lines (total) | Lines (code, excl. comments/blank) |
|---|---|---|
| `###1.watchers_...ps1` | 5,845 | 3,550 |
| `Modules\*.ps1` (9 files) | 4,720 | 3,078 |
| `###2.launch_watcher_for_grepai.ps1` | 426 | ~300 |
| `###jcode-cwd.ps1` | 143 | ~100 |
| **Shipped code** | **~11,100** | **~7,000** |
| `tests\*.tests.ps1` — 48 suites | 10,746 | 83 `Describe` / 402 `It` / 1,198 `Should` |
| `tests\launcher_tests.ps1` — not Pester | 1,999 | 0 `Describe` / 0 `It` / 0 `Should` |
| `tests\*.py` — 25 pytest files | 3,840 | — |

The entry file is **36% comment** (2,127 of 5,845 lines). Those comments are the
only record of ~30 bug fixes. A port that drops them re-opens every bug they
describe.

## Capability mapping

| PowerShell construct (where) | Python equivalent | Library | Status on this box |
|---|---|---|---|
| Named mutex `Global\...` (`Acquire-LauncherLock`) | `win32event.CreateMutex` / `WaitForSingleObject` | pywin32 | **verified** |
| Exclusive `FileStream` + `FileShare.Read` (the *authoritative* gate) | `win32file.CreateFile(..., GENERIC_WRITE, FILE_SHARE_READ, ...)` | pywin32 | **verified** (2nd writer refused, reader allowed — same semantics) |
| `Add-Type` C# P/Invoke job object `KILL_ON_JOB_CLOSE` (`watcher_job_helpers.ps1:844-931`) | `win32job.CreateJobObject` + `SetInformationJobObject` | pywin32 `win32job` | **verified** — child died on job-handle close |
| `Get-CimInstance Win32_Process` — process tree + command lines (teardown, pane scripts, detect) | `psutil.Process.children(recursive=True)`, `.ppid()`, `.cmdline()` | psutil | **verified** (7.2.2 on 3.14) |
| `Stop-Process -Force` / tree kill | `psutil.Process.kill()` + recursive children | psutil | available |
| `Start-ThreadJob` / `Start-Job` runspaces (grepai supervisor, gm semantic build) | `threading` / `concurrent.futures` | stdlib | available |
| `FileSystemWatcher` (gm semantic rebuild) | `watchdog` observers | watchdog | installed |
| `wt.exe` grid via `Start-Process -ArgumentList` | `subprocess.run([...])` — **list args, no quoting collapse** | stdlib | available |
| `wshell.Popup` (WScript.Shell COM) | `win32com.client.Dispatch("WScript.Shell").Popup` or `ctypes` `MessageBoxW` | pywin32 | available |
| `Read-Host` pause on double-click | `input()` | stdlib | available |
| `ConvertTo-Json` / `ConvertFrom-Json` (state, lock file) | `json` | stdlib | available |
| `Test-NetConnection` / `ping.exe` port probes | `socket.create_connection` / `requests` | stdlib / requests | available |

No scheduled-task, registry, event-log, WMI-write, or remoting usage exists in
shipped code — the only hits are in `temp\` scratch scripts.

## What gets genuinely better

1. **Argument passing.** `watcher_pane_scripts.ps1` and the wt grid step builder
   fight PowerShell argument collapsing — the comment at
   `###1...:5541` says so explicitly ("PowerShell's `& wt` form collapses the
   …"). `subprocess` with a list removes the whole class. Two existing test
   files (`launcher_worktree_quoting`, `launcher_native_operand_guard`) exist
   only to defend against it.
2. **Startup cost.** `python.exe` starts far faster than `pwsh.exe`; six panes
   plus a launcher is a visible difference.
3. **JSON and HTTP.** State files and port watchdogs get simpler.
4. **Teardown precision.** Sweeps currently key on process *name*
   (`powershell.exe`, `grepai.exe`). A Python port runs panes as `python.exe`,
   so name-keyed sweeps get re-scoped — an opportunity, but also a hazard if
   ported carelessly (see below).

## What is actually risky

1. **The lock semantics.** The file lock is authoritative *because* the .NET
   `Mutex` ctor has a documented double-winner race (comment at
   `###1...:130-142`). Python has no such race to reproduce, but the port must
   keep file-first, mutex-under-file ordering. Getting it backwards silently
   reintroduces `mcpw-ybs`-class double-launch.
2. **`AbandonedMutexException` does not exist in pywin32.** The PowerShell code
   catches it at `###1...:283`. `win32event.WaitForSingleObject` returns
   **128 (WAIT_ABANDONED)** instead — reproduced, see *Corrections* below.
   One-line fix: `held = rc in (WAIT_OBJECT_0, WAIT_ABANDONED)`.
   *Correction (2026-09-23):* the consequence is **not** a deadlock. The wait
   returns 128 immediately and the naive `rc == 0` check makes
   `Stop-PriorLauncherInstances` return early at `###1...:285` — the takeover
   and its PID-scoped `Stop-AllWatchers` orphan reap are **silently skipped**,
   and because WAIT_ABANDONED still grants ownership, that ownership is then
   leaked, so every *subsequent* launch repeats the skip. Stealthy orphan leak,
   not a hang.
3. **Shell-host-name-keyed sweeps.** Five shipping sites key on
   `powershell.exe`/`pwsh.exe`. *Correction (2026-09-23):* this is **less**
   dangerous than first assessed — every kill at `watcher_teardown.ps1:162,178`
   is gated on `$ourPids.ContainsKey(...)`, and `###1...:5391` is gated on
   `Test-WatcherPaneTailerIsOurs`. Those gates are name-independent, so the
   port failure mode is a **silent no-op that misses cleanup**, not killing
   unrelated processes. The one genuinely hazardous consequence is
   `###1...:5391` no-op'ing the pre-grid reset, which reintroduces the
   "unequal quarters" layout bug (`mcpw-ybs`). Full inventory and fix in
   *Corrections* below.
4. **Pane scripts stay PowerShell unless ported too.** wt spawns
   `powershell -NoProfile -File <tail script>` per pane
   (`###1...:5605-5632`); those scripts are generated by
   `watcher_pane_scripts.ps1` (567 code lines). Either keep them as generated
   PS, or port them and change the wt command. Half-porting leaves a hybrid that
   is harder to reason about than either pure form.
5. **Tests are the real cost — but they are more portable than first assessed.**
   48 `*.tests.ps1` suites (11,654 lines across 53 `.ps1`, incl. one 2,000-line
   non-Pester harness): 83 `Describe`, 402 `It`, 1,198 `Should`.
   *Correction (2026-09-23):* they do **not** depend on Pester internals —
   `Mock` appears **0** times and dot-sourcing only **2** times. The dominant
   binding is *source-text extraction*: 38 `Get-Content -Raw` + 31
   `Invoke-Expression` slice a block out of the launcher by string anchor and
   execute it. That technique ports to pytest directly (read the `.py`, slice by
   anchor, exec) — and for ported modules it can be replaced by a real import,
   which is strictly better. Full breakdown in *Corrections*.
6. **Interpreter pinning.** `python` on PATH in a bare shell here resolves to
   the WorkBuddy sandboxed 3.13.14, which has **no** psutil, pywin32, or pytest.
   The port must pin an interpreter (`py -3.14`, or a `uv` script with
   `/// script` metadata), not rely on bare `python`.

## Environment proven (not assumed)

- `C:\Python314\python.exe` (3.14.0): psutil 7.2.2, pywin32 (win32api,
  win32event, win32process, win32file, win32job, win32com.client), pytest 9.0.1,
  requests 2.33.0, PyYAML 6.0.3, watchdog, rich, typer, click, litellm, fastapi.
- `C:\Users\yuni\AppData\Local\Programs\Python\Python310\python.exe` (3.10.6):
  psutil 5.9.6, pywin32, watchdog, rich — **no pytest**.
- `py` launcher: 3.14 / 3.13 / 3.12 / 3.10. `uv` 0.11.17 present.

Runtime probe results (3.14):

```
mutex create ok | WaitForSingleObject -> 0   (0=owned, 128=ABANDONED, 258=timeout)
lock file: reader OK (b'{"Pid":58784}'), second WRITER refused -> exclusive gate
job object KILL_ON_JOB_CLOSE set: True
child alive after job close: False   <- kill-on-close works
psutil children(recursive) + cmdline: work
```

## Corrections and resolutions (2026-09-23, second pass)

Three items from the first pass were re-examined against source and by running
code. Two were overstated.

### 1. WAIT_ABANDONED — real, one-line fix, wrong severity

Reproduced in a venv (see *Venv* below). A child takes the mutex and is
`TerminateProcess`-killed; a second handle exists, so the kernel object
survives:

```
owner: wait -> 0                      (child owns it)
us: WaitForSingleObject -> 128        (WAIT_ABANDONED)
  naive  rc == 0         -> held: False
  fixed  rc in (0, 128)  -> held: True
```

`win32event.WAIT_ABANDONED` exists and equals 128. Fix:

```python
rc = win32event.WaitForSingleObject(h, 15000)
held = rc in (win32event.WAIT_OBJECT_0, win32event.WAIT_ABANDONED)
```

Note the reproduction caveat: if **no** second handle exists, the mutex object
is destroyed when the owner dies and the next `CreateMutex` reports
`GetLastError() == 0` (created fresh) with wait result 0 — no abandonment is
observable. 128 only appears in the real two-launcher race, which is exactly
the case `###1...:283` exists to handle.

### 2. Shell-host name sites — full inventory, and the gates are already there

Every shipping site (excluding `temp/` and `tests/`):

| Site | What it matches | Kill gate | Port effect |
|---|---|---|---|
| `Modules/watcher_patterns.ps1:44-47` | `pwsh.exe`/`powershell.exe` + `vad-grepai-sup`, `panes\tail_`, `graphify-watch-wrapper` | table entry | **single source of truth** — re-key here |
| `Modules/watcher_teardown.ps1:162` | `Name='powershell.exe'` + `graphify-watch-wrapper` | `$ourPids.ContainsKey` | duplicate of table:47; misses on port |
| `Modules/watcher_pane_scripts.ps1:218` | `Name='powershell.exe'` + `graphify-watch-wrapper` + `WatchMode` | none — liveness probe | returns `$false` → auto-heal spawns a **duplicate** wrapper |
| `###1...:4180` | `powershell.exe`/`pwsh.exe` + `memtrace.ps1`, parent gone | parent-gone + shim | legacy cleanup; already dead for current builds |
| `###1...:5391` | `Name='powershell.exe'` + `panes\tail_` | `Test-WatcherPaneTailerIsOurs` | no-op → **reintroduces the `mcpw-ybs` grid bug** |

The gates (`$ourPids`, workspace attribution) are name-independent, so the
failure direction is *missed cleanup and false "not alive" readings*, not wrongful
kills. Fix: one exported variable — e.g. `$script:WatcherPaneHostName`, default
`powershell.exe`, set by the launcher from the same constant that builds the
pane command — consumed by all five sites, plus the three table assertions in
`tests/watcher_patterns.tests.ps1:19,26,120` and ~10 sites in
`tests/launcher_tests.ps1`.

**Resolved (2026-09-23):** the earlier "not yet assessed" observation is closed —
**not a defect.** `watcher_teardown.ps1:174-187` does iterate
`WatcherSweepPatterns` without the `if ($entry.Persistent) { continue }` guard
that `###1...:361` applies, but the exclusion is enforced *structurally* one
layer up. `###1...:5852-5857` states it outright:

> claude-mcp-server / mail / graphiti-embed are **intentionally persistent
> singletons** ... and are **excluded from RootPids by design**.

Since `RootPids = @($global:WatcherChildren)` (`###1...:5862`) and persistent
backends are never added to it, they can never enter `$ourPids`, so the
`ourPids.ContainsKey` gate rejects them before any pattern is consulted. The
flag and the PID-scope exclusion are **redundant defences**, and today only the
PID-scope one is load-bearing.

**Port consequence — this is the real risk, not a bug:** a port that carries
`Persistent` forward as "just a table field" and simultaneously widens the PID
scope (e.g. adopting all descendants of the launcher process rather than only
`Start-WatcherDetached` children) would start killing machine-wide singletons —
`:8765` mail and `:8003` embed are shared with sibling checkouts
(`###1...:513` records exactly that failure mode being observed on 2026-09-18).
Carry **both** defences, or carry the PID-scope one deliberately and delete the
flag. Do not carry the flag alone and assume it is tested — it is not:
`tests/backend_sweep_safety.tests.ps1` covers token-scoping and decoys only,
and never asserts `Persistent` behaviour.

### 3. Venv — solves the interpreter problem only

A venv resolves item 6 (interpreter pinning). It does **not** resolve items 2
or 3, which are logic, not environment.

Verified end-to-end on `J:\audio\MCP-Watchers\temp\_portvenv`:

```
C:/Python314/python.exe -m venv _portvenv
uv pip install --python ./_portvenv/Scripts/python.exe psutil pywin32 pytest
  + psutil==7.2.2  + pywin32==312  + pytest==9.1.1
exe: ...\_portvenv\Scripts\python.exe
2nd WRITER refused -> exclusive gate OK
child alive after job close: False   <- KILL_ON_JOB_CLOSE OK
```

`pywin32` 312 imports `win32event`/`win32file`/`win32job`/`win32api` from a
venv with **no** `pywin32_postinstall` step. That step used to be mandatory for
venvs; it is not needed here.

One genuine upside: a **per-workspace** venv puts a workspace-unique path in
every pane host's command line, which turns the heuristic
`Test-WatchersProcessAttribution` into an exact match — it retires the
`mcpw-ybs` cross-workspace attribution problem rather than merely surviving it.

### 4. Can the tests be converted? Yes — and they are more portable than first assessed

Measured over all 53 `.ps1` in `tests/` (11,654 lines):

| Signal | Count | Reading |
|---|---|---|
| `Import-Module Pester` | 34 files | 32 pin `-RequiredVersion 3.4.0` |
| `Mock` | **0** | no Pester-mocking dependency to translate |
| dot-source of a module | **2** | suites do **not** load PowerShell internals |
| `Get-Content ... -Raw` / `Invoke-Expression` | 38 / 31 | **source-text extraction is the dominant binding** |
| `Should Be` / `Should -Be` | 204 / 164 | already mid-migration Pester 3 → 5 |
| `Get-CimInstance` / `Start-Process`+`Start-Job` / `wt` | 74 / 60 / 69 | live-Windows behaviour |
| `Invoke-CimMethod` / `Terminate` | 17 / 16 | the suite **kills real processes** |
| `Describe` / `It` / `Should` | 83 / 402 / 1,198 | assertion volume |

*Correction:* the earlier "tests PowerShell internals — dot-sourced modules,
function-level unit tests, `Mock`" was **wrong on all three counts**. What they
actually do (`launcher_lock_keying.tests.ps1:19-21`): *"The keying lines are
EXTRACTED from the launcher source and executed, so the assertions run against
the real code rather than a hand-copy."*

That yields three classes with different costs:

- **A. Anchored-extraction suites** (dominant, ~30 of 48). Read the launcher as
  text, slice a block by string anchor, `Invoke-Expression`, assert. The
  *technique* ports to pytest unchanged; only the anchors and assertions are
  re-pointed. For a module already ported, pytest can import the real module
  instead of exec'ing extracted text — **strictly better than the current
  design**, which breaks silently if an anchor string drifts.
- **B. Live-Windows suites** (74 CIM / 60 spawn / 69 `wt`). These test observed
  Windows behaviour, which is language-independent. They need no conversion for
  the parts that stay PowerShell, and the same re-keying as gotcha #2 for the
  parts that don't. Hazard: `launcher_tests.ps1:485,780` and
  `launcher_grid_reset_attribution.tests.ps1` terminate real `powershell.exe`
  tailers by name — the port hazard lives *inside the safety net*.
- **C. `launcher_tests.ps1`** — 1,999 lines, **not Pester** (0 `Describe` /
  0 `It` / 0 `Should`), 35 CIM + 35 process + 38 `wt` + 17 `Start-Process`.
  A live integration harness, 17% of test LOC, and the single largest item.

So the honest revision: the tests are a **mechanical-to-moderate** conversion,
not the blocker I implied. The case against big-bang therefore rests on
something else — the 1,198 assertions are the only record of ~30 `mcpw-*`
regressions, and a big-bang silences all of them at once for its whole duration,
with no green suite on either side. Port module-by-module and convert each
module's suite with it; the ported suite becomes that module's acceptance test.

## Recommendation

Do not do a big-bang rewrite. If the goal is Python, do it in this order, with
PowerShell remaining runnable at every step:

1. **Port the leaf modules first** — `watcher_log_tail` (48 code lines),
   `watcher_patterns` (28), `watcher_workspace` (95). No Windows coupling,
   highest test coverage per line.
2. **Port `watcher_mcp_detect` / `watcher_mcp_provision`** (1,369 code lines).
   Pure subprocess + JSON + file probes — the cleanest big win.
3. **Port `watcher_teardown` + `watcher_job_helpers`** (855 code lines) with the
   process-name re-keying done deliberately, and add regression tests for the
   "don't kill unrelated powershell.exe" case before changing anything.
4. **Leave the pane tailer scripts and the wt grid builder in PowerShell** unless
   there is a concrete reason to move them. They are thin, they are already
   correct, and their host process identity is baked into teardown.
5. Keep the `.bat` double-click entry; change only what it launches.

Steps 1–3 are ~2,300 code lines and cover the parts where Python is genuinely
better. Steps 4–5 avoid the parts where the port buys nothing.

Each step converts **that module's suite with it** (per §Corrections 4): port
`watcher_patterns`, `watcher_workspace`, `watcher_log_tail` → port their anchored
suites to pytest, importing the real modules instead of exec'ing extracted
source. Leave the live-Windows suites (class B) alone until the host identity
actually changes, then re-key them in the same commit as the host constant.
Convert `launcher_tests.ps1` last — it is a 2,000-line live harness, not a unit
suite, and it will follow whatever the launcher becomes.

Steps 1–3 touch ~2,300 code lines and roughly 10 of the 48 suites; the other 38
stay green against the PowerShell that is still running.

## Out of scope, for completeness

- `###2.llm_fallback_proxy.py` — already Python (591 lines). Nothing to do.
- `gen-wrappers.js` / `run-wrappers.js` / `run-wrappers2.js` /
  `verify-adapters.js` — 77 lines total, throwaway declick/JSON shims pointing
  at `J:\temp`. Not worth converting; they are scratch tooling.

## Doc drift found

*Correction (2026-09-23):* the first pass reported `README.md:55` as saying
"25 Pester suites, 17 Python tests". That is **not what the file says** — it
reads "48 Pester suites, 26 pytest files". Either the file changed between
passes or the first reading was wrong; the first-pass figure should not be
relied on.

**`README.md:55` is correct and was not changed.** It reads "48 Pester suites,
26 pytest files". Verified against the tree: **48** `*.tests.ps1` suites
(53 `.ps1` files total in `tests\`) and **26** `test_*.py` files — the 26th is
`tests\__regression__\test_launcher-regression.py`, which a non-recursive
`ls *.py` misses.

*Disclosure:* on this pass I first "corrected" that line 26 → 25 on the strength
of a non-recursive `ls`. That was wrong; I reverted it. `README.md` is back to
its prior content, net change nil. Count test files with `find`, not `ls`.

Separately: `README.md:177` labels the Pester gate "canonical, no pytest
needed" while `:189` documents the pytest invocation. With 48 Pester suites and
26 pytest files both live, "canonical" may be misleading about which gate is
authoritative. Not changed — flagging only.

The companion figure in `docs/guides/pytest-environment.md:248` was already
re-dated in an earlier pass and now reads "**48 Pester suites** (and 26 pytest
files)", consistent with `README.md:55`. Verified, no action needed.

One caveat for any "keep the suite green" plan: that same doc records the
baseline as *234 passed, 2 failed*, with both failures being the `mcpw-lqy`
teardown suites, "red by design pending a decision". So 2 of 48 suites are
currently expected-red — a port's acceptance criterion should be "no new red",
not "all green".

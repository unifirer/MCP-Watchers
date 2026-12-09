# grepai pane: 154 "context canceled" index failures — teardown noise, and a stale pane log

Date: 2026-09-24
Trigger: grepai pane output pasted by the operator, stamped `2026/09/20 21:24:03`:

```
[grepai] 2026/09/20 21:24:03.810813 Failed to index tests\test_teardown_grepai_pid_scoped.py:
  failed to delete existing chunks: failed to delete points:
  Delete() failed: J__audio_MCP-Watchers: rpc error: code = Canceled desc = context canceled
... (154 lines, all identical except the path)
```

Two findings. The first explains the text; the second explains why it was on screen at all.

---

## Finding 1 — the errors are a graceful shutdown, not a backend fault

Source: `C:\Users\yuni\AppData\Local\grepai\logs\grepai-worktree-0882dce4c425.log`
(172 lines, size 40,714, last write `2026-09-20 21:24:03.810813`).

The decisive line is 17, three lines above the first failure:

```
17  [grepai-watch] 2026/09/20 21:24:03.792515 Stop file detected, shutting down...
18  [grepai-watch] 2026/09/20 21:24:03.801771 Failed to index .repowise\knowledge-graph.json: failed to embed chunks: failed to embed text 65: failed to send request to Ollama: Post "http://127.0.0.1:12134/api/embeddings": context canceled
19  [grepai-watch] 2026/09/20 21:24:03.801771 Failed to index .repowise\lancedb\...\latest_version_hint.json: ... Delete() failed: ... code = Canceled
...
171 [grepai-watch] 2026/09/20 21:24:03.810813 Failed to index verify-adapters.js: ... code = Canceled
```

Timeline:

| time | event |
|---|---|
| 21:22:45.846258 | watcher started (1st time that evening) |
| 21:23:35.070752 | watcher started (2nd time — the known double-starter pattern) |
| 21:23:37.508728 | `Performing initial scan...` |
| 21:23:42.859729 | `Reused 2 cached embeddings for .mcp.json` (last good line) |
| **21:24:03.792515** | **`Stop file detected, shutting down...`** |
| 21:24:03.801771 / .810813 | all 154 failures — **9 ms and 18 ms later** |

Mechanism: the PID-scoped teardown (`grepai watch --stop` → a `grepai-stop-<pid>` marker in
`%LOCALAPPDATA%\grepai\logs`, VAD-49om) landed 26 s into a 236-file initial scan. grepai cancels
its root context on shutdown; every in-flight operation is aborted and logged per file. Both
failing transports are explained by that one cancellation:

- `Post ".../api/embeddings": context canceled` — the Ollama embed request in flight
- `Delete() failed: ... code = Canceled` — the Qdrant gRPC delete for the file's existing chunks

No component failed. Nothing was corrupted: the pass aborted, and the next scan redoes
delete-then-insert per file. Current state confirms it:

- Qdrant `:16334`, Ollama `:12134`, LLM proxy `:11436` — all listening
- today's run (`grepai.exe watch`, PID 83356, started 2026-09-24 08:17:57) completed cleanly:
  `Initial scan complete: 236 files indexed, 1823 chunks created, 0 files removed, 0 skipped (took 3m36.825s)`

Conclusion: grepai logs shutdown-aborted work as per-file failures. It is log noise on the
teardown path, upstream behaviour, nothing to repair here.

---

## Finding 2 — the pane was tailing a four-day-old file (fixed)

The pasted lines are not live. The generated tailer
`C:\Temp\vad-watchers\ad90e3fb\panes\tail_grepai.ps1` (created 2026-09-24 08:18:57, running as
PID 45876) hardcodes:

```powershell
$log = 'C:\Users\yuni\AppData\Local\grepai\logs\grepai-worktree-0882dce4c425.log'
```

— the file from 2026-09-20 21:24:03. The live watcher writes elsewhere:
`C:\Temp\vad-watchers\ad90e3fb\watchers\grepai-launch.log` (mtime 2026-09-24 11:41, healthy).

Why the wrong path was chosen — launcher pane-log resolution
(`###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1`):

```powershell
$lf = Get-ChildItem -Path $grepaiLogsDir -Filter 'grepai-worktree-*.log' -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTime -Descending | Select-Object -First 1
if ($lf) { $logFile = $lf.FullName }        # ~line 1611, and again ~line 5709
```

**No freshness gate.** And the launcher spawns grepai in FOREGROUND (`grepai.exe watch`, stdout
redirected to `grepai-launch.log`, ~line 1512); a foreground watcher writes **no worktree log at
all** — only a `--background` daemon does (the launcher's own comment at ~1031 says so). So the
glob can only ever return dead history on this machine, and the pane opened on it. A stale log is
worse than an empty one: it makes a healthy watcher look broken and sends the operator after a
failure that is four days old. The code already records this bug class twice
("orphaned-tailer root cause, 2026-08-20"; "leaving grepai down while its pane tailed a stale log").

### Fix

1. `Modules/watcher_job_helpers.ps1` — new `Resolve-GrepaiPaneLog`:
   - a **fresh** worktree log (default 10-minute window, matching the launch readiness probe) wins
     — a daemon started outside this launcher is writing it, so it is the live view;
   - otherwise the **newer** of the candidate and the launcher's own redirect log;
   - otherwise the launcher's redirect log.
2. `###1...ps1` (~line 5709) — the pane log now goes through the helper before the panes are
   built. The launch-error log is deliberately excluded, so a genuine launch failure still shows
   its reason instead of being swapped for a file that is merely newer.
3. `tests/launcher_grepai_lock_and_spawn.tests.ps1` — 9 new tests covering: fresh worktree log
   wins; stale worktree log loses to the redirect log (the reported bug); newer-file-wins when
   both are stale; the freshness window; missing files on either side; and a source-level guard
   that the launcher calls the helper **before** building the grepai pane.

### Verification

- Live state, real paths — `Resolve-GrepaiPaneLog` returns the live log:
  ```
  candidate (glob) : ...\grepai-worktree-0882dce4c425.log   mtime 09/20/2026 21:24:03
  launcher log     : C:\Temp\vad-watchers\ad90e3fb\watchers\grepai-launch.log  mtime 09/24/2026 11:41:59
  RESOLVED PANE LOG: C:\Temp\vad-watchers\ad90e3fb\watchers\grepai-launch.log
  ```
- `tests/launcher_grepai_lock_and_spawn.tests.ps1`: **21 passed / 0 failed**
- `tests/launcher_watcher_panes.tests.ps1`: **7 passed / 0 failed**
- `tests/launcher_final_window.tests.ps1`: **6 passed / 0 failed**
- Gate `tests/run_launcher_tests.ps1 -SkipSmoke`: **155 PASS / 0 FAIL**
  (one earlier run reported 154/1 on `T23 truncation detected and resumed :: no-resume-marker`,
  the documented timing-flaky dynamic part; T23 builds its own tailer and never reads `$logFile`)
- `tests/launch_watcher_for_grepai.tests.ps1`: 18 passed / 1 failed — pre-existing and unrelated:
  that suite drives `###2.launch_watcher_for_grepai.ps1`, which this change does not touch.

**Activation: the next launcher restart.** The running instance (started 2026-09-24 08:18)
predates the change, so the current grepai pane still shows the 2026-09-20 buffer until then.

---

## Adjacent fix — the test runner inherited a broken env block

Running the PS harnesses from a Bash session without an explicit environment passes the raw block
through, and Bash exports the lowercase proxy pair on top of the machine-level uppercase ones. The
child then holds **both** `HTTPS_PROXY` and `https_proxy`, and the first `Start-Process` dies:

```
Item has already been added. Key in dictionary: 'HTTPS_PROXY'  Key being added: 'https_proxy'
```

That killed T18 in the gate and 2 tests in `launcher_watcher_panes.tests.ps1` — reported as suite
failures although the code under test was fine. `dev_tools/run_pester_suite.py` now passes
`env=dict(os.environ)` (Python's view is case-normalised), and both suites go green.

## Open items

- The pane stays stale until the launcher restarts; a restart also picks up Finding 2's fix.
- Upstream: grepai could mark shutdown-aborted work as such instead of logging per-file failures.
  Not patched — it is grepai's binary.
- `.workbuddy-ai/memory/MEMORY.md` is 10,190 bytes, at the injection truncation threshold and
  overdue for a compaction pass.

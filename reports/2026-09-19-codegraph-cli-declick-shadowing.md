# codegraph CLI — declick launcher took the name (resolved 2026-09-19)

## Symptom

```
$ codegraph build
{"ok":false,"error":"unknown verb build; run: declick describe codegraph; did you mean brief?","exit":2}
```

## Cause — confirmed, with one correction to the initial hypothesis

The error text is declick's verb resolver, not codegraph's. `codegraph` on PATH was
declick's generated MCP adapter launcher:

```
C:\Users\yuni\.declick\bin\codegraph      -> exec node ".../declick/bin/run.mjs" codegraph "$@"
C:\Users\yuni\.declick\bin\codegraph.cmd  -> node "...\declick\bin\run.mjs" codegraph %*
```

The adapter (`~/.declick/codegraph/manifest.json`, built 2026-09-08 09:14Z, source
`mcp:npx @optave/codegraph mcp --multi-repo`) exposes **35 MCP tool verbs**
(`query, brief, path, structure, triage, …`) and **none** of `build`, `watch`,
`update`, `index`, `serve`.

**Correction.** The initial diagnosis said the launcher *shadowed a real binary*.
It did not. Nothing was being shadowed — the real CLI was **absent**:

```powershell
Get-Command codegraph -All      # BEFORE: only .declick\bin\codegraph + codegraph.cmd
```

`@optave/codegraph` (npm bin `codegraph` → `dist/cli.js`, latest 3.17.0) was not
installed in any global root, and there is no `codegraph.exe` on this box. The real
CLI was reachable only through the npx cache
(`J:\Programs\npm-global\_npx\3739334a42fe877a\node_modules\@optave\codegraph\dist\cli.js`),
which is how `.codegraph/graph.db` got built on 2026-09-19 02:45 and how
`reports/2026-09-19-mcp-fixes-and-verification.md` §5 fixed it (`npx @optave/codegraph build`).

Consequence: renaming the declick adapter alone would **not** have restored
`codegraph build` — it would have produced "command not found". A real install was required.

Failure history, from `~/.declick/codegraph/last-run.json` and `~/.declick/audit.jsonl`:

```
2026-09-18T21:06:23Z  codegraph watch  exit 2
2026-09-18T21:37:52Z  codegraph build  exit 2
2026-09-18T21:38:11Z  codegraph build  exit 2   (last-run / last-error)
```

## Fix applied

```bash
npm install -g @optave/codegraph        # added 101 packages in 24s
```

`J:\Programs\npm-global` is PATH index 58, ahead of `~/.declick\bin` (index 95), so
the npm shim now wins. No declick surgery and no PATH reordering was needed.

Verified:

```powershell
Get-Command codegraph -All
#  1. J:\Programs\npm-global\codegraph.ps1   (ExternalScript)  <- wins
#  2. J:\Programs\npm-global\codegraph.cmd
#  3. J:\Programs\npm-global\codegraph
#  4. C:\Users\yuni\.declick\bin\codegraph.cmd   (inert)
#  5. C:\Users\yuni\.declick\bin\codegraph       (inert)

codegraph --version     # 3.17.0
codegraph build --help  # Usage: codegraph build [options] [dir]
codegraph stats         # Nodes: 316  Edges: 543  Files: 18  Cycles: 0   (reads .codegraph/graph.db)
```

`codegraph build|watch|embed|mcp|registry` are upstream verbs and work again.

## Follow-up 1 — FIXED: `Resolve-CodegraphLaunch` could not resolve the real CLI

`Resolve-CodegraphLaunch` parsed only declick's shim. Its regex
`node\s+"?(?<js>[^"\s]+\.(?:mjs|js))"?\s+(?<sub>\S+)` matched
`~/.declick/bin/codegraph.cmd` (`js=run.mjs`, `sub=codegraph`) and **failed** on
`J:\Programs\npm-global\codegraph.cmd`, whose line is
`"%_prog%"  "%dp0%\node_modules\@optave\codegraph\dist\cli.js" %*` — the token before the
`.js` path is `%_prog%`, not `node`. The resolver returned `$null`, so the launcher printed a
false "codegraph not found on PATH" and `codegraph watch` never started.

Now the resolver handles **both** shapes and returns the right prefix:

| shim | branch | Prefix |
|---|---|---|
| npm bin shim (real CLI) | `"(?<js>[^"]*\.(?:mjs\|js))"\s+%`, `%dp0%` expanded via `Split-Path -Parent $shimPath` | `@($js)` — no adapter name |
| declick shim | unchanged `node\s+...` match | `@($js, 'codegraph')` — adapter name kept |

Also added: a stale shim (entrypoint deleted after the package was uninstalled) now returns
`$null` instead of registering a dead PID in `teardown-state.json`.

**Sweep coupling.** The command line changed shape, so `Modules/watcher_patterns.ps1` gained a
third codegraph entry, `@{ Name = 'node.exe'; Pattern = 'codegraph\dist\cli.js watch' }`. The old
`codegraph watch` entry stays for the declick-shim shape. Verified against the **live** process
list — 12 `node.exe` codegraph MCP backends were running:

```
matched by new pattern 'codegraph\dist\cli.js watch' : 0   <- backend never swept
resolved Exe    : C:\nvm4w\nodejs\node.exe
resolved Prefix : J:\Programs\npm-global\node_modules\@optave\codegraph\dist\cli.js
watcher CMD     : C:\nvm4w\nodejs\node.exe J:\Programs\...\dist\cli.js watch J:\audio\MCP-Watchers
watcher matched by new pattern: True                       <- watcher IS swept
```

The backend line carries `...codegraph\dist\cli.js" mcp --multi-repo`, so the two-word tail keeps
it out. `codegraph watch` can now actually start, and the launcher's verb gate passes because the
real CLI prints a plain version string (no `"verbs":[` list), which the gate treats as fail-open.

### Tests added / changed

- **New** `tests/launcher_codegraph_resolve.tests.ps1` — 5 behavioural tests. Extracts
  `Resolve-CodegraphLaunch` from the launcher, then drives it with fake npm-shaped and
  declick-shaped shims on `$env:PATH`: npm → 1-element prefix with `%dp0%` expanded; declick →
  `@($js, 'codegraph')`; npm wins when both are present; stale entrypoint refused; and the
  produced command line is sweep-matched while the MCP backend is not.
- `tests/watcher_patterns.tests.ps1` — new case asserting the real-CLI sweep entry and that the
  backend line matches neither codegraph pattern.
- `tests/test_launcher_watchers_contract.py` — replaced the stale "no native .exe" comment and
  added four assertions pinning the `%dp0%` expansion, the stale-shim guard, and the conditional
  adapter-name prefix.

### Gate results

| Gate | Result |
|---|---|
| `tests/launcher_tests.ps1` (full, T1–T25) | **EXIT=0**, PASS=150, FAIL=0, SKIP=4 |
| 9 pure Pester suites (canonical `temp/_gate.bat` list + the new one) | FAIL=0 across all (PASS 16–32 each) |
| `pytest -c pytest.ini` (full, 37 tests) | **exit 0**, 4 SKIPPED (all documented environment gaps), 1 pre-existing XPASS |
| `dev_tools/scan_stale_anchors.py` | 2 stale anchors, both pre-existing in `repowise_changed_files.tests.ps1`; none from this change |

**Environment note.** The full launcher suite measures ~3 m 15 s here. Tool-spawned processes are
reaped at ~120 s, which cuts the suite mid-run and makes `test_launcher.py`'s
`returncode == 0` assertion fail with no `[FAIL]` line to show for it. That is a harness limit,
not a launcher defect: run it through `temp/_lt.bat` from the Bash channel (or raise the ceiling)
and it returns 0 — verified. Do not "fix" it by editing the launcher.

`dev_tools/sweep_pester.py` (every `tests/*.tests.ps1`, ~8 min) was **not** run: it includes the
suites that spawn real watchers, and a live `###1` session is running on this box. The new suite is
picked up automatically by that sweeper.

### Portability regression fixed (pre-existing)

`HEAD` already carried two `C:\Users\yuni\` literals in this comment block, so
`test_launcher_portable_paths.py::test_no_hardcoded_user_home` and
`::test_no_generic_user_profile_path` were **already red**. The rewrite removed both
(`<user home>\.declick\bin\codegraph.cmd`); the file now contains zero `C:\Users\` literals and
all 12 portability tests pass.

## Follow-ups still open

2. **The declick adapter still owns the `codegraph` name** (launcher + `~/.declick/codegraph`
   + 2 generated SKILL.md files). Reach it as `declick run codegraph <verb>` under Node 24.
   Not removed — the adapter still works and its removal was not requested.
3. **Two generated `codegraph` SKILL.md files were misdirecting agents** — they said
   "Run 'codegraph describe' first", which now reaches the real CLI where `describe` is not a
   verb. Patched in place (backups kept):
   - `C:\Users\yuni\.workbuddy-ai\skills\codegraph\SKILL.md` (+ `.bak-20260919-0945`)
   - `C:\Users\yuni\.claude\skills\codegraph\SKILL.md` (+ `.bak-20260919-0945`)

   `declick skill codegraph --force` would regenerate the stale text.
4. **The MCP backend now loads from the global install.** The 12 live backends run
   `J:\Programs\npm-global\node_modules\@optave\codegraph\dist\cli.js`, because `npx` prefers the
   globally installed package over the npx cache. Same version (3.17.0), so behaviour is
   unchanged, but the npx cache entry `_npx\3739334a42fe877a` is now dead weight.
5. **The `declick-mcp-wrappers` skill** gained a "reverse case — the launcher shadows a real CLI"
   subsection (backup `SKILL.md.bak-20260919-0946`); the existing shadowing table only covered the
   direction where a real binary wins.

## Environment gotcha

declick 0.7.2 requires Node ≥ 24. In a shell where the managed Node 22.22.2 precedes
`C:\nvm4w\nodejs` (v24.18.0), every declick command fails with
`declick needs Node 24 or newer (found v22.22.2)`. Invoke it explicitly:

```bash
C:/nvm4w/nodejs/node.exe J:/Programs/npm-global/node_modules/declick/bin/declick.mjs list
```

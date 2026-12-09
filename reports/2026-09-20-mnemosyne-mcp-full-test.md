# mnemosyne MCP — full functional test with real retrieval

**Date:** 2026-09-20
**Classification:** Upstream packaging defect (mnemosyne-memory 3.15.1) + local install gaps
**Severity:** High for the advertised surface (8 of 36 tools are uncallable); Medium for the LLM path
**Status:** Server healthy and retrieval verified; 8 tools confirmed broken; no fixes applied
**Tested against:** `C:\Users\yuni\.local\bin\mnemosyne.exe mcp` (registry entry `mnemosyne`, stdio)
**Installed version:** `mnemosyne_memory-3.15.1`, extras `[mcp, embeddings]`, MCP SDK `mcp-2.2.0`, Python 3.12.9

## Summary

The server is **alive and genuinely retrieves**. `initialize` returns `serverInfo {name: "mnemosyne"}`
in 5.9 s and `tools/list` returns 36 tools. Real vector retrieval is proven end-to-end:
a written memory came back at rank 1 with `dense_score: 0.942` and `explain.embedding.computed: true`.

But **8 of the 36 advertised tools cannot be called at all** — `tools/list` and the dispatcher
disagree. `handle_tool_call` raises `ValueError: Unknown tool: …` for every persona, sync and
`triple_end` tool. That is a packaging defect in 3.15.1, not a local misconfiguration: the schema
list and the handler dict are two separate literals in two modules.

Separately, `mnemosyne_sleep(force=True)` **blocks on a 656 MB GGUF model download that this
install cannot load anyway** (the `[llm]` extra is not installed), because `_load_llm()` downloads
before it checks for a backend.

## Method

Toolport has no route to mnemosyne in this session (see § Toolport below), so the tests drive the
exact registry command over raw stdio JSON-RPC, bypassing the gateway. Three scripts, all in `temp/`:

| script | scope | calls |
|---|---|---|
| `temp/mn_probe.py` | handshake + `tools/list` catalogue | 2 |
| `temp/mn_full_test.py` | all 36 advertised tools, real writes, cleanup | 50 |
| `temp/mn_full_test3.py` | destructive-confirm gate, bounded real sleep, residue cleanup | 18 |

Test data is namespaced with the nonce `MNPROBE7F3A9C` and tag `[mnprobe <ts>]`. Transcripts:
`temp/mn_full_test.log`, `temp/mn_full_test2.log`, `temp/mn_full_test3.log`.

## Result

- **Part 1: 44 of 50 calls passed; 6 failed.** All 6 failures are `Unknown tool` (8 distinct tools,
  2 of them called twice — once as an expected-error probe).
- **Part 3: 18 of 18 calls passed.**
- Of the 36 advertised tools, **28 are dispatchable and were exercised**; 8 are not.

### Defect 1 — 8 advertised tools have no dispatcher entry

`tools/list` is served from `ALL_TOOL_SCHEMAS` (`tool_schemas.py:851-864`, 36 entries) while
`handle_tool_call` dispatches from `_TOOL_HANDLERS` (`mcp_tools.py:1140-1167`, **28 entries**).
The gap, verbatim from the server's own error message:

```
Unknown tool: mnemosyne_persona_list. Available: [ ...28 names... ]
```

| uncallable tool | schema present | handler present |
|---|---|---|
| `mnemosyne_triple_end` | yes | **no** |
| `mnemosyne_sync_push` | yes | **no** |
| `mnemosyne_sync_pull` | yes | **no** |
| `mnemosyne_sync_status` | yes | **no** |
| `mnemosyne_persona_promote` | yes | **no** |
| `mnemosyne_persona_demote` | yes | **no** |
| `mnemosyne_persona_list` | yes | **no** |
| `mnemosyne_persona_reinforce` | yes | **no** |

The handler dict simply stops at `mnemosyne_hygiene_clean`; there are no `_handle_persona_*` or
`_handle_sync_*` functions in `mcp_tools.py` at all, even though `core/persona.py` and `core/sync.py`
ship in the package. `get_tool_definitions()` returns `TOOLS` (= `ALL_TOOL_SCHEMAS`) unmodified —
nothing filters the two lists against each other.

**Consequences.** An agent that reads `tools/list` will confidently plan around persona promotion,
sync and `triple_end`, and every such call fails. Notably there is **no way to expire a triple**,
because `triple_add` works and `triple_end` does not (this test left 2 triples behind for that reason).

### Defect 2 — one dead schema

`FORGET_CANONICAL_SCHEMA` is defined (`tool_schemas.py:366`) but is **not** in `ALL_TOOL_SCHEMAS`,
so it is neither advertised nor dispatched. A canonical fact therefore has **no delete path** at all:
`remember_canonical` supersedes but never removes, and the tool that would remove it is unreachable.
37 schemas exist in the file; 36 are advertised; 28 work.

### Defect 3 — `sleep(force=True)` downloads 656 MB it cannot use

`mnemosyne_sleep({force: true, all_sessions: false})` did not return within 7 minutes. It was not
hung — it was downloading:

```
~/.hermes/mnemosyne/models/.cache/huggingface/download/
  MiniCPM5-1B-Q4_K_M.gguf.lock
  utAjfJrSEPUT_….incomplete   335,577,851 bytes and growing
```

`local_llm.py` targets `openbmb/MiniCPM5-1B-GGUF` (`MiniCPM5-1B-Q4_K_M.gguf`, ~656 MB) and
`_load_llm()` (`local_llm.py:149`) calls `_download_model()` **before** trying any backend. The
`[llm]` extra (`ctransformers`, `llama-cpp-python`) is **not installed** — `uv-receipt.toml` records
`extras = ["mcp", "embeddings"]` — so `_load_llm_llamacpp` and `_load_llm_ctransformers` both return
`None` on `ImportError` and the code falls back to `aaak` compression. The download is pure waste.

`MNEMOSYNE_LLM_ENABLED` defaults to `true` and is the documented kill switch (`local_llm.py:24`,
`_load_llm` short-circuits on it). **Not applied — see Recommendations.**

Side effects were contained: the aborted run left a 335 MB `.incomplete` file, which was removed,
and 3 working memories marked `consolidated_at` with **0 episodic summaries produced**
(`working_memory: {total: 3, consolidated: 3}`, `episodic_memory: {total: 0}`). Those 3 were this
test's own data and have since been deleted, so the inconsistency is not observable in the live bank
now — but it does suggest the abort marked rows without summarising them.

### Observation — no persisted embeddings; dense score is computed per query

`mnemosyne_diagnose` (43 checks, **0 failed**) reports `embeddings_available: YES`,
`sqlite_vec_available: YES`, `foreign_keys_enabled: YES`, but also
`working_embedding_rows: 0`, `memory_embeddings_total: 0`, `episodic_vectors: 0`,
`episodic_vec_type: none`, `vec_working_rows: 0`.

Retrieval nonetheless returns a dense score (`explain.embedding.computed: true`), i.e. the query
vector is computed at query time and the working-memory ranking is an in-process scan, not a
sqlite-vec index lookup. Practical consequence: **recall cost grows with bank size**, and the
sqlite-vec/episodic path is entirely unexercised until a consolidation actually succeeds — which
is why "real retrieval" here is verified for working memory only.

### Observation — `hygiene_audit` double-reports every memory

One noise memory appears **twice** in one audit report, once with `table_name: working_memory` and
once with `table_name: memories`, sharing the same `memory_id`. `hygiene_clean` then reports
`deleted: 2` for that single memory. Cosmetically wrong counters; the deletion itself is correct.

### Observation — `remember(extract_entities=True)` took 162 s

Against 0.2–2.6 s for every other write in the same session. Worth knowing before putting it on a
hot path.

### Observation — `import(dry_run=True)` reports a scratchpad write

`{"scratchpad": {"inserted": 0, "updated": 1}}` while `dry_run: true`. The `working_memory`,
`episodic_memory`, `legacy`, `triples`, `annotations` and `canonical` sections all reported
`skipped` counts consistent with a no-op; only `scratchpad` said `updated`. Could be a
would-do counter or a dry-run leak. **Not verified either way** — flagged, not claimed.

## Verified working (evidence)

| capability | evidence |
|---|---|
| Real vector retrieval | `recall("what is the mnemosyne probe token")` → rank 1, `dense_score: 0.942`, `fts_score: 1.0`, `final: 0.8195`, `explain.embedding.computed: true` |
| Weight overrides | `vec_weight=1.0` → `vec 0.9371`; `fts_weight=1.0` on the exact nonce → `fts 1.0` |
| Temporal weighting | `temporal_weight: 0.5` + `query_time` accepted, `weights.temporal` echoed in `explain` |
| `get` / `update` / `invalidate` / `validate` (attest, update, invalidate, delete) | all returned the documented `validation_*` payloads with `previous_content` |
| `batch` (2 remembers + dry_run) | `operations_count: 2`, per-op `memory_id`s, `audit_events` emitted |
| `graph_link` / `graph_query` | edge written, 1-hop traversal returned `{depth: 1, weight: 0.7}` |
| `triple_add` / `triple_query` | `triple_id` 1 and 2; `supersede=False` coexisted as documented |
| canonical store | `created` → slot read → substring query → `include_history`, all round-tripped |
| scratchpad | write → read → clear |
| shared surface (separate DB) | `stored_shared` → recall hit `dense_score: 0.8932` → `forget` → `shared_stats` back to 0 |
| `hygiene_audit` / `hygiene_clean` | `noise_score: 0.85`, reasons `["stack_trace","low_importance"]`, suggested `delete` |
| destructive-confirm gate | `confirm=false` → `status: "dry_run"`, memory **still present** (verified by `get`); `confirm=true` → `applied`, memory `not_found` |
| `export` / `import` | 52,408-byte JSON with per-store counts; re-import dry-run reported all `skipped` |
| `diagnose` | 43 checks, 0 failures; writes a JSONL log |

## Not verified

- **Episodic / sqlite-vec retrieval** — requires a successful consolidation, which requires the
  656 MB download (Defect 3). Untested.
- **`sleep` real consolidation** — the non-forced real path returns `no_op` correctly ("No old
  working memories to consolidate"); the actual summarisation branch was never reached.
- **Sync (`push`/`pull`/`status`)** — uncallable (Defect 1), so whether a remote is configured is unknown.
- **Persona tiers** — uncallable (Defect 1).
- **`triple_end`** — uncallable (Defect 1).

## Toolport: no route, server healthy

`toolport_status` lists `mnemosyne [stdio] C:\Users\yuni\.local\bin\mnemosyne.exe mcp` under
"Enabled but exposing 0 tools". `toolport_search_tools(server="mnemosyne")` returns nothing and
`toolport_call_tool("mnemosyne_stats")` returns `no route for tool 'mnemosyne_stats'`.

`%APPDATA%\Toolport\gateway.log` contains both `connected 'mnemosyne' (36 tools)` **and**
`'mnemosyne' failed: timed out waiting for 'initialize' response` — the known fleet-wide
initialize-failure pattern (~21%), not a bad registry entry. The entry is correct and the server is
healthy; **this session's gateway simply has no route.** The gateway was deliberately not restarted.

## Residue

Verified by read-only SQLite against `C:\Users\yuni\.hermes\mnemosyne\data\mnemosyne.db`:

| store | count | note |
|---|---|---|
| `working_memory` | **0** | all test memories deleted |
| `episodic_memory` | **0** | nothing consolidated |
| `scratchpad` | **0** | cleared |
| shared DB | **0** | forgotten |
| `memories` (legacy) | 2 | tombstones for the 2 rows removed via `validate action=delete` |
| `triples` | **2** | `mnprobe/uses/mnemosyne`, `mnprobe/tested_at/<ts>` — **cannot be expired** (Defect 1) |
| `canonical_facts` | **1** | `mcpw_probe/probe_slot` — **no delete path exists** (Defect 2) |
| `graph_edges` | 1 | orphan edge; both endpoints deleted |
| `hygiene_audit_log` | 4 | from the gate tests |

The bank was **empty before this test** (`total_memories: 0`, `total_sessions: 0`, `triples: 0`),
so no pre-existing user data was touched or lost.

## Recommendations (proposed — nothing applied)

1. **Report Defect 1 upstream.** 8 of 36 advertised tools raise `Unknown tool`; `mnemosyne_sync_status`
   is the cheapest reproduction. A one-line consistency assert between `ALL_TOOL_SCHEMAS` and
   `_TOOL_HANDLERS` at import time would have caught it.
2. **Set `MNEMOSYNE_LLM_ENABLED=false`** on this install (env for the registry entry) to stop
   `sleep(force=True)` pulling 656 MB it cannot load. Alternatively `uv tool install --force
   "mnemosyne-memory[mcp,embeddings,llm]"` if local consolidation is actually wanted. *Both are
   config/model-adjacent changes — awaiting your call, deliberately not applied.*
3. **Correct the local notes.** The live bank is `C:\Users\yuni\.hermes\mnemosyne\data\mnemosyne.db`
   (with an active 4.2 MB WAL). `%LOCALAPPDATA%\hermes\mnemosyne\data\mnemosyne.db` is a **different**
   file (sha256 `0ae39c89…` vs the live `e06bc121…`) and is not the one being written. The
   `MEMORY-mcp-stack.md` note claiming the bank lives under `%LOCALAPPDATA%` is wrong.
4. **Back up the right file.** The pre-test snapshot taken here (`temp/mn_backup_20260920-231136.db`)
   is byte-identical to the *other*, inactive DB — a useless rollback. Future backups must target
   `.hermes\…\mnemosyne.db` **plus** `-wal`/`-shm`.
5. If episodic retrieval matters, the consolidation path needs the `[llm]` extra *and* a decision
   about a 656 MB model on this machine.

## Artifacts

- `temp/mn_probe.py`, `temp/mn_full_test.py`, `temp/mn_full_test3.py` — harnesses
- `temp/mn_full_test.log`, `temp/mn_full_test2.log`, `temp/mn_full_test3.log` — full transcripts
- `temp/mn_full_test.json`, `temp/mn_full_test2.json`, `temp/mn_full_test3.json` — per-call results
- `temp/mn_tools.json` — the 36 advertised tool schemas
- `temp/mn_export_20260920-231210.json` — export round-trip fixture
- `C:\Users\yuni\.hermes\mnemosyne\logs\diagnose_2026-09-20_231216.jsonl` — 43-check diagnostic log

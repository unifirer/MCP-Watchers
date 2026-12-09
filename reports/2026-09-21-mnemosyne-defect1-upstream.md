# Defect 1 — MCP advertises 8 tools with no dispatcher handler

**Date:** 2026-09-21
**Package:** `mnemosyne-memory==3.15.1` (latest PyPI)
**Upstream:** `github.com/AxDSan/mnemosyne`
**Filing decision:** NOT a new issue — already tracked as **#728** (closed, fixed on `main`,
unreleased). Rewrite produced per the `unslop` skill (`rewrite` flow). See "Status" below.

---

## Status — duplicate of upstream #728

This is the exact defect reported by `dplush` as
[#728 — MCP tools/list advertises schemas without corresponding handlers](https://github.com/AxDSan/mnemosyne/issues/728),
opened 2026-08-13, **closed** with fix PR **#758** (commit `88af426`, "fix(mcp): advertise only
tools with dispatch handlers").

- The fix on `main` filters the advertised surface by handler registry:
  `mcp_tools.py:get_tool_definitions()` → `return [t for t in TOOLS if t["name"] in _TOOL_HANDLERS]`.
- `mcp_server.py:497` calls `get_tool_definitions()` inside `_on_list_tools`, so the filter is
  live at runtime. **3.15.1 does not have this** — it advertises the raw `ALL_TOOL_SCHEMAS`.
- Therefore: **known upstream, fixed on `main`, but the fix has not shipped** (3.15.1 is the
  latest release and still exhibits it).

Given that, opening a fresh issue would be a duplicate. The useful upstream action is a
release-ping comment on #728 (draft in §"Ready-to-post comment"). If you want a standalone new
issue anyway, the draft in §"New-issue fallback" is ready.

---

## The defect (verified on installed 3.15.1)

`tools/list` is built from `ALL_TOOL_SCHEMAS` (`tool_schemas.py:851`), but dispatch reads
`_TOOL_HANDLERS` (`mcp_tools.py:1140`). The two literals are never reconciled.

| Surface | Count |
|---|---:|
| Tools advertised by `tools/list` (3.15.1, live) | 36 |
| Tools with a dispatcher handler | 28 |
| **Advertised but not dispatchable** | **8** |

The 36-tool surface is the live `tools/list` response (verified by stdio probe). The
`ALL_TOOL_SCHEMAS` literal in `tool_schemas.py` defines 32 of them; 4 further
handler-backed tools are registered elsewhere and assemble into the live surface. The 8
orphans are all present in the live 36 and each raises `ValueError: Unknown tool` on
`tools/call`.

The 8 orphan tools (identical on `main`):

```
mnemosyne_triple_end
mnemosyne_sync_push
mnemosyne_sync_pull
mnemosyne_sync_status
mnemosyne_persona_promote
mnemosyne_persona_demote
mnemosyne_persona_list
mnemosyne_persona_reinforce
```

`mnemosyne_forget_canonical` is advertised **and** handled on 3.15.1 (not in the orphan set) — so
canonical facts *do* have a delete path. (Correction to the 2026-09-20 test report, which
wrongly claimed `forget_canonical` had no delete path.)

### Live repro

Every `tools/call` to an orphan name raises:

```
ValueError: Unknown tool: <name>. Available: [<28 handler names>]
```

— `mcp_tools.py` dispatch (`handler = _TOOL_HANDLERS.get(name); if handler is None: raise …`).

### Practical impact

- **Triples can never be expired.** `mnemosyne_triple_end` has no handler → triples accumulate
  indefinitely (this is the irreducible residue noted in the 2026-09-20 test: 2 orphan triples).
- **No cross-instance sync.** `sync_push` / `sync_pull` / `sync_status` are dead.
- **Persona tiers are non-functional via MCP.** `persona_promote` / `demote` / `list` /
  `reinforce` are dead.
- The advertised surface (32) is larger than the callable surface (28): 8 deterministic client
  errors on any `tools/call` to those names.

---

## Upstream state (evidence)

- Issue **#728** by `dplush`, 2026-08-13. Decision requested: publish only handler-backed tools
  (option 1) vs implement handler parity (option 2). Maintainer chose option 1.
- Fix commit `88af426` (PR #758): `get_tool_definitions()` filters by `_TOOL_HANDLERS`.
- `mcp_server.py:497` (`_on_list_tools`) calls `get_tool_definitions()` → filter is runtime-live.
- Verified by diffing installed 3.15.1 against `raw.githubusercontent.com/AxDSan/mnemosyne/main`:
  main defines 37 schema names, 29 handlers, 8 orphans; `get_tool_definitions()` drops the 8
  orphans at runtime, so `tools/list` on `main` = 29 callable tools. 3.15.1 = 36 (no filter).

---

## Ready-to-post comment for #728 (release ping)

```
Verified this is still live on the latest release, 3.15.1 (PyPI):

- `tools/list` advertises 36 tools; `_TOOL_HANDLERS` defines 28.
- Orphans (advertised, no handler → `ValueError: Unknown tool` on every `tools/call`):
  mnemosyne_triple_end, mnemosyne_sync_push, mnemosyne_sync_pull,
  mnemosyne_sync_status, mnemosyne_persona_promote, mnemosyne_persona_demote,
  mnemosyne_persona_list, mnemosyne_persona_reinforce.

The fix on `main` (88af426, get_tool_definitions filters by _TOOL_HANDLERS; wired at
mcp_server.py:497) resolves it. Practical impact on 3.15.1: triples can never be expired
(triple_end missing), no sync, persona tiers dead via MCP.

Could a 3.15.2 be cut with this fix so it reaches PyPI? Happy to verify a release candidate.
```

---

## New-issue fallback (only if you want a standalone issue)

```
Title: [BUG] 3.15.1 still advertises 8 MCP tools with no dispatcher (regression vs fixed main #728)

Body: #728 was closed with a fix on main (88af426) that filters tools/list by _TOOL_HANDLERS,
but 3.15.1 — the current PyPI release — does not include it. Repro: install mnemosyne-memory
3.15.1, call tools/list (32 tools), call tools/call on any of {triple_end, sync_push,
sync_pull, sync_status, persona_promote, persona_demote, persona_list, persona_reinforce} →
ValueError: Unknown tool. Impact: triples cannot be expired; no sync; persona tiers dead.
Request: cut 3.15.2 from main so the fix ships.
```

---

## Evidence appendix

- Installed: `C:\Users\yuni\AppData\Roaming\uv\tools\mnemosyne-memory\Lib\site-packages\mnemosyne`
  - `tool_schemas.py:851` → `ALL_TOOL_SCHEMAS` (32 names in the literal; live `tools/list` = 36)
  - `mcp_tools.py:1140` → `_TOOL_HANDLERS` (28 names)
  - dispatch error: `mcp_tools.py` `raise ValueError(f"Unknown tool: {name} …")`
- `main` (AxDSan/mnemosyne@main):
  - 37 schema names, 29 handlers, 8 orphans; `get_tool_definitions()` filters by `_TOOL_HANDLERS`
  - `mcp_server.py:497` `_on_list_tools` calls `get_tool_definitions()`
- Live repro script: `temp/mn_repro_dead_tools.py` (stdio JSON-RPC, returns `ValueError: Unknown tool`)
- Diff script output: `temp/up_tool_schemas.py`, `temp/up_mcp_tools.py` (cached upstream copies)

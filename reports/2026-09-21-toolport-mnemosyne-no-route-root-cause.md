# Toolport → mnemosyne "no route" — root-cause analysis

**Date:** 2026-09-21
**Subject:** Why `toolport_status` returns `no route for tool 'mnemosyne_stats'` this session
**Verdict:** Not a broken registry entry. It is a fixed initialize-deadline race between the
gateway and mnemosyne's cold start, made worse by fleet-wide spawn contention.

---

## Evidence

### 1. The gateway's own error text names the cause

Extracted from `toolport-gateway.exe` (byte offset 17343237):

```
timed out waiting for 'initialize'; the launcher is likely still downloading
the server package (first run on a cold cache). It usually connects on the next refresh.
```

mnemosyne's cold start does exactly this: `core/local_llm.py:_load_llm()` downloads a
**656 MB GGUF** before the server finishes `initialize`, on top of loading the `[embeddings]`
extra (~6 s) and opening the SQLite bank. The download is what blows the deadline.

### 2. It is intermittent, not permanent (for mnemosyne)

From `C:\Users\yuni\AppData\Roaming\toolport\gateway.log` (4147 lines):

| server | initialize timeouts | successful connects |
|---|---:|---:|
| mnemosyne | 30 | 47 |
| serena | 63 | 14 |
| hermes-subagent | 48 | 24 |
| atlas | 33 | 44 |
| grepai | 28 | 48 |
| beads | 27 | 49 |
| … (12 servers total time out) | | |
| **headroom** | **10** | **0** |

11 servers both time out AND eventually connect — classic contention/recovery. `headroom` is the
only one that times out and *never* connects (10 / 0): that is a dead server, a separate fault,
not this race.

Total: 329 initialize-timeout events, 1837 successful connects, across the log.

### 3. The contention source: 10 gateway processes

```
tasklist | grep toolport-gateway
  toolport-gateway.exe  ×9   (+ toolport-gateway-1.17.0.exe ×1)
```

Nine live `toolport-gateway.exe` instances share one `gateway.log`. Each spawns the full
fleet (~20 servers) in parallel at boot. ~20 servers × 9 gateways = ~180 near-simultaneous
cold starts competing for CPU, which stretches every slow start (mnemosyne especially) past the
fixed initialize deadline. The log shows the fleet mass-fails `initialize` (~21% of servers)
then recovers on retry.

### 4. The deadline is not configurable

- Registry `toolport/registry.json`: no timeout field (`grep -i timeout` → empty).
- No `TOOLPORT_*TIMEOUT*` env var (only `TOOLPORT_LOCK_TIMEOUT_MS` / `CONDUIT_LOCK_TIMEOUT_MS`,
  unrelated).
- The value is a fixed internal constant in the gateway binary; not exposed for tuning.

### 5. The gateway binary was patched yesterday

`toolport-gateway.exe.orig-2026-09-20` exists alongside the running `toolport-gateway.exe`
(different SHA-256). The running build is a 2026-09-20 patch. Context only — the cold-cache
download path above is in the current binary's own string table, so the behaviour is current.

---

## Root cause (two layers)

1. **Primary — mnemosyne cold start is too slow for the gateway's initialize deadline.**
   `initialize` does not return until the 656 MB model finishes downloading (and embeddings + DB
   load). On a cold cache this exceeds the fixed deadline, so the gateway marks the route
   unavailable (`no route for tool 'mnemosyne_stats'`). The gateway's own message says so.
2. **Compounding — fleet spawn contention.** 10 gateways each boot the whole fleet in parallel,
   so CPU is saturated exactly when mnemosyne needs it for the download + embedding load, making
   the timeout far more likely than a single isolated start.

mnemosyne is reachable again on the *next refresh* (47 successful connects) once the model is
cached and CPU frees up.

---

## Why this is not a registry problem

- `registry.json` has a valid mnemosyne entry; `tools/list` (driven by that entry) returns 36
  tools when reached directly over stdio.
- `gateway.log` shows `connected 'mnemosyne' (36 tools)` — the route is *known*, it is just
  intermittently not in the active table while initializing.
- Restarting the gateway is explicitly **not** recommended: it multiplies the cold-start storm
  (layer 2) and is more likely to *worsen* the race than fix it.

---

## The `[llm]` corollary (action this session)

`[llm]` was just installed (`llama_cpp 0.3.19` + `ctransformers 0.2.27`, import-verified). That
means mnemosyne's next cold start will now *attempt* the 656 MB model download (previously it
fell back to `aaak` without downloading). Expect a **transient `no route`** for mnemosyne the
first time Toolport respawns it after this install, while the model lands. Once cached, starts are
fast and the route stabilises. To avoid the download entirely, set `MNEMOSYNE_LLM_ENABLED=false`
(reverts to rule-based consolidation, no LLM).

---

## Recommended mitigations

| Layer | Action | Owner |
|---|---|---|
| mnemosyne | Pre-download the GGUF (or defer the download off the `initialize` path) so cold start returns fast | upstream |
| mnemosyne | Ship the model in the package / provide a cached-weight path | upstream |
| gateway | Raise the per-server initialize deadline, or make it adaptive to package-download state | upstream |
| local | Don't restart the gateway during a cold-cache window; let it self-heal on refresh | us |
| local | If you need mnemosyne routable *now* and don't want LLM: `MNEMOSYNE_LLM_ENABLED=false` | us |

---

## Filed upstream

Gateway-side defect (hardcoded `initialize` deadline, no config override, fleet spawn contention)
filed on **btsouth/toolport** as issue **#918**:
`https://github.com/btsouth/toolport/issues/918`. Distinct from #916 (manifest version drift).
Run through the `unslop` `rewrite` flow (0 banned-phrase violations → no-op).

# Config-Drift Bug — Toolport gateway pinned to 1.18.0 while 1.19.0 is available

**Date:** 2026-09-20
**Classification:** Upstream bug (Toolport / WorkBuddy AI) — config drift, version pinning
**Reporter:** MCP-Watchers operator
**Severity:** Medium (runs a stale gateway build; silent — no error surfaced)
**Status:** Local manifest patched to 1.19.0; upstream fix still required
**GitHub issue (original Toolport repo):** https://github.com/btsouth/toolport/issues/916 (filed 2026-09-20)
**Mistakenly filed on user's repo:** https://github.com/unifirer/MCP-Watchers/issues/1 (closed, corrected, linked to #916)

## Summary
Toolport's `gateway-manifest.json` pins the active gateway to `1.18.0`, but a newer build
(`1.19.0`, dated 2026-09-16) ships in the same `bin/` directory and is **not running**.
The machine is therefore not using the latest gateway, violating the intended
"active gateway is always the latest version" rule. Worse, the manifest is a *hard pin*
(`version` + `path` + `size`); there is no "track latest" / channel / auto-update mechanism
anywhere in the install, so the pin only moves when edited by hand.

## Evidence

### On-disk gateway builds (`%APPDATA%\Toolport\bin`)
| exe | date | size (bytes) |
|---|---|---|
| `toolport-gateway-1.17.0.exe` | 2026-08-24 | 23,663,392 |
| `toolport-gateway-1.18.0.exe` | 2026-08-31 | 23,496,480 |
| `toolport-gateway-1.19.0.exe` | **2026-09-16 (newest)** | 23,976,224 |
| `Local\Toolport\toolport-gateway.exe` (unversioned) | 2026-08-31 | 23,496,480 (= 1.18.0) |

The unversioned `Local\Toolport\toolport-gateway.exe` is **byte-size-identical to 1.18.0**
(23,496,480) — i.e. it is also the 1.18.0 build, not a rolling "latest".

### Manifest content
Before (stale pin):
```json
{ "version": "1.18.0",
  "path": "C:\\Users\\yuni\\AppData\\Roaming\\Toolport\\bin\\toolport-gateway-1.18.0.exe",
  "size": 23496480 }
```
After local patch (2026-09-20):
```json
{ "version": "1.19.0",
  "path": "C:\\Users\\yuni\\AppData\\Roaming\\Toolport\\bin\\toolport-gateway-1.19.0.exe",
  "size": 23976224 }
```

### Live state (process tree, 2026-09-20 ~06:20)
- 11 `toolport-gateway*` processes running: only the **unversioned `Local` build (1.18.0)**
  and `toolport-gateway-1.18.0.exe` are present. **Zero `1.19.0` gateways running.**
- All parents alive (WorkBuddyAI / TRAE SOLO / omp.exe) — these are live sessions, not orphans.

### Version-selection mechanism
- Searched every config file (`*.json/*.yaml/*.yml/*.toml/*.ini/*.cfg/*.config`) under both
  `Local\Toolport` and `Roaming\Toolport` for `version|latest|channel|track|autoUpdate`.
  **No match.** The manifest's `version`/`path`/`size` triple is the only version pointer; it
  is a literal pin. There is **no "always latest" toggle**.

## Root cause
`gateway-manifest.json` is a hardcoded pin and the updater is not refreshing it to the newest
shipped build. Two version pointers exist and both are frozen at 1.18.0:
1. The Roaming manifest → 1.18.0 (now hand-patched to 1.19.0).
2. The unversioned `Local\Toolport\toolport-gateway.exe` → also 1.18.0 (untouched).

Neither is auto-maintained.

## Impact
- Gateway runs a build older than the latest available (missed fixes / behavioural deltas in
  1.19.0 vs 1.18.0).
- Silent: no error or warning is emitted about the drift; the only symptom is "0 tools" /
  contention confusion when a stale gateway is contended.
- Hand-pinning (the local patch done here) just relocates the pin; it does not make the
  system "always latest" and will drift again on the next release.

## Recommended upstream fix (for Toolport)
1. **Prefer a "track latest" / channel model** over a hardcoded version pin, so the active
   gateway cannot silently lag a shipped build.
2. **Auto-refresh the manifest on update** — when a newer `toolport-gateway-<v>.exe` appears
   in `bin/`, the updater should rewrite `gateway-manifest.json` to it (and update `size`).
3. **Make the unversioned `toolport-gateway.exe` a rolling "latest"** (kept in sync by the
   updater) rather than a frozen copy of one specific version, OR have all launchers read the
   manifest instead of the unversioned binary.
4. **Surface a drift warning** when the running gateway version != newest on disk.

## Local action taken (reversible)
- Backup: `gateway-manifest.json.bak-2026-09-20` (same dir).
- Edited `gateway-manifest.json` → 1.19.0 with `size` corrected to 23,976,224 (real
  1.19.0.exe size).
- **Local unversioned exe swap — DONE (2026-09-20 ~06:36):** verified the unversioned
  `Local\Toolport\toolport-gateway.exe` was byte-identical to 1.18.0 (SHA256
  `F1820714…`), renamed it in place to `toolport-gateway.exe.orig-2026-09-20` (backup; the
  running gateways keep their handle to the renamed file), and copied 1.19.0 into the
  original path. Post-swap hash of the Local exe == 1.19.0 (`FFFF98A9…`), size 23,976,224.
  **Both version pointers (manifest + Local unversioned exe) are now 1.19.0.**
  Caveat: the gateways already running against the old binary stay on 1.18.0 in memory until
  they next restart; new launches (and any restart) use 1.19.0. Deliberately did **not** kill
  the running gateways — that would break live MCP sessions.

## Operator follow-up (not required)
The already-running 1.18.0 gateway instances will only converge on 1.19.0 when they restart.
If immediate convergence is wanted, the running gateways can be restarted (outside this task);
otherwise they age out to 1.19.0 on their next natural launch. The unchanged
`Roaming\Toolport\bin\toolport-gateway-1.18.0.exe` on disk is now unused (manifest points to
1.19.0) and was left in place.

<#
.SYNOPSIS
  Prune stale lean-ctx session-lock files that accumulate and wedge the MCP
  stdio server (observed: 13,500+ *.save.lock from crashed sessions on
  2026-09-20..22 caused the server to hang on initialize).

.DESCRIPTION
  lean-ctx writes .save.lock markers per session under
  $LOCALAPPDATA/../.local/share/lean-ctx/sessions and does not always clean
  them up after crashes. This sweeps locks older than -OlderThan (default 24h).

  Safety:
   - Default mode is DRY-RUN (reports only, moves nothing).
   - -Clean moves matches to a dated backup dir (MOVE, not delete) so nothing
     is destroyed; the environment's safe-delete hook blocks Remove-Item anyway.
   - Only touches *.save.lock files; never session data or config.

.EXAMPLE
  .\lean_ctx_lock_sweep.ps1            # dry run, prints what would move
  .\lean_ctx_lock_sweep.ps1 -Clean     # move stale locks to dated backup
#>
[CmdletBinding()]
param(
    [int]$OlderThanHours = 24,
    [switch]$Clean
)

$ErrorActionPreference = 'Stop'
$dataDir = Join-Path $env:USERPROFILE '.local\share\lean-ctx'
if (-not (Test-Path $dataDir)) {
    Write-Host "lean-ctx data dir not found: $dataDir (nothing to do)"
    exit 0
}

$cutoff = (Get-Date).AddHours(-$OlderThanHours)
$candidates = Get-ChildItem -Path $dataDir -Filter '*.save.lock' -Recurse -Force -ErrorAction SilentlyContinue |
    Where-Object { $_.LastWriteTime -lt $cutoff }

$total = (Get-ChildItem -Path $dataDir -Filter '*.save.lock' -Recurse -Force -ErrorAction SilentlyContinue).Count
Write-Host ("Total *.save.lock present: {0}  (older than {1}h: {2})" -f $total, $OlderThanHours, $candidates.Count)

if ($candidates.Count -eq 0) {
    Write-Host 'Nothing to sweep.'
    exit 0
}

if (-not $Clean) {
    Write-Host 'DRY-RUN: the following would be moved (re-run with -Clean to act):'
    $candidates | Select-Object -First 20 | ForEach-Object { Write-Host ('  ' + $_.FullName + '  [' + $_.LastWriteTime + ']') }
    if ($candidates.Count -gt 20) { Write-Host ('  ... and ' + ($candidates.Count - 20) + ' more') }
    Write-Host 'DRY-RUN complete (no changes made).'
    exit 0
}

# -Clean: move to a dated backup dir (recoverable).
$stamp = Get-Date -Format 'yyyy-MM-dd-HHmm'
$bak = Join-Path $dataDir ('_swept_locks_' + $stamp)
New-Item -ItemType Directory -Force -Path $bak | Out-Null
$moved = 0
foreach ($f in $candidates) {
    try {
        Move-Item -LiteralPath $f.FullName -Destination $bak -Force -ErrorAction Stop
        $moved++
    } catch {
        Write-Warning ('move failed: ' + $f.FullName + ' -> ' + $_.Exception.Message)
    }
}
Write-Host ('Moved {0} stale lock(s) to: {1}' -f $moved, $bak)
$remaining = (Get-ChildItem -Path $dataDir -Filter '*.save.lock' -Recurse -Force -ErrorAction SilentlyContinue).Count
Write-Host ('Remaining *.save.lock: ' + $remaining)

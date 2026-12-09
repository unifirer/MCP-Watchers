#Requires -Version 5.1
<#
.SYNOPSIS
    Flip graphenium's LLM semantic extraction on or off, live, without restarting
    the launcher.

.DESCRIPTION
    Writes the per-repo state file that the ###1 launcher's live rebuild daemon
    polls every 2 seconds:

        <repo>\.mcpw-provision\gm-semantic.mode      containing "off", "on" or "local"

    The launcher picks the change up on its next poll, so no restart is needed.
    Mode "on" is the REMOTE default: every rebuild calls the local LLM fallback
    proxy (LLM_PROXY_PORT, default 11436, Ember 1.1 -> Solar Mini 4.5) - that is
    the only part of the graphenium pipeline that costs tokens and wall-clock.
    Default is OFF, which costs nothing and keeps the graph AST-only. Only mode
    "local" uses the bridge (dev_tools\gm-ollama-bridge.ps1, GM_BRIDGE_PORT
    default 13001) between gm and local Ollama, because gm drops a local model's
    raw semantic reply without the bridge's rewriting. Env MCPW_GM_LOCAL_MODEL
    only chooses WHICH local model the bridge serves (default qwen2.5:7b); it
    never enables the local route by itself.

    WHY THE FILE IS NOT UNDER graphenium-out\: gm cleans that directory on every
    run, so a control file there can be deleted out from under the daemon.
    .mcpw-provision\ is launcher-owned, gitignored, and its dot-directory segment
    is skipped by both watchers, so flipping the switch never triggers a rebuild
    storm.

.PARAMETER Mode
    on | off | local | toggle | status. Default: status. "on" selects the
    remote Ember/Solar route, "local" selects the Ollama bridge route and
    "off" keeps rebuilds AST-only. "toggle" flips between on and off and
    never selects local.

.PARAMETER Repo
    Repository root. Default: the parent of this script's directory (dev_tools\..).

.PARAMETER Force
    After switching, run one full gm rebuild immediately, instead of waiting for
    the daemon's next poll. Refuses to start a second build if one is already
    running (same machine-wide mutex the daemon uses).

.EXAMPLE
    .\dev_tools\gm-semantic-toggle.ps1 -Mode on
    .\dev_tools\gm-semantic-toggle.ps1 -Mode status
    .\dev_tools\gm-semantic-toggle.ps1 -Mode on -Force

.NOTES
    Bead: mcpw-b81.3. Windows PowerShell 5.1 compatible (no ternary, no ??).
#>
[CmdletBinding()]
param(
    [ValidateSet('on', 'off', 'local', 'toggle', 'status')]
    [string]$Mode = 'status',
    [string]$Repo = '',
    [switch]$Force
)

$ErrorActionPreference = 'Stop'

# --- resolve the repo -------------------------------------------------------
if ([string]::IsNullOrWhiteSpace($Repo)) {
    # This script lives in <repo>\dev_tools\, so the repo is one level up.
    $Repo = Split-Path -Parent $PSScriptRoot
}
if ([string]::IsNullOrWhiteSpace($Repo) -or -not (Test-Path -LiteralPath $Repo)) {
    Write-Error "Repo path not found: '$Repo'. Pass -Repo explicitly."
    exit 2
}

$provDir  = Join-Path $Repo '.mcpw-provision'
$modeFile = Join-Path $provDir 'gm-semantic.mode'

function Test-OnFromText([string]$text) {
    if ([string]::IsNullOrWhiteSpace($text)) { return $false }
    return ($text.Trim() -match '^(?i)(1|true|yes|on|enabled|local)$')
}
function Test-LocalFromText([string]$text) {
    if ([string]::IsNullOrWhiteSpace($text)) { return $false }
    return ($text.Trim() -eq 'local')
}
function Get-ModeNameFromText([string]$text) {
    # off | on (remote) | local. Legacy truthy spellings mean remote "on".
    $t = ([string]$text).Trim().ToLowerInvariant()
    if ($t -eq 'local') { return 'local' }
    if ($t -match '^(1|true|yes|on|enabled)$') { return 'on' }
    return 'off'
}

# --- read the EFFECTIVE state (same rules as the launcher's reader) ---------
# source is one of: file | env | default
function Get-EffectiveMode {
    $fileText = $null
    if (Test-Path -LiteralPath $modeFile) {
        try { $fileText = (Get-Content -LiteralPath $modeFile -TotalCount 1 -ErrorAction Stop) } catch { $fileText = $null }
    }
    if (-not [string]::IsNullOrWhiteSpace([string]$fileText)) {
        $modeName = Get-ModeNameFromText ([string]$fileText)
        return @{ On = (Test-OnFromText ([string]$fileText)); Local = (Test-LocalFromText ([string]$fileText)); Mode = $modeName; Source = 'file'; Text = ([string]$fileText).Trim() }
    }
    if ($env:MCPW_GM_SEMANTIC -and (Test-OnFromText ([string]$env:MCPW_GM_SEMANTIC))) {
        $modeName = Get-ModeNameFromText ([string]$env:MCPW_GM_SEMANTIC)
        return @{ On = $true; Local = (Test-LocalFromText ([string]$env:MCPW_GM_SEMANTIC)); Mode = $modeName; Source = 'env (MCPW_GM_SEMANTIC)'; Text = $env:MCPW_GM_SEMANTIC }
    }
    return @{ On = $false; Local = $false; Mode = 'off'; Source = 'default'; Text = '' }
}

function Write-Mode([string]$value) {
    # Atomic: write a sibling temp file in the SAME directory, then move. An
    # interrupted run can therefore never leave a half-written file behind that
    # the launcher's reader would misparse.
    if (-not (Test-Path -LiteralPath $provDir)) {
        New-Item -ItemType Directory -Path $provDir -Force | Out-Null
    }
    $tmp = Join-Path $provDir ('gm-semantic.mode.' + [guid]::NewGuid().ToString('N') + '.tmp')
    try {
        Set-Content -LiteralPath $tmp -Value $value -Encoding ASCII -ErrorAction Stop
        Move-Item -LiteralPath $tmp -Destination $modeFile -Force -ErrorAction Stop
    } catch {
        Remove-Item -LiteralPath $tmp -Force -ErrorAction SilentlyContinue
        throw
    }
}

# --- act -------------------------------------------------------------------
$before = Get-EffectiveMode
$target = $null

switch ($Mode) {
    'on'     { $target = 'on' }
    'off'    { $target = 'off' }
    'local'  { $target = 'local' }
    'toggle' { $target = if ($before.On) { 'off' } else { 'on' } }
    'status' { $target = $null }
}

if ($target) {
    try {
        Write-Mode $target
    } catch {
        Write-Error "Failed to write $modeFile : $($_.Exception.Message)"
        exit 3
    }
}

$after = Get-EffectiveMode
$proxyPort = if ($env:LLM_PROXY_PORT) { $env:LLM_PROXY_PORT } else { '11436' }
$proxyModel = if ($env:LLM_PROXY_MODEL) { $env:LLM_PROXY_MODEL } else { 'nous-proxy' }
# Only mode "local" uses the bridge. MCPW_GM_LOCAL_MODEL only picks WHICH
# local model to serve (default qwen2.5:7b); it never enables the route.
$isLocalMode = [bool]$after.Local
$localModel = if ($isLocalMode) {
    if ($env:MCPW_GM_LOCAL_MODEL) { [string]$env:MCPW_GM_LOCAL_MODEL } else { 'qwen2.5:7b' }
} else { '' }
$bridgePort = if ($env:GM_BRIDGE_PORT) { $env:GM_BRIDGE_PORT } else { '13001' }
if ($isLocalMode) {
    $proxyPort = $bridgePort
    $proxyModel = $localModel
}

Write-Host ''
Write-Host 'graphenium semantic mode'
Write-Host ('  repo     : ' + $Repo)
Write-Host ('  file     : ' + $modeFile + $(if (Test-Path -LiteralPath $modeFile) { '' } else { '   (absent)' }))
Write-Host ('  mode     : ' + $(if ($after.Mode -eq 'local') { 'LOCAL (Ollama bridge)' } elseif ($after.On) { 'ON  (remote LLM enrichment)' } else { 'OFF (AST-only)' }))
Write-Host ('  source   : ' + $after.Source)
if ($target) { Write-Host ('  previous : ' + $(if ($before.Mode -eq 'local') { 'LOCAL' } elseif ($before.On) { 'ON (remote)' } else { 'OFF' }) + '  ->  ' + $(if ($after.Mode -eq 'local') { 'LOCAL' } elseif ($after.On) { 'ON (remote)' } else { 'OFF' })) }
Write-Host ('  llm proxy: http://127.0.0.1:' + $proxyPort + '/v1  (model ' + $proxyModel + ')')
if ($isLocalMode) {
    Write-Host ('  route    : local bridge dev_tools\gm-ollama-bridge.ps1 -> Ollama 127.0.0.1:12134 (model ' + $localModel + ')')
} else {
    Write-Host '  route    : remote fallback proxy (Ember 1.1 -> Solar Mini 4.5) - bridge unused'
}
if ($after.On) {
    Write-Host '  cost     : every rebuild now calls the LLM (tokens + wall-clock).'
} else {
    Write-Host '  cost     : none - rebuilds stay AST-only.'
}
Write-Host ''

if (-not $target) { exit 0 }

# --- -Force: run one build now ---------------------------------------------
if ($Force) {
    $gmExe = Get-Command 'gm.exe' -ErrorAction SilentlyContinue
    if (-not $gmExe) {
        Write-Warning "gm.exe not found on PATH - cannot run a build now. The mode file is written and the daemon will pick it up on its next poll."
        exit 0
    }
    # Same machine-wide, fail-fast mutex the daemon uses: never start a second
    # concurrent build on the same graph.json.
    $mutex = $null
    $held = $false
    try {
        $mutex = New-Object System.Threading.Mutex($false, 'Global\VAD_GmSemanticBuild_0')
        $held = $mutex.WaitOne(0)
    } catch { $held = $false }
    if (-not $held) {
        Write-Host 'A gm rebuild is already running (mutex held) - not starting a second one. The mode file is written; the next build will use it.'
        if ($mutex) { try { $mutex.Dispose() } catch {} }
        exit 0
    }
    try {
        $apiBase = "http://127.0.0.1:$proxyPort/v1/chat/completions"
        if ($isLocalMode) {
            $bridge = Join-Path $PSScriptRoot 'gm-ollama-bridge.ps1'
            if (-not (Test-Path -LiteralPath $bridge)) {
                Write-Warning "Local bridge script missing: $bridge. The mode file is written; local semantic builds will degrade to AST-only in the daemon."
                exit 0
            }
            $bridgeReady = $false
            try {
                $sock = $null
                try {
                    $sock = New-Object System.Net.Sockets.TcpClient
                    $iar = $sock.BeginConnect('127.0.0.1', [int]$bridgePort, $null, $null)
                    if ($iar.AsyncWaitHandle.WaitOne(1000) -and $sock.Connected) { $sock.EndConnect($iar); $bridgeReady = $true }
                } finally { if ($sock) { try { $sock.Close() } catch {} } }
            } catch { $bridgeReady = $false }
            if (-not $bridgeReady) {
                $bridgeLog = Join-Path $Repo 'logs\gm-ollama-bridge.log'
                try { New-Item -ItemType Directory -Path (Split-Path $bridgeLog) -Force | Out-Null } catch {}
                $null = Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $bridge, '-Port', [string]$bridgePort, '-Model', $localModel) -WorkingDirectory $Repo -WindowStyle Hidden -RedirectStandardError $bridgeLog -PassThru
                $deadline = (Get-Date).AddSeconds(15)
                while ((Get-Date) -lt $deadline -and -not $bridgeReady) {
                    Start-Sleep -Milliseconds 500
                    try {
                        $sock2 = $null
                        try {
                            $sock2 = New-Object System.Net.Sockets.TcpClient
                            $iar2 = $sock2.BeginConnect('127.0.0.1', [int]$bridgePort, $null, $null)
                            if ($iar2.AsyncWaitHandle.WaitOne(1000) -and $sock2.Connected) { $sock2.EndConnect($iar2); $bridgeReady = $true }
                        } finally { if ($sock2) { try { $sock2.Close() } catch {} } }
                    } catch { $bridgeReady = $false }
                }
            }
            if (-not $bridgeReady) {
                Write-Warning "Local bridge did not listen on :$bridgePort. The mode file is written; local semantic builds will degrade to AST-only in the daemon."
                exit 0
            }
            $apiBase = "http://127.0.0.1:$bridgePort/v1"
        }
        $runArgs = @('run', '.', '--provider', 'openai-compatible',
            '--api-base', $apiBase,
            '--model', $proxyModel, '--no-viz')
        # NEVER --update: gm's incremental mode replaces graph.json with only the
        # changed files' nodes (one touched file collapsed a 5423-node graph to 15).
        if (-not $after.On) { $runArgs += '--no-semantic' }
        $runArgs += '--no-report'
        # The key must never ride on the command line (Win32_Process.CommandLine is
        # world-readable); stage it in the child environment like the daemon does.
        $hadKey = Test-Path env:GRAPHENIUM_API_KEY
        $prevKey = $env:GRAPHENIUM_API_KEY
        try {
            if ($env:LLM_PROXY_API_KEY) { $env:GRAPHENIUM_API_KEY = $env:LLM_PROXY_API_KEY }
            elseif ($isLocalMode) { $env:GRAPHENIUM_API_KEY = 'ollama-local' }
            Write-Host ('Running a full gm rebuild now (semantic ' + $(if ($after.On) { 'ON' } else { 'OFF' }) + ')...')
            $p = Start-Process -FilePath $gmExe.Source -ArgumentList $runArgs `
                -WorkingDirectory $Repo -WindowStyle Hidden -PassThru -Wait
        } finally {
            if ($env:LLM_PROXY_API_KEY -or $isLocalMode) {
                if ($hadKey) { $env:GRAPHENIUM_API_KEY = $prevKey }
                else { Remove-Item env:GRAPHENIUM_API_KEY -ErrorAction SilentlyContinue }
            }
        }
        if ($p.ExitCode -ne 0) {
            Write-Warning "gm rebuild exited $($p.ExitCode). Check the graphenium pane / gm.log."
            exit 4
        }
        Write-Host 'Rebuild complete.'
    } finally {
        if ($held -and $mutex) {
            try { $mutex.ReleaseMutex() } catch {}
            try { $mutex.Dispose() } catch {}
        }
    }
}
exit 0

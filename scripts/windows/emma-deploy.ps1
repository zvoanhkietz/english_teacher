<#
.SYNOPSIS
  Redeploy Emma (compose.emma.yaml) when origin/main has moved. Safe to run every few minutes.

.DESCRIPTION
  Run in the deploy checkout (C:\emma\english by default), never in a checkout you edit: it only
  fast-forwards, and it resets to the previous commit when a deploy fails.
    1. nothing to do when the commit deployed last is origin/main and Emma answers /health
       (Emma running but silent twice in a row: the app is restarted)
    2. waits (exits, tries next time) while a lesson is going on: /health reports "lessons";
       asked again after the build, just before the restart. Commits pushed meanwhile are not
       deployed one by one: once nobody is in a lesson, the newest is.
       A commit message holding [force-deploy] (any commit since the one running) deploys at
       once, lessons or not: their devices reconnect when Emma is back.
    3. pull --ff-only, build, restart the app, wait for /health, remember the commit
    4. build or start fails: back to the previous commit, rebuilt and restarted; the failed
       commit is skipped until main moves past it
  State and log next to the checkout (C:\emma): deploy.log, deploy.ok (the commit running),
  deploy.failed, deploy.lock. Create deploy.paused to stop deploys (and restarts) for a while.
  scripts/windows/install-deploy-task.ps1 runs this every 3 minutes.

.EXAMPLE
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\windows\emma-deploy.ps1 -DryRun
#>
[CmdletBinding()]
param(
    [string]$RepoDir = '',  # default: the checkout holding this script (set below: PS 5.1 has
                            # no $PSScriptRoot while binding parameters)
    [string]$Branch = 'main',
    [int]$HealthTimeoutMinutes = 15,
    [string]$HealthUrl = 'http://127.0.0.1:8787/health',
    [switch]$DryRun
)

$ErrorActionPreference = 'Continue'  # native tools write progress to stderr; exit codes decide
Set-StrictMode -Version Latest
if (-not $RepoDir) { $RepoDir = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path }

$Compose = @('compose', '-f', 'compose.emma.yaml')
$StateDir = Split-Path $RepoDir -Parent
$LogPath = Join-Path $StateDir 'deploy.log'
$LockPath = Join-Path $StateDir 'deploy.lock'
$OkPath = Join-Path $StateDir 'deploy.ok'
$FailedPath = Join-Path $StateDir 'deploy.failed'
$SilentPath = Join-Path $StateDir 'deploy.silent'
$PausedPath = Join-Path $StateDir 'deploy.paused'
$MaxLogBytes = 5MB
$RetryFailedAfterMinutes = 60  # a commit that failed while Emma is down is tried again this late
$ForceMarker = '[force-deploy]'  # in a commit message: deploy even while lessons go on

function Write-DeployLog([string]$Message) {
    $line = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $Message
    Write-Host $line
    if ((Test-Path $LogPath) -and (Get-Item $LogPath).Length -gt $MaxLogBytes) {
        Move-Item $LogPath "$LogPath.1" -Force
    }
    Add-Content -Path $LogPath -Value $line -Encoding UTF8
}

# a tool's exit code and everything it printed (stderr too): for builds and logs
function Invoke-Tool([string]$File, [string[]]$ArgList) {
    $out = & $File @ArgList 2>&1 | ForEach-Object { "$_" }
    [pscustomobject]@{ Code = $LASTEXITCODE; Output = ($out -join "`n") }
}

# stdout only (warnings on stderr must not end up in a commit hash)
function Get-ToolOutput([string]$File, [string[]]$ArgList) {
    $out = & $File @ArgList 2>$null
    "$($out -join "`n")".Trim()
}

function Read-State([string]$Path) {
    if (Test-Path $Path) { return "$(Get-Content $Path -Raw)".Trim() }
    return ''
}

function Get-Tail([string]$Text, [int]$Lines = 15) {
    (($Text -split "`n") | Select-Object -Last $Lines) -join "`n"
}

function Get-Health {
    try {
        $h = Invoke-RestMethod -Uri $HealthUrl -TimeoutSec 5
        if ($h -is [pscustomobject] -and $h.PSObject.Properties['status']) { return $h }
    } catch { }
    return $null
}

function Get-LessonCount($Health) {
    if ($null -ne $Health -and $Health.PSObject.Properties['lessons']) { return [int]$Health.lessons }
    return 0
}

function Wait-Healthy([int]$Minutes) {
    $deadline = (Get-Date).AddMinutes($Minutes)
    while ((Get-Date) -lt $deadline) {
        $h = Get-Health
        if ($null -ne $h -and $h.status -eq 'ok') { return $true }
        Start-Sleep -Seconds 5
    }
    return $false
}

function Test-AppRunning {
    return (Get-ToolOutput 'docker' ($Compose + @('ps', '--status', 'running', '-q', 'app'))) -ne ''
}

function Short([string]$Sha) { if ($Sha.Length -ge 7) { $Sha.Substring(0, 7) } else { $Sha } }

# the newest commit in base..new whose message holds the force marker, or '' when none does
function Find-ForcedBy([string]$Base, [string]$New) {
    if ($Base -eq $New) { return '' }
    $hits = Get-ToolOutput 'git' @('log', '--format=%H', '--fixed-strings', "--grep=$ForceMarker", "$Base..$New")
    if (-not $hits) { return '' }
    return ($hits -split "`n")[0].Trim()
}

# build; unless -Force, give up (return 'busy') when a lesson started meanwhile; restart the app
# (it rejoins Caddy's network on its own); wait for /health
function Start-Emma([string]$Label, [switch]$Force) {
    $t = Get-Date
    $b = Invoke-Tool 'docker' ($Compose + @('build', 'app'))
    if ($b.Code -ne 0) {
        Write-DeployLog "$Label build failed:`n$(Get-Tail $b.Output)"
        return 'failed'
    }
    Write-DeployLog ("$Label built in {0:N1} min" -f ((Get-Date) - $t).TotalMinutes)
    $lessons = Get-LessonCount (Get-Health)
    if (-not $Force -and $lessons -gt 0) {
        Write-DeployLog "$lessons lesson(s) began during the build; restarting later"
        return 'busy'
    }
    $u = Invoke-Tool 'docker' ($Compose + @('up', '-d', 'caddy', 'app'))
    if ($u.Code -ne 0) {
        Write-DeployLog "$Label start failed:`n$(Get-Tail $u.Output)"
        return 'failed'
    }
    if (-not (Wait-Healthy $HealthTimeoutMinutes)) {
        $logs = Invoke-Tool 'docker' ($Compose + @('logs', '--tail', '30', 'app'))
        Write-DeployLog "$Label did not answer /health in $HealthTimeoutMinutes min:`n$($logs.Output)"
        return 'failed'
    }
    return 'ok'
}

# Emma deployed and running but silent: once may be a slow moment, twice in a row gets a restart
function Repair-Silent {
    if ($null -ne (Get-Health)) {
        Remove-Item $SilentPath -ErrorAction SilentlyContinue
        return 0
    }
    if (-not (Test-Path $SilentPath)) {
        Set-Content -Path $SilentPath -Value (Get-Date -Format o) -Encoding ASCII
        return 0
    }
    if ($DryRun) {
        Write-Host '[dry run] would restart the app: it does not answer /health'
        return 0
    }
    Write-DeployLog 'Emma is running but does not answer /health; restarting the app'
    Remove-Item $SilentPath -ErrorAction SilentlyContinue
    $null = Invoke-Tool 'docker' ($Compose + @('up', '-d', 'caddy'))
    $null = Invoke-Tool 'docker' ($Compose + @('restart', 'app'))
    return 0
}

function Invoke-Deploy {
    Set-Location $RepoDir
    if (Test-Path $PausedPath) { return 0 }
    if ((Invoke-Tool 'docker' @('info', '--format', '{{.ServerVersion}}')).Code -ne 0) {
        Write-DeployLog 'Docker is not running; trying again next time'
        return 1
    }
    $f = Invoke-Tool 'git' @('fetch', '--quiet', 'origin', $Branch)
    if ($f.Code -ne 0) {
        Write-DeployLog "git fetch failed:`n$($f.Output)"
        return 1
    }
    $old = Get-ToolOutput 'git' @('rev-parse', 'HEAD')
    $new = Get-ToolOutput 'git' @('rev-parse', "origin/$Branch")
    if ($old -notmatch '^[0-9a-f]{40}$' -or $new -notmatch '^[0-9a-f]{40}$') {
        Write-DeployLog "cannot read the commits (HEAD '$old', origin/$Branch '$new')"
        return 1
    }
    $running = Test-AppRunning
    $deployed = Read-State $OkPath
    if ($deployed -eq $new -and $old -eq $new -and $running) { return Repair-Silent }

    if ((Read-State $FailedPath) -eq $new) {
        if ($running) { return 0 }  # failed earlier and rolled back; waiting for a newer commit
        $age = (Get-Date) - (Get-Item $FailedPath).LastWriteTime
        if ($age.TotalMinutes -lt $RetryFailedAfterMinutes) { return 0 }
    }
    $current = Get-ToolOutput 'git' @('rev-parse', '--abbrev-ref', 'HEAD')
    if ($current -ne $Branch) {
        Write-DeployLog "checkout is on '$current', not '$Branch'; not deploying"
        return 1
    }
    $dirty = Get-ToolOutput 'git' @('status', '--porcelain', '--untracked-files=no')
    if ($dirty) {
        Write-DeployLog "checkout has local changes; not deploying:`n$dirty"
        return 1
    }
    $base = $deployed
    if ($base -notmatch '^[0-9a-f]{40}$') { $base = $old }
    $forcedBy = Find-ForcedBy $base $new
    $lessons = Get-LessonCount (Get-Health)
    if ($lessons -gt 0 -and -not $forcedBy) {
        Write-DeployLog "$lessons lesson(s) going on; deploying $(Short $new) later"
        return 0
    }

    $what = "deploying $(Short $old) -> $(Short $new)"
    if ($old -eq $new) { $what = "starting $(Short $new) (not running, or not deployed yet)" }
    if ($forcedBy) { $what += " (forced by $(Short $forcedBy), $lessons lesson(s) going on)" }
    if ($DryRun) {
        Write-Host "[dry run] would be $what"
        return 0
    }
    Write-DeployLog $what
    if ($old -ne $new) {
        $m = Invoke-Tool 'git' @('merge', '--ff-only', "origin/$Branch")
        if ($m.Code -ne 0) {
            Write-DeployLog "fast-forward failed:`n$($m.Output)"
            return 1
        }
    }
    $result = Start-Emma (Short $new) -Force:([bool]$forcedBy)
    if ($result -eq 'busy') { return 0 }  # HEAD is $new, deploy.ok is not: the next run restarts
    if ($result -eq 'ok') {
        Set-Content -Path $OkPath -Value $new -Encoding ASCII
        Remove-Item $FailedPath, $SilentPath -ErrorAction SilentlyContinue
        $null = Invoke-Tool 'docker' @('image', 'prune', '-f')  # the image this one replaced
        Write-DeployLog "ok: $(Short $new) is running"
        return 0
    }

    Set-Content -Path $FailedPath -Value $new -Encoding ASCII
    $back = $deployed
    if ($back -notmatch '^[0-9a-f]{40}$' -or $back -eq $new) { $back = $old }
    if ($back -eq $new) {
        Write-DeployLog "$(Short $new) does not start and there is no earlier commit to go back to"
        return 1
    }
    Write-DeployLog "rolling back to $(Short $back)"
    $null = Invoke-Tool 'git' @('reset', '--hard', $back)
    if ((Start-Emma "$(Short $back) (rollback)" -Force) -eq 'ok') {
        Set-Content -Path $OkPath -Value $back -Encoding ASCII
        Write-DeployLog "rolled back: $(Short $back) is running; $(Short $new) is skipped until main moves"
    } else {
        Write-DeployLog "ROLLBACK FAILED: Emma is down; $(Short $new) is tried again in $RetryFailedAfterMinutes min"
    }
    return 1
}

$lock = $null
try {
    $lock = [System.IO.File]::Open($LockPath, 'OpenOrCreate', 'ReadWrite', 'None')
} catch [System.IO.IOException] {
    exit 0  # another run (or an import) holds the lock
} catch {
    Write-DeployLog "cannot open the lock $LockPath`: $_"
    exit 1
}
try {
    exit (Invoke-Deploy)
} catch {
    Write-DeployLog "unexpected error: $_"
    exit 1
} finally {
    $lock.Dispose()
}

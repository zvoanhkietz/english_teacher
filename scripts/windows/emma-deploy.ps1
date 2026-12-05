<#
.SYNOPSIS
  Redeploy Emma (compose.emma.yaml) when origin/main has moved. Safe to run every few minutes.

.DESCRIPTION
  Run in the deploy checkout (C:\emma\english by default), never in a checkout you edit: it only
  fast-forwards, and it resets to the previous commit when a deploy fails.
  Emma is four services (compose.emma.yaml): web, speech, caddy, app. Only those a commit
  changed are built and restarted. What a service is made of is the list in
  deploy/<service>.Dockerfile.dockerignore (caddy: deploy/Caddyfile, deploy/offline.html);
  compose.emma.yaml counts for all of them. A commit that touches none of it (tests, README)
  restarts nothing.
    1. nothing to do when the commit deployed last is origin/main and Emma answers /health
       (the app running but silent twice in a row: it is restarted)
    2. only the web app changed: built and published at once, lessons or not. Nothing
       restarts; pages already open keep working, a reload gets the new one.
    3. anything else waits (exits, tries next time) while a lesson is going on: /health reports
       "lessons"; asked again after the build, just before the restart. Commits pushed
       meanwhile are not deployed one by one: once nobody is in a lesson, the newest is.
       A commit message with a line ending in [force-deploy] (any commit since the one
       running) deploys at once, lessons or not: their devices reconnect when Emma is back.
    4. pull --ff-only, build what changed, restart it (web, speech, caddy, app in that order),
       wait for /health, remember the commit
    5. build or start fails: back to the previous commit, the same services rebuilt and
       restarted; the failed commit is skipped until main moves past it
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
# ...only where a line ends with it (the subject's end, or a line of its own): a message that
# talks about the marker in prose ("[force-deploy]. Coming from...") does not force anything
$ForcePattern = '\[force-deploy\][[:space:]]*$'
$Services = @('web', 'speech', 'caddy', 'app')  # the order they are restarted in
$Built = @('web', 'speech', 'app')              # those with an image of their own
$Servers = @('speech', 'caddy', 'app')          # those that keep running (web is a job)
$ComposeFile = 'compose.emma.yaml'
$ShaPattern = '^[0-9a-f]{40}$'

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

# what the app says of the speech service: 'ok', 'down', 'mismatch'. An app from before the
# split says nothing: 'ok'
function Get-SpeechState($Health) {
    if ($null -eq $Health) { return '' }
    if ($Health.PSObject.Properties['speech']) { return [string]$Health.speech }
    return 'ok'
}

function Wait-Healthy([int]$Minutes, [bool]$WithSpeech) {
    $deadline = (Get-Date).AddMinutes($Minutes)
    while ((Get-Date) -lt $deadline) {
        $h = Get-Health
        if ($null -ne $h -and $h.status -eq 'ok') {
            if (-not $WithSpeech -or (Get-SpeechState $h) -eq 'ok') { return $true }
        }
        Start-Sleep -Seconds 5
    }
    return $false
}

function Get-ContainerId([string]$Service) {
    return Get-ToolOutput 'docker' ($Compose + @('ps', '--status', 'running', '-q', $Service))
}

function Get-Stopped {
    return @($Servers | Where-Object { -not (Get-ContainerId $_) })
}

# ---- what a service is made of, at a commit ----
# The paths its image is given and those taken back out: the lines of its ignore file
# (`!path` gives, a plain `path` takes out; server/tests/unit/test_service_boundaries.py keeps
# them to that). $null when the commit has no such list (a commit from before the split).
function Get-ServicePaths([string]$Commit, [string]$Service) {
    if ($Service -eq 'caddy') {
        return [pscustomobject]@{ Given = @('deploy/Caddyfile', 'deploy/offline.html'); Taken = @() }
    }
    $list = "deploy/$Service.Dockerfile.dockerignore"
    $text = Invoke-Tool 'git' @('show', "${Commit}:$list")
    if ($text.Code -ne 0) { return $null }
    $given = @("deploy/$Service.Dockerfile", $list)
    $taken = @()
    foreach ($raw in ($text.Output -split "`n")) {
        $line = $raw.Trim()
        if (-not $line -or $line.StartsWith('#') -or $line.Contains('*')) { continue }
        if ($line.StartsWith('!')) { $given += $line.Substring(1) } else { $taken += $line }
    }
    return [pscustomobject]@{ Given = $given; Taken = $taken }
}

function Test-Under([string]$Path, [string[]]$Roots) {
    foreach ($root in $Roots) {
        if ($Path -eq $root -or $Path.StartsWith("$root/")) { return $true }
    }
    return $false
}

# One hash for all the files a service is made of at a commit (git's own content hashes, so
# nothing is checked out and no file is read). '' when the commit has no list for the service.
function Get-InputsHash([string]$Commit, [string]$Service) {
    $paths = Get-ServicePaths $Commit $Service
    if ($null -eq $paths) { return '' }
    $tree = Get-ToolOutput 'git' (@('ls-tree', '-r', $Commit, '--', $ComposeFile) + $paths.Given)
    $kept = @()
    foreach ($entry in ($tree -split "`n")) {
        $parts = $entry.Trim() -split "`t", 2
        if ($parts.Count -ne 2) { continue }
        if (Test-Under $parts[1] $paths.Taken) { continue }
        $kept += $entry.Trim()
    }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes(($kept -join "`n"))
        return ([System.BitConverter]::ToString($sha.ComputeHash($bytes)) -replace '-', '').ToLower()
    } finally {
        $sha.Dispose()
    }
}

# the services that are not made of the same files at the two commits
function Get-Changed([string]$Base, [string]$New) {
    if ($Base -notmatch $ShaPattern) { return $Services }  # nothing deployed yet: all of them
    if ($Base -eq $New) { return @() }
    return @($Services | Where-Object {
        $before = Get-InputsHash $Base $_
        $after = Get-InputsHash $New $_
        (-not $before) -or ($before -ne $after)
    })
}

function Format-Services([string[]]$Names) {
    $untouched = @($Services | Where-Object { $Names -notcontains $_ })
    $text = $Names -join ', '
    if ($untouched.Count -gt 0) { $text += " ($($untouched -join ', ') untouched)" }
    return $text
}

# the checkout is at a commit from before the split (one image held everything)
function Test-OneImage {
    return -not (Test-Path (Join-Path $RepoDir 'deploy\app.Dockerfile'))
}

function Short([string]$Sha) { if ($Sha.Length -ge 7) { $Sha.Substring(0, 7) } else { $Sha } }

# the newest commit in base..new whose message holds the force marker, or '' when none does
function Find-ForcedBy([string]$Base, [string]$New) {
    if ($Base -eq $New) { return '' }
    $hits = Get-ToolOutput 'git' @('log', '--format=%H', '--extended-regexp', "--grep=$ForcePattern", "$Base..$New")
    if (-not $hits) { return '' }
    return ($hits -split "`n")[0].Trim()
}

# Publish the web app: the job copies the build into the volume Caddy serves and exits. Run in
# the foreground so that its exit code is known.
function Publish-Web([string]$Label) {
    $p = Invoke-Tool 'docker' ($Compose + @('run', '--rm', '--no-deps', '-T', 'web'))
    if ($p.Code -ne 0) {
        Write-DeployLog "$Label web publish failed:`n$(Get-Tail $p.Output)"
        return $false
    }
    return $true
}

# The checkout is at a commit from before the split: one image, the app holds the models. Only
# reached when the first deploy of the split fails and is rolled back. --remove-orphans stops
# the speech service, whose models would not fit on the card next to the app's.
function Start-OneImage([string]$Label) {
    $b = Invoke-Tool 'docker' ($Compose + @('build', 'app'))
    if ($b.Code -ne 0) {
        Write-DeployLog "$Label build failed:`n$(Get-Tail $b.Output)"
        return 'failed'
    }
    $u = Invoke-Tool 'docker' ($Compose + @('up', '-d', '--remove-orphans', 'caddy', 'app'))
    if ($u.Code -ne 0) {
        Write-DeployLog "$Label start failed:`n$(Get-Tail $u.Output)"
        return 'failed'
    }
    if (-not (Wait-Healthy $HealthTimeoutMinutes $false)) { return 'failed' }
    return 'ok'
}

# Build the services in $Need; unless -Force, give up (return 'busy') when a lesson started
# meanwhile and something other than the web app is to restart; restart them in order; wait
# for /health. $Changed: those whose files changed (the others in $Need are only stopped).
# -StopAppFirst: the app that runs is the one image of before the split and holds the models;
# the card has no room for a second set, so it is stopped before the speech service loads them.
function Start-Emma([string]$Label, [string[]]$Need, [string[]]$Changed, [switch]$Force, [switch]$StopAppFirst) {
    if (Test-OneImage) { return Start-OneImage $Label }
    $t = Get-Date
    $toBuild = @($Built | Where-Object { $Need -contains $_ })
    if ($toBuild.Count -gt 0) {
        $b = Invoke-Tool 'docker' ($Compose + @('build') + $toBuild)
        if ($b.Code -ne 0) {
            Write-DeployLog "$Label build failed:`n$(Get-Tail $b.Output)"
            return 'failed'
        }
        Write-DeployLog ("$Label built $($toBuild -join ', ') in {0:N1} min" -f ((Get-Date) - $t).TotalMinutes)
    }
    $restarts = @($Need | Where-Object { $_ -ne 'web' })
    $lessons = Get-LessonCount (Get-Health)
    if (-not $Force -and $restarts.Count -gt 0 -and $lessons -gt 0) {
        Write-DeployLog "$lessons lesson(s) began during the build; restarting later"
        return 'busy'
    }
    if ($StopAppFirst -and (Get-ContainerId 'app')) {
        Write-DeployLog "$Label the app that runs holds the models; stopping it before the speech service loads them"
        $null = Invoke-Tool 'docker' ($Compose + @('stop', 'app'))
    }
    if ($Need -contains 'web') {
        if (-not (Publish-Web $Label)) { return 'failed' }
    }
    $caddyBefore = Get-ContainerId 'caddy'
    foreach ($service in @('speech', 'caddy', 'app')) {
        $up = @('up', '-d', '--no-deps')
        if ($service -eq 'caddy') {
            if ($Need -notcontains 'caddy') { continue }
            # its config is a mounted file: only a new container reads a new one
            if ($Changed -contains 'caddy') { $up += '--force-recreate' }
        } elseif ($service -eq 'app') {
            # the app lives in Caddy's network: a new Caddy container needs a new app container
            $caddyNow = Get-ContainerId 'caddy'
            if ($caddyNow -ne $caddyBefore) {
                $up += '--force-recreate'
            } elseif ($Need -notcontains 'app') {
                continue
            }
        } elseif ($Need -notcontains $service) { continue }
        $u = Invoke-Tool 'docker' ($Compose + $up + @($service))
        if ($u.Code -ne 0) {
            Write-DeployLog "$Label start of $service failed:`n$(Get-Tail $u.Output)"
            return 'failed'
        }
    }
    if ($restarts.Count -eq 0) { return 'ok' }  # only the web app: nothing restarted
    if (-not (Wait-Healthy $HealthTimeoutMinutes ($Need -contains 'speech'))) {
        $logs = Invoke-Tool 'docker' ($Compose + @('logs', '--tail', '30', 'app', 'speech'))
        Write-DeployLog "$Label did not answer /health in $HealthTimeoutMinutes min:`n$($logs.Output)"
        return 'failed'
    }
    return 'ok'
}

# Emma deployed and running but silent: once may be a slow moment, twice in a row gets a restart
function Repair-Silent {
    $h = Get-Health
    if ($null -ne $h) {
        Remove-Item $SilentPath -ErrorAction SilentlyContinue
        return Repair-Speech $h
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

# The app answers but cannot reach the speech service, and Docker's own check of that service
# (deploy/speech.Dockerfile, after the 15 minutes it is given to load its models) says it does
# not answer either: restart it. Nobody can be in a lesson without it.
function Repair-Speech($Health) {
    if ((Get-SpeechState $Health) -ne 'down') { return 0 }
    $id = Get-ContainerId 'speech'
    if (-not $id) { return 0 }
    $state = Get-ToolOutput 'docker' @('inspect', '--format', '{{if .State.Health}}{{.State.Health.Status}}{{end}}', $id)
    if ($state -ne 'unhealthy') { return 0 }  # 'starting': still loading its models
    if ($DryRun) {
        Write-Host '[dry run] would restart the speech service: it does not answer'
        return 0
    }
    Write-DeployLog 'the speech service does not answer; restarting it'
    $null = Invoke-Tool 'docker' ($Compose + @('restart', 'speech'))
    return 0
}

# Something of the commit that runs is stopped (a rollback that failed, Docker restarted) while
# the newest commit is one that failed and waits its hour: start what stopped again, as it is.
function Restore-Stopped([string[]]$Stopped) {
    $names = $Stopped -join ', '
    if ($DryRun) {
        Write-Host "[dry run] would start again: $names"
        return 0
    }
    Write-DeployLog "$names stopped; starting again (the commit that failed waits)"
    if ((Start-Emma 'restart' $Stopped @() -Force) -eq 'ok') { return 0 }
    return 1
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
    if ($old -notmatch $ShaPattern -or $new -notmatch $ShaPattern) {
        Write-DeployLog "cannot read the commits (HEAD '$old', origin/$Branch '$new')"
        return 1
    }
    $stopped = @(Get-Stopped)  # @(): a function hands back one name as a string, none as $null
    $deployed = Read-State $OkPath
    if ($deployed -eq $new -and $old -eq $new -and $stopped.Count -eq 0) { return Repair-Silent }

    if ((Read-State $FailedPath) -eq $new) {
        if ($stopped.Count -eq 0) { return 0 }  # failed earlier and rolled back; waiting for a newer commit
        $age = (Get-Date) - (Get-Item $FailedPath).LastWriteTime
        if ($age.TotalMinutes -lt $RetryFailedAfterMinutes) {
            if ($old -eq $deployed) { return Restore-Stopped $stopped }
            return 0
        }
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
    if ($base -notmatch $ShaPattern) { $base = $old }
    # what changed since the commit that runs (all of it when no deploy was ever recorded),
    # and what is not running
    $changed = @(Get-Changed $deployed $new)
    $need = @($Services | Where-Object { $changed -contains $_ -or $stopped -contains $_ })
    if ($changed -contains 'caddy' -and $need -notcontains 'app') { $need += 'app' }  # one network
    $restarts = @($need | Where-Object { $_ -ne 'web' })
    # the commit that runs is from before the split (it has no list of what the app is made of)
    $oneImage = ($deployed -match $ShaPattern) -and -not (Get-InputsHash $deployed 'app')
    $forcedBy = Find-ForcedBy $base $new
    $lessons = Get-LessonCount (Get-Health)
    if ($restarts.Count -gt 0 -and $lessons -gt 0 -and -not $forcedBy) {
        Write-DeployLog "$lessons lesson(s) going on; deploying $(Short $new) later ($(Format-Services $need))"
        return 0
    }

    $what = "deploying $(Short $old) -> $(Short $new)"
    if ($old -eq $new) { $what = "starting $(Short $new) (not running, or not deployed yet)" }
    if ($need.Count -eq 0) { $what += ': nothing to restart' } else { $what += ": $(Format-Services $need)" }
    if ($forcedBy -and $restarts.Count -gt 0) { $what += " (forced by $(Short $forcedBy), $lessons lesson(s) going on)" }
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
    if ($need.Count -eq 0) {  # tests, documents: the commit is recorded, nothing is touched
        Set-Content -Path $OkPath -Value $new -Encoding ASCII
        Remove-Item $FailedPath -ErrorAction SilentlyContinue
        return 0
    }
    $result = Start-Emma (Short $new) $need $changed -Force:([bool]$forcedBy) -StopAppFirst:$oneImage
    if ($result -eq 'busy') { return 0 }  # HEAD is $new, deploy.ok is not: the next run restarts
    if ($result -eq 'ok') {
        Set-Content -Path $OkPath -Value $new -Encoding ASCII
        Remove-Item $FailedPath, $SilentPath -ErrorAction SilentlyContinue
        $null = Invoke-Tool 'docker' @('image', 'prune', '-f')  # the images these replaced
        Write-DeployLog "ok: $(Short $new) is running ($(Format-Services $need))"
        return 0
    }

    Set-Content -Path $FailedPath -Value $new -Encoding ASCII
    $back = $deployed
    if ($back -notmatch $ShaPattern -or $back -eq $new) { $back = $old }
    if ($back -eq $new) {
        Write-DeployLog "$(Short $new) does not start and there is no earlier commit to go back to"
        return 1
    }
    Write-DeployLog "rolling back to $(Short $back)"
    $null = Invoke-Tool 'git' @('reset', '--hard', $back)
    # the same services again, as they were (a service the failed start left stopped too)
    $stoppedNow = @(Get-Stopped)
    $again = @($Services | Where-Object { $need -contains $_ -or $stoppedNow -contains $_ })
    if ((Start-Emma "$(Short $back) (rollback)" $again $changed -Force) -eq 'ok') {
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

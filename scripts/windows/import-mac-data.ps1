<#
.SYNOPSIS
  Put the Mac's tutor.db into the Docker volume of the Windows box (compose.emma.yaml).

.DESCRIPTION
  -From is the archive made on the Mac (emma-move.7z, asks for its password), or a folder holding
  tutor.db or data\tutor.db. Emma is stopped while the file is copied, then started again.
  The database the volume had is kept as tutor.db.before-import-<time>; the stale -wal/-shm files
  are removed so they cannot mix into the copied one. .env is copied only when the checkout has
  none. The deploy lock (deploy.lock next to the checkout) is held throughout, so the auto-deploy
  task cannot start Emma while the file is being copied.
  Ends with an integrity check and the number of profiles: compare it with the Mac's.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\windows\import-mac-data.ps1 -From C:\emma\emma-move.7z
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$From,
    [string]$SevenZip = 'C:\Program Files\7-Zip\7z.exe'
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$compose = @('compose', '-f', (Join-Path $repo 'compose.emma.yaml'))

function Invoke-Checked([string]$File, [string[]]$ArgList) {
    & $File @ArgList
    if ($LASTEXITCODE -ne 0) { throw "$File $($ArgList -join ' ') failed ($LASTEXITCODE)" }
}

$source = $From
if ((Test-Path $From -PathType Leaf) -and $From -like '*.7z') {
    $source = Join-Path (Split-Path $From -Parent) 'move'
    if (Test-Path $source) { throw "$source already exists: remove it or pass it as -From" }
    Invoke-Checked $SevenZip @('x', $From, "-o$source")
}
$db = @((Join-Path $source 'data\tutor.db'), (Join-Path $source 'tutor.db')) |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $db) { throw "no tutor.db in $source or $source\data" }
$dbDir = Split-Path $db -Parent

$envFile = Join-Path $repo '.env'
$movedEnv = Join-Path $source '.env'
if ((Test-Path $movedEnv) -and -not (Test-Path $envFile)) {
    Copy-Item $movedEnv $envFile
    Write-Host 'Copied .env from the archive.'
} elseif (Test-Path $movedEnv) {
    Write-Host ".env already exists; left as it is (the Mac's is in $movedEnv)."
}

$lockPath = Join-Path (Split-Path $repo -Parent) 'deploy.lock'
try {
    $lock = [System.IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None')
} catch [System.IO.IOException] {
    throw 'A deploy is running (deploy.lock is held); try again in a few minutes'
}
try {
    Write-Host 'Stopping Emma...'
    Invoke-Checked 'docker' ($compose + @('stop', 'app'))
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $copy = "set -e; if [ -f /d/tutor.db ]; then mv /d/tutor.db /d/tutor.db.before-import-$stamp; fi; " +
            'rm -f /d/tutor.db-wal /d/tutor.db-shm; cp /s/tutor.db /d/tutor.db; ls -la /d'
    Invoke-Checked 'docker' @('run', '--rm', '-v', 'emma_emma-data:/d', '-v', "${dbDir}:/s:ro", 'alpine', 'sh', '-c', $copy)
    Write-Host 'Starting Emma...'
    Invoke-Checked 'docker' ($compose + @('up', '-d', 'caddy', 'app'))
} finally {
    $lock.Dispose()
}
$check = "import sqlite3; c = sqlite3.connect('/app/data/tutor.db'); " +
         "print('integrity:', c.execute('PRAGMA integrity_check').fetchone()[0]); " +
         "print('profiles:', c.execute('SELECT count(*) FROM profiles').fetchone()[0])"
Invoke-Checked 'docker' ($compose + @('exec', 'app', '/app/server/.venv/bin/python', '-c', $check))
Write-Host 'integrity must be ok and profiles must match the Mac. Then delete the archive and the move folder.'

<#
.SYNOPSIS
  Register (or remove) the Windows scheduled task that runs emma-deploy.ps1 every few minutes.

.DESCRIPTION
  Run once, in an elevated PowerShell, from the deploy checkout (C:\emma\english):
    powershell -ExecutionPolicy Bypass -File scripts\windows\install-deploy-task.ps1
    powershell -ExecutionPolicy Bypass -File scripts\windows\install-deploy-task.ps1 -Uninstall
  -Branch picks the branch it follows (default main); the checkout must be on that branch.
  Running it again replaces the task, e.g. to move from a feature branch to main.
  The task runs as you without a window (S4U logon: no password stored, nothing pops up), never
  twice at once. Docker Desktop must start when you sign in (Settings > General); while it is not
  running, each run only logs that and tries again next time.
#>
[CmdletBinding()]
param(
    [int]$EveryMinutes = 3,
    [string]$Branch = 'main',
    [string]$TaskName = 'Emma auto-deploy',
    [switch]$Uninstall
)

$ErrorActionPreference = 'Stop'

if ($Uninstall) {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
    Write-Host "Removed '$TaskName'."
    return
}

$script = Join-Path $PSScriptRoot 'emma-deploy.ps1'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -WorkingDirectory $repo `
    -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File `"$script`" -Branch $Branch"
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) `
    -RepetitionInterval (New-TimeSpan -Minutes $EveryMinutes)
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
$current = (git -C $repo rev-parse --abbrev-ref HEAD).Trim()
if ($current -ne $Branch) {
    Write-Warning "The checkout is on '$current', not '$Branch': deploys stop until you run git switch $Branch"
}
Write-Host "Registered '$TaskName': every $EveryMinutes min, deploying origin/$Branch in $repo as $user."
Write-Host "Log: $(Join-Path (Split-Path $repo -Parent) 'deploy.log')"

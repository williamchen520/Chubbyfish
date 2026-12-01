#requires -Version 5.1
<#
  Register/update the daily experiment export task for the current Windows user.

  Run:
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install_daily_export_task.ps1

  Default: every day at 23:55 local time. No elevation is required for a
  current-user interactive task; if Windows policy rejects it, use Task Scheduler
  manually with the same command.
#>
$ErrorActionPreference = 'Stop'
$root = 'D:\Chubbyfish'
$script = Join-Path $root 'scripts\daily_export.ps1'
$taskName = 'Chubbyfish Daily Experiment Export'
$time = '23:55'

if (-not (Test-Path $script)) {
  throw "missing daily export script: $script"
}

$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$action = New-ScheduledTaskAction `
  -Execute $powershell `
  -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`""

$trigger = New-ScheduledTaskTrigger -Daily -At $time
$settings = New-ScheduledTaskSettingsSet `
  -StartWhenAvailable `
  -MultipleInstances IgnoreNew `
  -ExecutionTimeLimit (New-TimeSpan -Minutes 15)

$principal = New-ScheduledTaskPrincipal `
  -UserId "$env:USERDOMAIN\$env:USERNAME" `
  -LogonType Interactive `
  -RunLevel Limited

Register-ScheduledTask `
  -TaskName $taskName `
  -Action $action `
  -Trigger $trigger `
  -Settings $settings `
  -Principal $principal `
  -Description 'Export Chubbyfish experiment data and keep a daily snapshot.' `
  -Force | Out-Null

Write-Host "registered: $taskName"
Write-Host "schedule: daily at $time"
Write-Host "command:  $powershell -File `"$script`""

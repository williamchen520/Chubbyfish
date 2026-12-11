#requires -Version 5.1
<#
  Register/update a three-day code curator task for the current Windows user.

  Run:
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts\install_code_curator_task.ps1

  The script does not run the curator now; it only registers the task.
#>
param(
  [string]$Python = 'C:\Users\kokomi\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe',
  [string]$Config = 'D:\Chubbyfish\docs\code_curator.example.json',
  [string]$Root = 'D:\Chubbyfish',
  [string]$TaskName = 'Chubbyfish Code Curator',
  [string]$At = '09:00'
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path $Python)) { throw "missing python: $Python" }
if (-not (Test-Path $Config)) { throw "missing config: $Config" }

$wrapper = Join-Path $Root 'scripts\run_code_curator.ps1'
if (-not (Test-Path $wrapper)) { throw "missing wrapper: $wrapper" }

$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$action = New-ScheduledTaskAction `
  -Execute $powershell `
  -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$wrapper`" -Python `"$Python`" -Config `"$Config`" -Root `"$Root`"" `
  -WorkingDirectory $Root

$trigger = New-ScheduledTaskTrigger -Daily -At $At -DaysInterval 3
$settings = New-ScheduledTaskSettingsSet `
  -StartWhenAvailable `
  -MultipleInstances IgnoreNew `
  -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

$principal = New-ScheduledTaskPrincipal `
  -UserId "$env:USERDOMAIN\$env:USERNAME" `
  -LogonType Interactive `
  -RunLevel Limited

Register-ScheduledTask `
  -TaskName $TaskName `
  -Action $action `
  -Trigger $trigger `
  -Settings $settings `
  -Principal $principal `
  -Description 'Run the bounded GitHub/Zenodo code curator every three days.' `
  -Force | Out-Null

Write-Host "registered: $TaskName"
Write-Host "schedule: every 3 days at $At"
Write-Host "command:  $wrapper"

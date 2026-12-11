#requires -Version 5.1
<#
  Run the code curator once for a scheduled task.

  The GitHub token is read from a local file into the process environment only.
  It is never written to the database or printed.
#>
param(
  [string]$Python = 'C:\Users\kokomi\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe',
  [string]$Config = 'D:\Chubbyfish\docs\code_curator.example.json',
  [string]$Root = 'D:\Chubbyfish',
  [string]$TokenFile = "$env:USERPROFILE\.dsh\chubbyfish\github.token"
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path $Python)) { throw "missing python: $Python" }
if (-not (Test-Path $Config)) { throw "missing config: $Config" }
if (Test-Path $TokenFile) {
  $env:GITHUB_TOKEN = (Get-Content $TokenFile -Raw).Trim()
}
Push-Location $Root
try {
  & $Python -m service.code_curator --config $Config --once
  exit $LASTEXITCODE
} finally {
  Pop-Location
}

#requires -Version 5.1
<#
  Daily experiment export + immutable daily snapshot.

  Run manually:
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts\daily_export.ps1

  This script only reads experiment inputs and writes under out/experiment/.
  It never modifies engine code, config, memory or session state.
#>
$ErrorActionPreference = 'Stop'
$root = 'D:\Chubbyfish'
$outDir = Join-Path $root 'out\experiment'
$log = Join-Path $outDir 'export.log'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null

function Write-Log([string]$Message) {
  $line = '{0} {1}' -f (Get-Date).ToString('s'), $Message
  Add-Content -Path $log -Value $line -Encoding UTF8
  Write-Host $line
}

function Find-Python {
  if ($env:CHUBBYFISH_PYTHON -and (Test-Path $env:CHUBBYFISH_PYTHON)) {
    return $env:CHUBBYFISH_PYTHON
  }
  $venv = Join-Path $root '.venv\Scripts\python.exe'
  if (Test-Path $venv) { return $venv }
  $command = Get-Command python -ErrorAction SilentlyContinue
  if ($command) { return $command.Source }
  $dshRoot = Join-Path $env:USERPROFILE '.dsh\dsh-runtimes'
  if (Test-Path $dshRoot) {
    $found = Get-ChildItem $dshRoot -Filter python.exe -Recurse -ErrorAction SilentlyContinue |
      Select-Object -First 1
    if ($found) { return $found.FullName }
  }
  return $null
}

$python = Find-Python
if (-not $python) {
  Write-Log 'ERROR: python not found; set CHUBBYFISH_PYTHON'
  exit 1
}

try {
  Set-Location $root
  Write-Log "export start python=$python"
  $exportOutput = & $python 'scripts\export_experiment.py' 2>&1
  foreach ($line in @($exportOutput)) {
    Add-Content -Path $log -Value $line -Encoding UTF8
    Write-Host $line
  }
  if ($LASTEXITCODE -ne 0) {
    throw "export_experiment.py exited $LASTEXITCODE"
  }

  $stamp = Get-Date -Format 'yyyy-MM-dd'
  $snap = Join-Path $outDir "snapshots\$stamp"
  New-Item -ItemType Directory -Force -Path $snap | Out-Null

  foreach ($name in @('decisions.csv', 'events.csv', 'daily.csv', 'summary.json')) {
    $src = Join-Path $outDir $name
    if (Test-Path $src) { Copy-Item $src (Join-Path $snap $name) -Force }
  }
  foreach ($name in @('plugin_audit.jsonl', 'mao_events.jsonl')) {
    $src = Join-Path $root "out\$name"
    if (Test-Path $src) { Copy-Item $src (Join-Path $snap $name) -Force }
  }
  foreach ($name in @('manifest.json', 'daily_survey.csv')) {
    $src = Join-Path $root "experiments\$name"
    if (Test-Path $src) { Copy-Item $src (Join-Path $snap $name) -Force }
  }

  Write-Log "export ok snapshot=$snap"
  exit 0
} catch {
  Write-Log "ERROR: $($_.Exception.Message)"
  exit 1
}

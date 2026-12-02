param(
  [string]$Python = "C:\Users\kokomi\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe",
  [string]$Root = "D:\Chubbyfish",
  [string]$SensoryRoot = "D:\Sensory",
  [string]$ProcessConfig = "D:\Sensory\contracts\plugin_processes.json",
  [switch]$Stop,
  [switch]$NoWait,
  [switch]$NoMonitor,
  [switch]$OpenMonitor
)

$ErrorActionPreference = "Stop"
$StackDir = Join-Path $Root "out\stack"
New-Item -ItemType Directory -Force -Path $StackDir | Out-Null

function Test-Port([int]$Port) {
  return [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

function Read-Pid([string]$Name) {
  $file = Join-Path $StackDir ("{0}.pid" -f $Name)
  if (-not (Test-Path $file)) { return 0 }
  try { return [int](Get-Content $file -Raw).Trim() } catch { return 0 }
}

function Stop-Stack {
  $daemonPid = Read-Pid "plugin-daemon"
  if ($daemonPid -gt 0) {
    Stop-Process -Id $daemonPid -Force -ErrorAction SilentlyContinue
    Write-Host "stopped plugin-daemon pid=$daemonPid"
  }
  foreach ($name in @("monitor", "sidecar", "observation-host")) {
    $pidValue = Read-Pid $name
    if ($pidValue -gt 0) {
      Stop-Process -Id $pidValue -Force -ErrorAction SilentlyContinue
      Write-Host "stopped $name pid=$pidValue"
    }
  }
  foreach ($port in @(8780, 8770, 8767, 8765)) {
    $conn = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($conn) {
      Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
      Write-Host "stopped port $port pid=$($conn.OwningProcess)"
    }
  }
  Remove-Item (Join-Path $StackDir "*.pid") -Force -ErrorAction SilentlyContinue
  Write-Host "stack stopped"
}

if ($Stop) {
  Stop-Stack
  exit 0
}

function Start-ProcessTracked {
  param(
    [string]$Name,
    [string]$ArgumentLine,
    [string]$WorkingDirectory
  )
  $out = Join-Path $StackDir ("{0}.out.log" -f $Name)
  $err = Join-Path $StackDir ("{0}.err.log" -f $Name)
  $process = Start-Process -FilePath $Python -ArgumentList $ArgumentLine `
    -WorkingDirectory $WorkingDirectory -WindowStyle Hidden `
    -RedirectStandardOutput $out -RedirectStandardError $err -PassThru
  Set-Content -Path (Join-Path $StackDir ("{0}.pid" -f $Name)) -Value $process.Id
  Write-Host "started $Name pid=$($process.Id)"
}

if (-not (Test-Path $Python)) {
  throw "python not found: $Python"
}
if (-not (Test-Path $ProcessConfig)) {
  throw "process config not found: $ProcessConfig"
}

if (-not (Test-Port 8767)) {
  Start-ProcessTracked "observation-host" "-m service.plugin_host --port 8767" $Root
} else {
  Write-Host "observation-host already up on 8767"
}

if (-not (Test-Port 8765)) {
  Start-ProcessTracked "sidecar" "-m service.app --port 8765 --db out/plugin_sessions.db --audit out/plugin_audit.jsonl --observation-host http://127.0.0.1:8767 --observation-timeout-s 1.5" $Root
} else {
  Write-Host "sidecar already up on 8765"
}

if (-not (Test-Port 8770)) {
  Start-ProcessTracked "plugin-daemon" "scripts\plugin_daemon.py --config `"$ProcessConfig`" --state out\plugin_daemon.json --interval 10" $Root
} else {
  Write-Host "plugin server already up on 8770"
}

if (-not $NoMonitor -and -not (Test-Port 8780)) {
  Start-ProcessTracked "monitor" "-m integrations.monitor.server --port 8780 --session-id pet:main --personality chubby_ab" $Root
} elseif (-not $NoMonitor) {
  Write-Host "monitor already up on 8780"
}

if (-not $NoWait) {
  Start-Sleep -Seconds 3
  if (-not ((Test-Port 8765) -and (Test-Port 8767) -and (Test-Port 8770))) {
    throw "stack did not become ready within 3s; check out/stack logs"
  }
}

$daemon = $null
try { $daemon = Get-Content (Join-Path $Root "out\plugin_daemon.json") -Raw | ConvertFrom-Json } catch {}

Write-Host ""
Write-Host "stack ready"
$portsText = if (-not $NoMonitor) { "8765 / 8767 / 8770 / 8780" } else { "8765 / 8767 / 8770" }
Write-Host ("ports: {0}" -f $portsText)
if ($daemon) {
  foreach ($p in $daemon.processes.plugins) {
    Write-Host ("plugin: {0} state={1} pid={2}" -f $p.plugin_id, $p.state, $p.pid)
  }
}
Write-Host ("logs: {0}" -f $StackDir)

if ($OpenMonitor) {
  $edge = "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
  if (-not (Test-Path $edge)) { $edge = "C:\Program Files\Microsoft\Edge\Application\msedge.exe" }
  if (Test-Path $edge) {
    Start-Process -FilePath $edge -ArgumentList '--app=http://127.0.0.1:8780/','--window-size=1440,960'
    Write-Host "monitor window opened"
  } else {
    Write-Host "monitor: open http://127.0.0.1:8780/ manually"
  }
}

exit 0

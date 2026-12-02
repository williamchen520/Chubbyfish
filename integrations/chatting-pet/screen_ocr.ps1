param(
  [string]$Language = "zh-Hans-CN",
  [string]$OutFile = ""
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
Add-Type -AssemblyName System.Drawing

$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Storage.FileAccessMode, Windows.Storage, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType = WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]

function Await($Operation, $ResultType) {
  $asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq "IAsyncOperation``1"
  } | Select-Object -First 1
  if (-not $asTask) { throw "AsTask not found" }
  $task = $asTask.MakeGenericMethod($ResultType).Invoke($null, @($Operation))
  $task.Wait()
  return $task.Result
}

Add-Type @"
using System;
using System.Runtime.InteropServices;
public struct CHUBBY_RECT { public int Left; public int Top; public int Right; public int Bottom; }
public class ChubbyWin32 {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out CHUBBY_RECT rect);
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, System.Text.StringBuilder text, int maxCount);
  [DllImport("user32.dll")] public static extern int GetWindowThreadProcessId(IntPtr hWnd, out int processId);
}
"@

$hwnd = [ChubbyWin32]::GetForegroundWindow()
$rect = New-Object CHUBBY_RECT
$bounds = $null
if ($hwnd -ne [IntPtr]::Zero -and [ChubbyWin32]::GetWindowRect($hwnd, [ref]$rect)) {
  $left = [int]$rect.Left
  $top = [int]$rect.Top
  $right = [int]$rect.Right
  $bottom = [int]$rect.Bottom
  if ($right -gt $left -and $bottom -gt $top) {
    $bounds = @($left, $top, ($right - $left), ($bottom - $top))
  }
}
$title = ""
$process = ""
if ($hwnd -ne [IntPtr]::Zero) {
  $sb = New-Object System.Text.StringBuilder 512
  [void][ChubbyWin32]::GetWindowText($hwnd, $sb, $sb.Capacity)
  $title = $sb.ToString()
  $procId = 0
  [void][ChubbyWin32]::GetWindowThreadProcessId($hwnd, [ref]$procId)
  try { $process = (Get-Process -Id $procId).ProcessName + ".exe" } catch {}
}

$temp = Join-Path $env:TEMP ("chubbyfish-ocr-" + [guid]::NewGuid().ToString("N") + ".png")
try {
  Add-Type -AssemblyName System.Windows.Forms
  if ($bounds) {
    $bitmap = New-Object System.Drawing.Bitmap $bounds[2], $bounds[3]
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    $graphics.CopyFromScreen($bounds[0], $bounds[1], 0, 0, $bitmap.Size)
  } else {
    $screen = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bitmap = New-Object System.Drawing.Bitmap $screen.Width, $screen.Height
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    $graphics.CopyFromScreen($screen.X, $screen.Y, 0, 0, $bitmap.Size)
  }
  $graphics.Dispose()
  $bitmap.Save($temp, [System.Drawing.Imaging.ImageFormat]::Png)
  $bitmap.Dispose()

  $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($temp)) ([Windows.Storage.StorageFile])
  $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
  $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  $software = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])

  $engine = $null
  try {
    $lang = New-Object Windows.Globalization.Language -ArgumentList @($Language)
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($lang)
  } catch {}
  if (-not $engine) {
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
  }
  if (-not $engine) { throw "no Windows OCR engine" }
  $result = Await ($engine.RecognizeAsync($software)) ([Windows.Media.Ocr.OcrResult])
  $text = (($result.Lines | ForEach-Object { $_.Text }) -join "`n").Trim()

  $payload = [ordered]@{
    ok = $true
    app = $process
    title = $title
    text = $text
    language = $engine.RecognizerLanguage.LanguageTag
  }
} finally {
  if (Test-Path $temp) { Remove-Item $temp -Force -ErrorAction SilentlyContinue }
}

$json = $payload | ConvertTo-Json -Compress
if ($OutFile) { [System.IO.File]::WriteAllText($OutFile, $json, (New-Object System.Text.UTF8Encoding($false))) }
Write-Output $json

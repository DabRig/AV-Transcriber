# AV Transcriber - set up LOCAL briefs on Windows (optional, one time).
# Double-click setup_local_ai.bat (it runs this script for you).
#
# Installs Ollama (free; it runs AI models on this PC) with winget, starts it,
# then shows the model picked for this PC's graphics memory and asks before
# downloading it (2.5-19 GB, one time). After that, LOCAL briefs work fully
# offline. Safe to run again.
#
# Everything shown here is also saved in:
#   %LOCALAPPDATA%\AV Transcriber\setup_local_ai.log

$ErrorActionPreference = "Continue"
Set-Location -LiteralPath $PSScriptRoot
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

$logDir = Join-Path $env:LOCALAPPDATA "AV Transcriber"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$log = Join-Path $logDir "setup_local_ai.log"
try { Start-Transcript -Path $log -Append | Out-Null } catch {}

function Step($t) { Write-Host ""; Write-Host $t -ForegroundColor Cyan }
function Ok($t)   { Write-Host "  OK  $t" -ForegroundColor Green }
function Note($t) { Write-Host "  !   $t" -ForegroundColor Yellow }
function Finish {
    try { Stop-Transcript | Out-Null } catch {}
    Write-Host ""
    Write-Host "  (This is saved in $log)"
    Read-Host "Press Enter to close"
}
function Fail($t) {
    Write-Host ""
    Write-Host "  X   $t" -ForegroundColor Red
    Finish
    exit 1
}
function Refresh-Path {
    $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machine;$user"
}
function Ollama-Up {
    try { Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/version" -TimeoutSec 2 | Out-Null; return $true }
    catch { return $false }
}
function Find-Ollama {
    $places = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"),
        (Join-Path $env:ProgramFiles "Ollama\ollama.exe")
    )
    foreach ($p in $places) { if (Test-Path -LiteralPath $p) { return $p } }
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

Step "Set up local AI for briefs  ($(Get-Date -Format 'yyyy-MM-dd HH:mm'))"
Write-Host "  Needs internet this one time. After this, LOCAL briefs work offline."

$venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $venvPy)) { Fail "Run the normal setup first: double-click setup_windows.bat" }
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Fail "winget isn't available. Open the Microsoft Store, install or update 'App Installer', then run this again."
}

Step "Step 1/3 - Ollama (runs the AI model on this PC)"
$exe = Find-Ollama
if ($exe) {
    Ok "Ollama is already installed: $exe"
} else {
    Write-Host "  Installing Ollama with winget (about 1 GB)..."
    winget install --id Ollama.Ollama -e --silent --accept-source-agreements --accept-package-agreements
    Write-Host "  winget finished with code $LASTEXITCODE"
    Refresh-Path
    $exe = Find-Ollama
    if (-not $exe) {
        Fail "Ollama didn't install. Install it from https://ollama.com/download (Windows), then run this again."
    }
    Ok "Ollama installed: $exe"
}

if (-not (Ollama-Up)) {
    $tray = Join-Path (Split-Path -Parent $exe) "ollama app.exe"
    if (Test-Path -LiteralPath $tray) { Start-Process -FilePath $tray }
    for ($i = 0; $i -lt 15 -and -not (Ollama-Up); $i++) { Start-Sleep -Seconds 1 }
    if (-not (Ollama-Up)) { Start-Process -FilePath $exe -ArgumentList "serve" -WindowStyle Hidden }
    for ($i = 0; $i -lt 20 -and -not (Ollama-Up); $i++) { Start-Sleep -Seconds 1 }
}
if (-not (Ollama-Up)) { Fail "Ollama is installed but didn't start. Restart the computer and run this again." }
Ok "Ollama is running (only on this PC: 127.0.0.1)"

Step "Step 2/3 - The model"
& $venvPy -m avtool.brief --setup
if ($LASTEXITCODE -ne 0) { Note "The model download didn't finish. Run this again: it continues where it stopped." }

Step "Step 3/3 - Check"
& $venvPy -m avtool.brief --status

Step "Done. In AV Transcriber, open the BRIEF tab and click CHECK AGAIN."
Finish

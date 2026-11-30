# AV Transcriber - set up LOCAL briefs on Windows (optional, one time).
# Double-click setup_local_ai.bat (it runs this script for you).
#
# Installs Ollama (free; it runs AI models on this PC) with winget, starts it,
# then shows the model picked for this PC's graphics memory and asks before
# downloading it (2.5-19 GB, one time). After that, LOCAL briefs work fully
# offline. Safe to run again.

$ErrorActionPreference = "Continue"
Set-Location -LiteralPath $PSScriptRoot
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"

function Step($t) { Write-Host ""; Write-Host $t -ForegroundColor Cyan }
function Ok($t)   { Write-Host "  OK  $t" -ForegroundColor Green }
function Fail($t) {
    Write-Host ""
    Write-Host "  X   $t" -ForegroundColor Red
    Write-Host ""
    Read-Host "Press Enter to close"
    exit 1
}
function Ollama-Up {
    try { Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/version" -TimeoutSec 2 | Out-Null; return $true }
    catch { return $false }
}

Step "Set up local AI for briefs"
Write-Host "  Needs internet this one time. After this, LOCAL briefs work offline."

$venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $venvPy)) { Fail "Run the normal setup first: double-click setup_windows.bat" }
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Fail "winget isn't available. Open the Microsoft Store, install or update 'App Installer', then run this again."
}

Step "Step 1/2 - Ollama (runs the AI model on this PC)"
$exe = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama.exe"
if (-not (Test-Path -LiteralPath $exe) -and -not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    winget install --id Ollama.Ollama -e --silent --accept-source-agreements --accept-package-agreements
}
if (-not (Ollama-Up)) {
    $app = Join-Path $env:LOCALAPPDATA "Programs\Ollama\ollama app.exe"
    if (Test-Path -LiteralPath $app) { Start-Process -FilePath $app }
    elseif (Test-Path -LiteralPath $exe) { Start-Process -FilePath $exe -ArgumentList "serve" -WindowStyle Hidden }
    for ($i = 0; $i -lt 20 -and -not (Ollama-Up); $i++) { Start-Sleep -Seconds 1 }
}
if (-not (Ollama-Up)) { Fail "Ollama didn't start. Restart the computer and run this again." }
Ok "Ollama is running (only on this PC: 127.0.0.1)"

Step "Step 2/2 - The model"
& $venvPy -m avtool.brief --setup
if ($LASTEXITCODE -ne 0) { Fail "The model download didn't finish. Run this again: it continues where it stopped." }

Step "Done! In AV Transcriber, open the BRIEF tab and click CHECK AGAIN."
Read-Host "Press Enter to close"

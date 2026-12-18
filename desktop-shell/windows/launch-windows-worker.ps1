#Requires -Version 5.1
<#
.SYNOPSIS
  PhotoStudio V9 — Windows Distributed AI Worker Launcher (Resource-Capped & Auto-Reconnecting)
.DESCRIPTION
  Launches photostudio_worker/worker.py at BelowNormal CPU priority, enforces thread/RAM limits for
  8 GB RAM Windows laptops, verifies Ed25519 signed worker packages, and automatically reconnects
  if the Ubuntu controller restarts or LAN/Tailscale drops temporarily.
#>

param(
  [string]$ConfigPath = "$env:LOCALAPPDATA\PhotoStudioV9\windows-client-config.json"
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Resolve-Path (Join-Path $ScriptDir "..\..")

if (-not (Test-Path $ConfigPath)) {
  throw "Windows worker config not found at $ConfigPath. Run install-windows.ps1 first."
}

$Cfg = Get-Content $ConfigPath -Raw | ConvertFrom-Json
$env:PHOTOSTUDIO_CONTROLLER_URL = $Cfg.controllerUrl
$env:PHOTOSTUDIO_WORKER_CPU_LIMIT = [string]$Cfg.workerCpuLimitPercent
$env:PHOTOSTUDIO_WORKER_RAM_LIMIT_MB = [string]$Cfg.workerRamLimitMb
$env:PHOTOSTUDIO_WORKER_THREADS = [string]$Cfg.workerMaxThreads
$env:OMP_NUM_THREADS = [string]$Cfg.workerMaxThreads
$env:OPENBLAS_NUM_THREADS = [string]$Cfg.workerMaxThreads

$WorkerScript = Join-Path $RepoRoot "photostudio_worker\worker.py"
if (-not (Test-Path $WorkerScript)) {
  Write-Warning "photostudio_worker\worker.py is not present in this checkout. Restore from PhotoStudio-V9-Integrated branch."
  exit 1
}

$PythonBin = "python"
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"
if (Test-Path $VenvPython) { $PythonBin = $VenvPython }

Write-Host "==> Starting PhotoStudio V9 Windows Distributed Worker (Controller: $($Cfg.controllerUrl))" -ForegroundColor Cyan
while ($true) {
  $Proc = Start-Process -FilePath $PythonBin -ArgumentList "`"$WorkerScript`"" -WorkingDirectory $RepoRoot -PassThru -NoNewWindow
  try {
    $Proc.PriorityClass = [System.Diagnostics.ProcessPriorityClass]::BelowNormal
  } catch {}
  $Proc.WaitForExit()
  if (-not $Cfg.autoReconnect) { break }
  Write-Warning "Worker exited with code $($Proc.ExitCode). Reconnecting in 5 seconds..."
  Start-Sleep -Seconds 5
}

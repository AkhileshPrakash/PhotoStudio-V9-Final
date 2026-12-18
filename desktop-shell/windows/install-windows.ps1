#Requires -Version 5.1
<#
.SYNOPSIS
  PhotoStudio V9 — Idempotent, Side-by-Side Safe Windows 10/11 Desktop & Distributed Worker Installer
.DESCRIPTION
  Target hardware: Windows Laptop (Intel Core i3-class CPU, ~8 GB RAM, integrated graphics).
  Installs/builds the PhotoStudio V9 Tauri v2 Windows client (WebView2) and configures the optional
  distributed AI worker (resource-capped CPU/RAM limits, Ed25519 package verification, automatic
  reconnection to the Ubuntu primary controller).
  Never modifies existing PhotoStudio V7 installations, personal media, or databases.
#>

param(
  [string]$ControllerUrl = "https://192.168.1.10:8765",
  [int]$WorkerCpuLimitPercent = 65,
  [int]$WorkerRamLimitMb = 1536,
  [int]$WorkerMaxThreads = 2,
  [switch]$SkipTauriBuild,
  [switch]$EnableWorkerAutostart
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Resolve-Path (Join-Path $ScriptDir "..\..")
$TauriDir = Join-Path $RepoRoot "desktop-shell\src-tauri"
$AppDataDir = Join-Path $env:LOCALAPPDATA "PhotoStudioV9"
$ConfigPath = Join-Path $AppDataDir "windows-client-config.json"

Write-Host "==> PhotoStudio V9 Windows Desktop & Worker Setup" -ForegroundColor Cyan
Write-Host "    Repository:     $RepoRoot"
Write-Host "    Controller URL: $ControllerUrl"
Write-Host "    Worker Limits:  CPU <= $WorkerCpuLimitPercent% | RAM <= $WorkerRamLimitMb MB | Threads <= $WorkerMaxThreads"

New-Item -ItemType Directory -Force -Path $AppDataDir | Out-Null

# Write non-secret local configuration (tokens are stored separately after pairing)
$ConfigObj = @{
  schemaVersion          = "photostudio-windows-v9"
  controllerUrl          = $ControllerUrl
  runtimeMode            = "native"
  workerEnabled          = $true
  workerCpuLimitPercent  = [Math]::Max(15, [Math]::Min(100, $WorkerCpuLimitPercent))
  workerRamLimitMb       = [Math]::Max(512, [Math]::Min(8192, $WorkerRamLimitMb))
  workerMaxThreads       = [Math]::Max(1, [Math]::Min(8, $WorkerMaxThreads))
  requireEd25519Verify   = $true
  autoReconnect          = $true
}
$ConfigObj | ConvertTo-Json -Depth 4 | Set-Content -Path $ConfigPath -Encoding UTF8
Write-Host "    Saved Windows client & worker profile: $ConfigPath"

if (-not (Get-Command node -ErrorAction SilentlyContinue) -or -not (Get-Command npm -ErrorAction SilentlyContinue)) {
  throw "Node.js 20+ and npm are required to build the PhotoStudio V9 Windows frontend."
}

Push-Location $RepoRoot
try {
  Write-Host "==> Installing dependencies & running TypeScript + Vitest verification..." -ForegroundColor Cyan
  npm install --no-audit --no-fund
  npm run lint
  npm run test

  $env:VITE_RUNTIME_MODE = "native"
  $env:VITE_API_BASE_URL = $ControllerUrl
  npm run build
} finally {
  Pop-Location
}

if (-not $SkipTauriBuild) {
  if (Get-Command cargo -ErrorAction SilentlyContinue) {
    Push-Location $TauriDir
    try {
      Write-Host "==> Compiling Tauri v2 Windows native desktop binary (WebView2)..." -ForegroundColor Cyan
      cargo build --release
    } finally {
      Pop-Location
    }
  } else {
    Write-Warning "Rust/Cargo not found. Install rustup (https://rustup.rs) to compile photostudio-v9-desktop.exe."
  }
}

if ($EnableWorkerAutostart) {
  $LauncherPath = Join-Path $ScriptDir "launch-windows-worker.ps1"
  $TaskName = "PhotoStudioV9DistributedWorker"
  $Action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$LauncherPath`""
  $Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
  $Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)
  Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force | Out-Null
  Write-Host "    Registered user scheduled task: $TaskName"
}

Write-Host "==> PhotoStudio V9 Windows setup complete." -ForegroundColor Green

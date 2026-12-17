#Requires -Version 5.1
<#
.SYNOPSIS
  PhotoStudio V9 — Non-Destructive Windows Uninstaller / Rollback
.DESCRIPTION
  Removes the PhotoStudioV9DistributedWorker scheduled task and optional local V9 config.
  NEVER touches user photos, videos, PhotoStudio V7 installations, or external drives.
#>

param(
  [switch]$PurgeV9Config
)

$ErrorActionPreference = "Continue"
$TaskName = "PhotoStudioV9DistributedWorker"

if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
  Write-Host "Removed scheduled task: $TaskName"
}

if ($PurgeV9Config) {
  $AppDataDir = Join-Path $env:LOCALAPPDATA "PhotoStudioV9"
  if (Test-Path $AppDataDir) {
    Remove-Item -Path $AppDataDir -Recurse -Force
    Write-Host "Removed V9 local preferences directory: $AppDataDir"
  }
}

Write-Host "==> PhotoStudio V9 Windows uninstall complete. Personal media and V7 installations were NOT modified." -ForegroundColor Green

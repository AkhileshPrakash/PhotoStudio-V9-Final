# PhotoStudio V9 RC3 (Acceptance Preview) — Native Windows x64 Standalone Builder
# Run on Windows 10/11 x64 (or GitHub Actions windows-latest) with Python 3.12+ and NSIS.
param(
    [string]$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path,
    [string]$OutDir = (Join-Path (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path "dist\windows-standalone")
)

$ErrorActionPreference = "Stop"

$BuildDir = Join-Path $RepoRoot "build\windows-standalone"
$VenvDir = Join-Path $BuildDir "venv"
$DistDir = Join-Path $BuildDir "pyinstaller-dist"
$WorkDir = Join-Path $BuildDir "pyinstaller-work"

New-Item -ItemType Directory -Force -Path $BuildDir, $OutDir | Out-Null

Write-Host "Creating isolated Windows build venv at $VenvDir..."
python -m venv $VenvDir
$Py = Join-Path $VenvDir "Scripts\python.exe"
$Pip = Join-Path $VenvDir "Scripts\pip.exe"

& $Pip install --upgrade pip
& $Pip install `
    "cryptography>=50.0.2,<52.0.0" `
    "pillow-heif>=1.3.0,<2.0.0" `
    "Pillow>=10.2.0,<14.0.0" `
    "numpy>=1.26.0,<3.0.0" `
    "psutil>=5.9.8,<8.0.0" `
    "onnxruntime>=1.17.0,<2.0.0" `
    "opencv-python>=4.9.0,<5.0.0" `
    "qrcode>=7.4.2,<9.0.0" `
    "pyinstaller>=6.10.0"

$WorkerScript = Join-Path $RepoRoot "photostudio_worker\worker.py"
$ModelsDir = Join-Path $RepoRoot "models"
$DiagScript = Join-Path $RepoRoot "photostudio_worker\diagnostic.py"

Write-Host "Running PyInstaller (--onedir --windowed)..."
& $Py -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --name "PhotoStudioWorker" `
    --distpath $DistDir `
    --workpath $WorkDir `
    --specpath $BuildDir `
    --add-data "$ModelsDir;models" `
    --add-data "$DiagScript;." `
    --hidden-import "cryptography" `
    --hidden-import "pillow_heif" `
    --hidden-import "cv2" `
    --hidden-import "onnxruntime" `
    --hidden-import "PIL" `
    --hidden-import "psutil" `
    --hidden-import "qrcode" `
    --hidden-import "tkinter" `
    $WorkerScript

$BundleDir = Join-Path $DistDir "PhotoStudioWorker"
$ExePath = Join-Path $BundleDir "PhotoStudioWorker.exe"
if (-not (Test-Path $ExePath)) {
    throw "PyInstaller failed: $ExePath not found."
}

# Portable ZIP
$PortableZip = Join-Path $OutDir "PhotoStudio-V9-Worker-Standalone-Portable-x64.zip"
if (Test-Path $PortableZip) { Remove-Item -Force $PortableZip }
Compress-Archive -Path "$BundleDir\*" -DestinationPath $PortableZip -CompressionLevel Optimal

# NSIS Installer
$NsiScript = Join-Path $PSScriptRoot "PhotoStudioWorkerStandaloneSetup.nsi"
$SetupExe = Join-Path $OutDir "PhotoStudio-V9-Worker-Standalone-Setup-x64.exe"
$Makensis = Get-Command makensis -ErrorAction SilentlyContinue
if (-not $Makensis -and (Test-Path "C:\Program Files (x86)\NSIS\makensis.exe")) {
    $Makensis = "C:\Program Files (x86)\NSIS\makensis.exe"
}
if ($Makensis) {
    $MakensisExe = if ($Makensis -is [System.Management.Automation.CommandInfo]) { $Makensis.Source } else { $Makensis }
    & $MakensisExe "/DSRC_DIR=$BundleDir" "/DOUT_FILE=$SetupExe" $NsiScript
    if ($LASTEXITCODE -ne 0) { throw "makensis failed with exit code $LASTEXITCODE" }
} else {
    Write-Warning "makensis not found; skipping NSIS installer compilation."
}

# Smoke test without system Python on PATH
Write-Host "Smoke-testing PhotoStudioWorker.exe with clean PATH (no Python)..."
$origPath = $env:PATH
$env:PATH = "C:\Windows\System32;C:\Windows"
try {
    $proc = Start-Process -FilePath $ExePath -ArgumentList "--help" -PassThru -Wait
    Write-Host "PhotoStudioWorker.exe --help exited with code $($proc.ExitCode)"
} finally {
    $env:PATH = $origPath
}

Write-Host "Windows standalone artifacts ready in $OutDir"

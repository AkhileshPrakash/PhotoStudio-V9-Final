"""Ed25519-Signed Worker Package Builder, Export & Compatibility Manifest Manager."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import uuid
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from ..core import config as _cfg
from ..core.config import (
    AI_MODEL_VERSION,
    BUILD_VERSION,
    PROTOCOL_VERSION,
    SFACE_MODEL_PATH,
    YUNET_MODEL_PATH,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKER_SRC_DIR = REPO_ROOT / "photostudio_worker"
PACKAGES_OUT_DIR = REPO_ROOT / "worker_packages"
EXTERNAL_WORKERS_DIR = Path("/run/media/akhilesh/AKHILESH/PhotoStudio_Workers")


def _ensure_ed25519_keys() -> Tuple[Ed25519PrivateKey, Path]:
    """Controller keeps private key in CONFIG_DIR; only public key is bundled in worker packages."""
    _cfg.CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    priv_path = _cfg.CONFIG_DIR / "worker_ed25519_private.pem"
    pub_path = _cfg.CONFIG_DIR / "worker_ed25519_public.pem"
    if priv_path.is_file():
        priv = serialization.load_pem_private_key(priv_path.read_bytes(), password=None)
        if not pub_path.is_file():
            pub = priv.public_key()
            pub_path.write_bytes(
                pub.public_bytes(
                    serialization.Encoding.PEM,
                    serialization.PublicFormat.SubjectPublicKeyInfo,
                )
            )
        return priv, pub_path

    priv = Ed25519PrivateKey.generate()
    pub = priv.public_key()
    priv_path.write_bytes(
        priv.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    pub_path.write_bytes(
        pub.public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
    )
    return priv, pub_path


def sign_bytes_ed25519(data: bytes) -> str:
    priv, _ = _ensure_ed25519_keys()
    return base64.b64encode(priv.sign(data)).decode("ascii")


def verify_package_signature(pkg_path: Path, expected_sha256: str, signature_b64: str) -> bool:
    _, pub_path = _ensure_ed25519_keys()
    return verify_package_with_pubkey(pkg_path, expected_sha256, signature_b64, pub_path.read_bytes())


def verify_package_with_pubkey(
    pkg_path: Path, expected_sha256: str, signature_b64: str, pub_pem: bytes
) -> bool:
    data = pkg_path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        return False
    try:
        pub = serialization.load_pem_public_key(pub_pem)
        if not isinstance(pub, Ed25519PublicKey):
            return False
        pub.verify(base64.b64decode(signature_b64), data)
        return True
    except Exception:
        return False


def build_worker_packages() -> Dict[str, Any]:
    """Build Ed25519-signed Ubuntu x64 (.tar.gz) & Windows x64 (.zip) worker packages + manifest."""
    PACKAGES_OUT_DIR.mkdir(parents=True, exist_ok=True)
    _, pub_path = _ensure_ed25519_keys()

    install_ubuntu = (
        "#!/usr/bin/env bash\nset -e\n"
        "DEST=\"$HOME/.local/share/photostudio-worker\"\n"
        "mkdir -p \"$DEST\" \"$HOME/.local/bin\" \"$HOME/.local/share/applications\"\n"
        "cp -r \"$(dirname \"$0\")/\"* \"$DEST/\"\n"
        "cat > \"$HOME/.local/bin/photostudio-worker\" <<'EOF'\n#!/usr/bin/env bash\nexec python3 \"$HOME/.local/share/photostudio-worker/worker.py\" \"$@\"\nEOF\n"
        "chmod +x \"$HOME/.local/bin/photostudio-worker\"\n"
        "cat > \"$HOME/.local/share/applications/photostudio-worker.desktop\" <<EOF\n"
        "[Desktop Entry]\nType=Application\nName=PhotoStudio Worker\nExec=$HOME/.local/bin/photostudio-worker\nTerminal=false\nCategories=Utility;\nEOF\n"
        "echo 'Installed PhotoStudio Worker to' \"$DEST\"\n"
    )
    uninstall_ubuntu = (
        "#!/usr/bin/env bash\n"
        "rm -rf \"$HOME/.local/share/photostudio-worker\" \"$HOME/.local/bin/photostudio-worker\" \"$HOME/.local/share/applications/photostudio-worker.desktop\"\n"
        "echo 'Uninstalled PhotoStudio Worker'\n"
    )
    install_windows = (
        "@echo off\r\n"
        "set DEST=%LOCALAPPDATA%\\PhotoStudioWorker\r\n"
        "if not exist \"%DEST%\" mkdir \"%DEST%\"\r\n"
        "xcopy /E /I /Y \"%~dp0*\" \"%DEST%\\\"\r\n"
        "echo Installed PhotoStudio Worker to %DEST%\r\n"
        "powershell -NoProfile -Command \"$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut([Environment]::GetFolderPath('Programs') + '\\PhotoStudio Worker.lnk'); $s.TargetPath = 'pythonw.exe'; $s.Arguments = '\"%DEST%\\worker.py\"'; $s.Save()\" 2>nul\r\n"
        "echo Start Menu shortcut created. Launching PhotoStudio Worker...\r\n"
        "start \"\" pythonw \"%DEST%\\worker.py\"\r\n"
    )
    run_windows = "@echo off\r\npython \"%~dp0worker.py\" %*\r\n"
    readme_win = (
        "PhotoStudio Worker for Windows 11 x64\n"
        "Requirements: Python 3.10+ with opencv-python, numpy, psutil (pip install opencv-python numpy psutil)\n"
        "1. Extract this zip folder.\n"
        "2. Double-click install_windows.bat (creates Start Menu shortcut & launches GUI).\n"
        "3. Enter Controller IP:Port and the 8-digit Pairing Code shown in PhotoStudio -> Connected Devices.\n"
    )

    ubu_pkg = PACKAGES_OUT_DIR / "photostudio_worker_ubuntu_x64.tar.gz"
    ubu_tmp = PACKAGES_OUT_DIR / f".{ubu_pkg.name}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with tarfile.open(ubu_tmp, "w:gz") as tf:
            tf.add(WORKER_SRC_DIR / "worker.py", arcname="photostudio_worker/worker.py")
            if (WORKER_SRC_DIR / "diagnostic.py").is_file():
                tf.add(WORKER_SRC_DIR / "diagnostic.py", arcname="photostudio_worker/diagnostic.py")
            tf.add(pub_path, arcname="photostudio_worker/worker_ed25519_public.pem")
            if YUNET_MODEL_PATH.is_file():
                tf.add(YUNET_MODEL_PATH, arcname=f"photostudio_worker/models/{YUNET_MODEL_PATH.name}")
            if SFACE_MODEL_PATH.is_file():
                tf.add(SFACE_MODEL_PATH, arcname=f"photostudio_worker/models/{SFACE_MODEL_PATH.name}")
            for name, content, mode in (
                ("install_ubuntu.sh", install_ubuntu, 0o755),
                ("uninstall_ubuntu.sh", uninstall_ubuntu, 0o755),
            ):
                tmp = PACKAGES_OUT_DIR / name
                tmp.write_text(content)
                tmp.chmod(mode)
                tf.add(tmp, arcname=f"photostudio_worker/{name}")
                tmp.unlink()
        os.replace(ubu_tmp, ubu_pkg)
    except Exception:
        ubu_tmp.unlink(missing_ok=True)
        raise

    win_pkg = PACKAGES_OUT_DIR / "photostudio_worker_windows_x64.zip"
    win_tmp = PACKAGES_OUT_DIR / f".{win_pkg.name}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        with zipfile.ZipFile(win_tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(WORKER_SRC_DIR / "worker.py", arcname="photostudio_worker/worker.py")
            if (WORKER_SRC_DIR / "diagnostic.py").is_file():
                zf.write(WORKER_SRC_DIR / "diagnostic.py", arcname="photostudio_worker/diagnostic.py")
            zf.write(pub_path, arcname="photostudio_worker/worker_ed25519_public.pem")
            if YUNET_MODEL_PATH.is_file():
                zf.write(YUNET_MODEL_PATH, arcname=f"photostudio_worker/models/{YUNET_MODEL_PATH.name}")
            if SFACE_MODEL_PATH.is_file():
                zf.write(SFACE_MODEL_PATH, arcname=f"photostudio_worker/models/{SFACE_MODEL_PATH.name}")
            zf.writestr("photostudio_worker/install_windows.bat", install_windows)
            zf.writestr("photostudio_worker/run_worker.bat", run_windows)
            zf.writestr("photostudio_worker/README.txt", readme_win)
        os.replace(win_tmp, win_pkg)
    except Exception:
        win_tmp.unlink(missing_ok=True)
        raise

    manifest = {
        "controller_version": BUILD_VERSION,
        "worker_version": BUILD_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "model_version": AI_MODEL_VERSION,
        "signature_algorithm": "Ed25519",
        "minimum_compatible_version": "4.0.0",
        "packages": {},
    }
    for plat, p in (("ubuntu_x64", ubu_pkg), ("windows_x64", win_pkg)):
        raw = p.read_bytes()
        manifest["packages"][plat] = {
            "filename": p.name,
            "os": "Linux" if "ubuntu" in plat else "Windows 10/11",
            "arch": "x86_64",
            "required_isa": ["sse2"],
            "size_bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "signature": sign_bytes_ed25519(raw),
        }
    (PACKAGES_OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2))
    build_windows_setup_exe()
    return manifest


def build_windows_setup_exe() -> Optional[Path]:
    """Generate PhotoStudioWorkerSetup.nsi and compile PhotoStudioWorkerSetup.exe if NSIS is available."""
    PACKAGES_OUT_DIR.mkdir(parents=True, exist_ok=True)
    _, pub_path = _ensure_ed25519_keys()
    has_makensis = bool(shutil.which("makensis"))
    stage = PACKAGES_OUT_DIR / "_nsis_stage"
    if has_makensis:
        if stage.exists():
            shutil.rmtree(stage)
        (stage / "models").mkdir(parents=True, exist_ok=True)
        shutil.copy2(WORKER_SRC_DIR / "worker.py", stage / "worker.py")
        if (WORKER_SRC_DIR / "diagnostic.py").is_file():
            shutil.copy2(WORKER_SRC_DIR / "diagnostic.py", stage / "diagnostic.py")
        shutil.copy2(pub_path, stage / "worker_ed25519_public.pem")
        if YUNET_MODEL_PATH.is_file():
            shutil.copy2(YUNET_MODEL_PATH, stage / "models" / YUNET_MODEL_PATH.name)
        if SFACE_MODEL_PATH.is_file():
            shutil.copy2(SFACE_MODEL_PATH, stage / "models" / SFACE_MODEL_PATH.name)

        bootstrap_bat = (
            "@echo off\r\nsetlocal EnableDelayedExpansion\r\n"
            "set INST=%~dp0\r\n"
            "where python >nul 2>nul\r\n"
            "if errorlevel 1 (\r\n"
            "  echo Python 3.10+ not found.\r\n"
            "  set /p INST_PY=Install Python 3.12 via winget now? [Y/N]: \r\n"
            "  if /I \"!INST_PY!\"==\"Y\" winget install -e --id Python.Python.3.12\r\n"
            ")\r\n"
            "if not exist \"%INST%venv\" python -m venv \"%INST%venv\"\r\n"
            "\"%INST%venv\\Scripts\\python.exe\" -m pip install --upgrade pip\r\n"
            "\"%INST%venv\\Scripts\\python.exe\" -m pip install opencv-python numpy psutil cryptography\r\n"
            "start \"\" \"%INST%venv\\Scripts\\pythonw.exe\" \"%INST%worker.py\"\r\n"
        )
        (stage / "PhotoStudioWorker_Bootstrap.bat").write_text(bootstrap_bat)
        (stage / "LaunchWorker.bat").write_text(
            "@echo off\r\n"
            "if exist \"%~dp0venv\\Scripts\\pythonw.exe\" (\r\n"
            "  start \"\" \"%~dp0venv\\Scripts\\pythonw.exe\" \"%~dp0worker.py\" %*\r\n"
            ") else (\r\n"
            "  call \"%~dp0PhotoStudioWorker_Bootstrap.bat\"\r\n"
            ")\r\n"
        )

    yunet_nsis_line = (
        f'File "_nsis_stage\\\\models\\\\{YUNET_MODEL_PATH.name}"'
        if YUNET_MODEL_PATH.is_file()
        else "; yunet model absent"
    )
    sface_nsis_line = (
        f'File "_nsis_stage\\\\models\\\\{SFACE_MODEL_PATH.name}"'
        if SFACE_MODEL_PATH.is_file()
        else "; sface model absent"
    )
    out_exe = PACKAGES_OUT_DIR / "PhotoStudioWorkerSetup.exe"
    nsi = f"""!include "MUI2.nsh"
Name "PhotoStudio Worker v{BUILD_VERSION}"
OutFile "PhotoStudioWorkerSetup.exe"
InstallDir "$LOCALAPPDATA\\PhotoStudioWorker"
RequestExecutionLevel user
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_LANGUAGE "English"

Section "Install"
  SetOutPath "$INSTDIR"
  File "_nsis_stage\\worker.py"
  File "_nsis_stage\\diagnostic.py"
  File "_nsis_stage\\worker_ed25519_public.pem"
  File "_nsis_stage\\PhotoStudioWorker_Bootstrap.bat"
  File "_nsis_stage\\LaunchWorker.bat"
  SetOutPath "$INSTDIR\\models"
  {yunet_nsis_line}
  {sface_nsis_line}
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\\Uninstall.exe"
  CreateDirectory "$SMPROGRAMS\\PhotoStudio Worker"
  CreateShortCut "$SMPROGRAMS\\PhotoStudio Worker\\PhotoStudio Worker.lnk" "$INSTDIR\\LaunchWorker.bat"
  CreateShortCut "$SMPROGRAMS\\PhotoStudio Worker\\Repair Dependencies.lnk" "$INSTDIR\\PhotoStudioWorker_Bootstrap.bat"
  CreateShortCut "$SMPROGRAMS\\PhotoStudio Worker\\Uninstall.lnk" "$INSTDIR\\Uninstall.exe"
  CreateShortCut "$DESKTOP\\PhotoStudio Worker.lnk" "$INSTDIR\\LaunchWorker.bat"
  Exec '"$INSTDIR\\PhotoStudioWorker_Bootstrap.bat"'
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\\PhotoStudio Worker.lnk"
  RMDir /r "$SMPROGRAMS\\PhotoStudio Worker"
  RMDir /r "$INSTDIR"
SectionEnd
"""
    nsi_path = PACKAGES_OUT_DIR / "PhotoStudioWorkerSetup.nsi"
    nsi_path.write_text(nsi)
    if not has_makensis:
        return None
    r = subprocess.run(["makensis", "-V2", "PhotoStudioWorkerSetup.nsi"], cwd=str(PACKAGES_OUT_DIR), capture_output=True, text=True, timeout=120)
    shutil.rmtree(stage, ignore_errors=True)
    if r.returncode != 0 or not out_exe.is_file():
        raise RuntimeError(f"makensis failed: {r.stderr or r.stdout}")
    return out_exe


def export_worker_packages_to_folder(dest_root: Path = EXTERNAL_WORKERS_DIR) -> Dict[str, str]:
    """Export Windows, Ubuntu, Documentation & Checksums into organized folders."""
    manifest = get_update_manifest()
    win_dir = dest_root / "Windows"
    ubu_dir = dest_root / "Ubuntu"
    doc_dir = dest_root / "Documentation"
    chk_dir = dest_root / "Checksums"
    for d in (win_dir, ubu_dir, doc_dir, chk_dir):
        d.mkdir(parents=True, exist_ok=True)

    win_src = PACKAGES_OUT_DIR / "photostudio_worker_windows_x64.zip"
    ubu_src = PACKAGES_OUT_DIR / "photostudio_worker_ubuntu_x64.tar.gz"
    man_src = PACKAGES_OUT_DIR / "manifest.json"

    shutil.copy2(win_src, win_dir / win_src.name)
    exe_src = PACKAGES_OUT_DIR / "PhotoStudioWorkerSetup.exe"
    if exe_src.is_file():
        shutil.copy2(exe_src, win_dir / exe_src.name)
    shutil.copy2(ubu_src, ubu_dir / ubu_src.name)
    shutil.copy2(man_src, chk_dir / "manifest.json")
    shutil.copy2(man_src, dest_root / "manifest.json")

    # Standalone Windows Bootstrap Installer (creates app-local venv & installs pinned deps with user permission)
    (win_dir / "PhotoStudioWorker_Setup.bat").write_text(
        "@echo off\r\n"
        "setlocal EnableDelayedExpansion\r\n"
        "echo === PhotoStudio Worker v" + manifest["worker_version"] + " Windows Setup ===\r\n"
        "set DEST=%LOCALAPPDATA%\\PhotoStudioWorker\r\n"
        "where python >nul 2>nul\r\n"
        "if errorlevel 1 (\r\n"
        "  echo Python 3.10+ was not found.\r\n"
        "  set /p INST_PY=Install Python 3.12 via winget now? [Y/N]: \r\n"
        "  if /I \"!INST_PY!\"==\"Y\" winget install -e --id Python.Python.3.12\r\n"
        ")\r\n"
        "if not exist \"%DEST%\" mkdir \"%DEST%\"\r\n"
        "powershell -NoProfile -Command \"Expand-Archive -Force '%~dp0photostudio_worker_windows_x64.zip' '%DEST%'\"\r\n"
        "if not exist \"%DEST%\\venv\" python -m venv \"%DEST%\\venv\"\r\n"
        "\"%DEST%\\venv\\Scripts\\python.exe\" -m pip install --upgrade pip\r\n"
        "\"%DEST%\\venv\\Scripts\\python.exe\" -m pip install opencv-python numpy psutil cryptography\r\n"
        "powershell -NoProfile -Command \"$ws = New-Object -ComObject WScript.Shell; "
        "$s = $ws.CreateShortcut([Environment]::GetFolderPath('Desktop') + '\\PhotoStudio Worker.lnk'); "
        "$s.TargetPath = '%DEST%\\venv\\Scripts\\pythonw.exe'; $s.Arguments = '\"%DEST%\\photostudio_worker\\worker.py\"'; $s.Save(); "
        "$m = $ws.CreateShortcut([Environment]::GetFolderPath('Programs') + '\\PhotoStudio Worker.lnk'); "
        "$m.TargetPath = '%DEST%\\venv\\Scripts\\pythonw.exe'; $m.Arguments = '\"%DEST%\\photostudio_worker\\worker.py\"'; $m.Save()\"\r\n"
        "echo Setup complete! Launching PhotoStudio Worker...\r\n"
        "start \"\" \"%DEST%\\venv\\Scripts\\pythonw.exe\" \"%DEST%\\photostudio_worker\\worker.py\"\r\n"
    )
    diag_src = Path(__file__).resolve().parents[2] / "photostudio_worker" / "diagnostic.py"
    if diag_src.is_file():
        shutil.copy2(diag_src, win_dir / "PhotoStudioWorker_Diagnostic.py")
        (win_dir / "Run_Worker_Diagnostic.bat").write_text(
            "@echo off\r\n"
            "set /p CTRL_HOST=Enter Main Ubuntu PC IP (or press Enter for saved config): \r\n"
            "python \"%~dp0PhotoStudioWorker_Diagnostic.py\" %CTRL_HOST%\r\n"
            "pause\r\n"
        )

    (doc_dir / "WINDOWS_SETUP.md").write_text(
        "# Windows 10 / 11 x64 Worker Setup\n\n"
        "1. Copy `Windows/PhotoStudioWorker_Setup.bat` and `Windows/photostudio_worker_windows_x64.zip` to the same folder on Dell.\n"
        "2. Double-click `PhotoStudioWorker_Setup.bat` (creates isolated `%LOCALAPPDATA%\\PhotoStudioWorker\\venv`, installs `opencv-python`, `numpy`, `psutil`, `cryptography`, and creates Desktop + Start Menu shortcuts).\n"
        "3. In PhotoStudio on Ubuntu (`Connected Devices`), click **Add / Pair Device** to start the TLS Controller Server.\n"
        "4. On Dell, enter the Controller IP:Port (e.g. `192.168.1.5:8765`) and 8-digit Pairing Code, then click **Connect / Pair**.\n"
    )
    (doc_dir / "UBUNTU_SETUP.md").write_text(
        "# Ubuntu x64 Worker Setup\n\n"
        "1. Extract: `tar -xzf photostudio_worker_ubuntu_x64.tar.gz`\n"
        "2. Run: `bash photostudio_worker/install_ubuntu.sh`\n"
        "3. Launch `photostudio-worker`.\n"
    )
    (doc_dir / "TROUBLESHOOTING.md").write_text(
        "# Connection & Dependency Troubleshooting\n\n"
        "- **Connection Timed Out:** Verify both PCs are on the same LAN/Wi-Fi, Controller Server is started (`0.0.0.0:8765`), and click **Test Connection** inside the Worker GUI.\n"
        "- **Missing FFmpeg:** Click **Check Requirements** in the Worker GUI to review and approve installation.\n"
    )

    pkgs = manifest["packages"]
    (chk_dir / "SHA256SUMS.txt").write_text(
        f"{pkgs['windows_x64']['sha256']}  Windows/{pkgs['windows_x64']['filename']}\n"
        f"{pkgs['ubuntu_x64']['sha256']}  Ubuntu/{pkgs['ubuntu_x64']['filename']}\n"
    )
    return {
        "windows": str(win_dir / win_src.name),
        "windows_setup": str(win_dir / "PhotoStudioWorker_Setup.bat"),
        "ubuntu": str(ubu_dir / ubu_src.name),
        "manifest": str(chk_dir / "manifest.json"),
        "version": manifest["worker_version"],
    }


def get_update_manifest() -> Dict[str, Any]:
    mp = PACKAGES_OUT_DIR / "manifest.json"
    if mp.is_file():
        return json.loads(mp.read_text())
    return build_worker_packages()


def get_package_path(plat: str) -> Optional[Path]:
    if plat == "ubuntu_x64":
        return PACKAGES_OUT_DIR / "photostudio_worker_ubuntu_x64.tar.gz"
    if plat == "windows_x64":
        return PACKAGES_OUT_DIR / "photostudio_worker_windows_x64.zip"
    return None

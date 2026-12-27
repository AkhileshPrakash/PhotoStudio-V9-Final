# PhotoStudio V9 — Dependency Inventory

Generated alongside `RELEASE_AUDIT/SBOM.json` from `package.json`, `bun.lock`, `requirements.txt`, and `pyproject.toml`.

## Frontend (npm / bun)

- **Runtime**: `lucide-react` (`^0.511.0`), `react` (`^19.1.0`), `react-dom` (`^19.1.0`)
- **Build & Test (dev)**: `@tailwindcss/vite` (`^4.1.4`), `@types/react` (`^19.1.2`), `@types/react-dom` (`^19.1.2`), `@vitejs/plugin-react` (`^4.4.1`), `tailwindcss` (`^4.1.4`), `typescript` (`^5.8.3`), `vite` (`^6.3.5`), `vitest` (`^5.1.2`)
- **Audit status**: `bun audit` checked `175` packages — **0 vulnerabilities found**.

## Python Backend & Worker (`requirements.txt` / `pyproject.toml`)

- **Core Runtime & Crypto**: `cryptography>=42.0.0`, `numpy>=1.26.0`, `Pillow>=10.2.0`, `pillow-heif>=0.15.0`, `opencv-python>=4.9.0`, `psutil>=5.9.8`
- **Local AI Inference**: `onnxruntime>=1.17.0` (YuNet + SFace ONNX, CPU-compatible)
- **Optional Native GUI**: `PySide6>=6.6.0`, `shiboken6>=6.6.0` (Ubuntu WebKitGTK shell uses system `python3-gi` + `gir1.2-webkit2-4.1`)
- **Testing**: `pytest>=8.0.0`

## System Dependencies (Ubuntu `.deb`)

- **Required**: `python3 (>= 3.10)`, `ffmpeg`
- **Recommended**: `python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-webkit2-4.1`, `python3-venv`
- **Suggested**: `tailscale` (for private remote Task Manager access via `127.0.0.1:8770`)

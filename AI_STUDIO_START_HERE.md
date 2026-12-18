# PhotoStudio V9 — AI Studio Start Here

**CRITICAL RULE:** NEVER delete, overwrite, or replace the Python backend (`photostudio/`, `photostudio_worker/`, `worker_packages/`) merely because the browser preview uses Node.js / React / Vite.

## Repository Layout
- `photostudio/` — Authoritative Python 3.14 + PySide6 + SQLite WAL + YuNet/SFace desktop backend & services
- `photostudio_worker/` & `worker_packages/` — Distributed worker & Windows NSIS packaging
- `PhotoStudio-Contracts/` & `PhotoStudio_Mobile_API/` — Authoritative OpenAPI & Postman contracts
- `android-reference/` — Native Kotlin + Jetpack Compose Android reference source, themes, tokens, and settings
- `docs/handover/` — Recovery and master handover documentation (`AI_STUDIO_RECOVERY_GUIDE.md`, `DESKTOP_AI_STUDIO_MASTER_HANDOVER.md`)

## Non-Negotiable Rules
1. Keep all AI inference local (YuNet + SFace ONNX); never auto-merge People profiles.
2. Keep SQLite WAL, `get_db(readonly=True)`, `get_db()`, Private Vault AES-GCM, and Controller/Online TM security intact.
3. Connect any React/Vite frontend to the real Python backend APIs—never replace real backend logic with mocks.

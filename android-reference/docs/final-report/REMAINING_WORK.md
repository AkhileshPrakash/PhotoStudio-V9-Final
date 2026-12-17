# PhotoStudio Android — Remaining Work & Open Gates

## 1. Environment & Hardware-Gated Validation (Pending Device / LAN Access)
1. **Live Ubuntu Desktop E2E (`https://192.168.1.5:8765`):**
   - Generate a fresh `MOB-XXXXXX` pairing code on the Ubuntu desktop and test live pairing, token rotation, differential sync, chunked upload/resume, SSE events (`/events/stream`), People face reviews, AI task execution, Wake-on-LAN, and APK self-update download/install.
2. **Physical Samsung Devices & Samsung Secure Folder (`M51`, `S23 FE`):**
   - Install PhotoStudio in both Personal and Samsung Secure Folder profiles to verify separate `installation_id`, Keystore isolation, `.nomedia` vault storage, and independent PC pairing.
   - Run `:core:media:connectedDebugAndroidTest` (including `RoomMigration3To4Test`) and `:app:connectedDebugAndroidTest` via ADB.
   - Visually inspect Midnight Glass + Lime Green defaults, expandable floating capsule Bento drawer, 3-tier `VisualEffectsMode` (`Premium Glass`, `Balanced Glass`, `Performance`), and optional preserved themes on real phone and tablet viewports.
3. **Hardware Cast / DLNA Renderer Verification:**
   - Test Chromecast (`RemoteCastPlayer`) and DLNA/UPnP TV (`DlnaUpnpClient` + `LocalCastMediaServer`) against a physical LAN renderer.

## 2. Visual Design Reference Screenshots (If Literal Replication Desired)
- Neither the earlier Mobbin/Pinterest URLs nor screenshot attachments for the conceptual iDraft / Expandable Nav / Palette / Lime-Green prompt could be rendered in this headless build container (see `docs/design/REFERENCE_ANALYSIS.md`). Runtime Compose preview rendering / UI screenshots require an attached ADB device or Android Studio Layout Inspector.

## 3. Desktop Controller Follow-Ups (See `docs/integration/DESKTOP_REQUIRED_CHANGES.md` & `docs/design/`)
- Align live `/api/mobile/v1/openapi.json` `info.version` to `1.1.1-ps7.0.0` and populate `components.schemas`.
- Always include full 64-char `cert_sha256` alongside `cert_sha256_prefix` in QR pairing payloads.
- Complete SQLite persistence for `POST /api/mobile/v1/albums/items` and advertise `"album_item_mutations": true`.
- Integrate `docs/design/design-tokens.json` and the PySide6 reference modules under `docs/design/desktop_ui/` (`photostudio_theme.py`, `glass_widgets.py`) into the Ubuntu desktop repository per `docs/design/DESKTOP_UI_AGENT_PROMPT.md` (the desktop repo is not present in this workspace).

## 4. Git Branch Management
- Because `.git` metadata is not present in this cloud workspace snapshot, extract `exports/PhotoStudio-Android-source.zip` into your local Git clone and generate a local `debug.keystore` per `docs/final-report/ANDROID_STUDIO_HANDOFF.md` before building and committing onto branch `ai-development`.

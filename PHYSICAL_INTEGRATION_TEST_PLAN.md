# PhotoStudio V9 — Physical Hardware & Ecosystem Integration Test Plan (For Antigravity)

> **Rule:** Execute ALL tests below against an **isolated synthetic test library** (`--isolated`, port `8767`, `PHOTOSTUDIO_TEST_DB`) BEFORE ever mounting personal media or promoting over V7.

---

## 1. Phase 1 — Ubuntu Primary Desktop (Intel Core i3-10100, 8 GB RAM, Intel UHD 630)

1. **Dependency & Compilation Verification**:
   - Run `./scripts/antigravity-native-verify.sh`.
   - Confirm `cargo build --release` succeeds in `desktop-shell/src-tauri` and produces `photostudio-v9-desktop` (`.deb`).
2. **Native Cold/Warm Startup & Shutdown Benchmarking**:
   - Measure cold startup (cleared OS page cache) and warm startup to first interactive Bento frame.
   - Verify clean shutdown (`SIGTERM`) closes SQLite WAL cleanly (`PRAGMA integrity_check = ok`) with zero orphaned `ffmpeg` or worker subprocesses.
3. **Live WebKitGTK UI & Screenshot Capture**:
   - Capture screenshots at `1366×768`, `1920×1080`, and `2560×1440` across `midnight_glass` + `lime_pulse`, `glass_full`, `glass_balanced`, `glass_lightweight`, `opaque_performance`, and light theme.
   - Verify 60 FPS scrolling on 10,000+ indexed real thumbnails with GPU compositor telemetry (`WEBKIT_INSPECTOR_SERVER`).
4. **Local YuNet + SFace ONNX Verification**:
   - Install local `.onnx` weights in `~/.local/share/photostudio/models/`.
   - Verify `>= 0.90` auto-assign, `0.70–0.89` Pending Face Review queue, and strict non-merge invariant (`manualOnlyPeopleLock = true`).
5. **Real Hardware VA-API / QSV Video-to-Picture Verification**:
   - Run `python3 scripts/benchmark-video-to-picture.py` with `/dev/dri/renderD128` active on 1080p 60fps & 4K H.264/HEVC phone clips.
   - Verify extracted pictures appear in Gallery, Albums, Person Sorting Drafts, and encrypted Private Vault, and confirm original video SHA-256 is unchanged.
6. **External Drive Disconnection & Recovery Test**:
   - Unplug test USB drive during idle and active browsing; verify instant transition to **Read-Only Degraded Mode** without crashing or deleting DB records; re-plug and verify clean recovery.

---

## 2. Phase 2 — Physical Android RC2 Pairing (Samsung Galaxy M51 & Galaxy S23 FE)

1. Pair installed `com.photostudio.gallery` (`0.2.0-rc2`, vc `3`) over LAN and private Tailscale against isolated Ubuntu controller (`https://<UBUNTU_IP>:8767`).
2. Verify all 56 frozen OpenAPI routes (`1.1.1-ps7.0.0`): library browsing, thumbnail streaming, chunked photo/video backup, two-way sync diff, Pending Face Review decisions, Remote Task Control (pause/resume/cancel V2P & AI jobs), and Dual-Gate Private Vault unlock (`X-PhotoStudio-Private-Auth: 1` + `X-PhotoStudio-Private-Session`).
3. Verify Online Task Manager remains unreachable directly on LAN (`127.0.0.1:8772`) and accessible exclusively via authenticated private `tailscale serve`.

---

## 3. Phase 3 — Secondary Windows 10/11 Laptop Distributed Worker

1. Run `desktop-shell/windows/install-windows.ps1` and `launch-windows-worker.ps1` targeting port `8767`.
2. Approve the worker's Ed25519 fingerprint in Ubuntu Desktop -> `Connected Devices`.
3. Dispatch a multi-video Video-to-Picture + Face Scan batch; verify lease assignment, CPU/RAM throttling (`<= 50%` CPU on i3 laptop), mid-job disconnect recovery (automatic lease reclaim by Ubuntu controller), and Wake-on-LAN (`/api/mobile/v1/workers/wol`).

---

## 4. Phase 4 — 2-Hour Sustained Stability & Memory Leak Soak Test

- Run continuous background indexing + Video-to-Picture batch jobs while actively scrolling Gallery and switching themes every 60 seconds for 2 hours.
- Monitor total combined RSS (WebKitGTK + Python Controller + FFmpeg) via `ps`/`smem`; verify RSS plateaus cleanly below `2.5 GB` on 8 GB RAM hardware with zero OOM kills and responsive foreground UI (`< 16.7 ms` frame budget).

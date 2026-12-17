# 11 — Complete Bug Tracker (QA-001 through QA-041)

Source Matrix Commit: `f7500f0` on `v9/remediation-20261213` | Exported HEAD: `dde633cb1fafe7eb6a39cc40734d8f1b98356a9c`

## Highlighted Late-Stage Bugs & Verification Notes
- **QA-032 (Verified physical M51):** Fixed extension-preserving MIME inference in `SyncEngine.kt` and `DesktopConnectionViewModel.kt` (`ab68c52`).
- **QA-033 (Verified physical M51):** Updated manual HTTPS pairing default port hint to `8767` in `PcControllerScreen.kt` (`5bb7a8d`).
- **QA-034 & QA-035 (Verified WebKitGTK 4.1):** Async Media Health integrity scanner and immediate People summary refresh (`5bb7a8d`, `ab68c52`).
- **QA-036 (Fixed; isolated GUI verified):** Decoupled active-library health counts from 500-row display, excluded hidden/orphan records, removed 5,000-item cap, added pagination (`14129d2`).
- **QA-037 (Fixed; isolated GUI verified):** Preserved gallery selection across navigation to People (`14129d2`).
- **QA-038 (Fixed; isolated GUI verified):** Filtered reference enrollment to quality-approved faces + on-demand isolated detection (`ac87905`, `47d400e`).
- **QA-039, QA-040, QA-041 (Fixed; physical M51 GUI verified):** Android `local_items` adapter, enabled-rule download scoping, and SHA-256 duplicate download prevention (`2242613`, `f0e0723`, `f7500f0`).
- **Commit `dde633c` (Pending live M51 verification):** Honors sync rule direction for Android transfers.

## Full QA-001 through QA-041 Matrix
| Bug ID | Status | Details / Scope |
|---|---|---|
| QA-001 | Verified (isolated) | Mode A (readonly_preview) -> Mode B (functional_test, create_new_backup=True) created backups/pre_functional_test_baseline.db cleanly in isolated runtime. Original drive /run/media/akhilesh/AKHILESH was left untouched. |
| QA-002 | Verified | Verified in WebKitGTK 4.1 AI Face Review: clicked Confirm All Matching (1) for SynthPersonQA002; SQLite persisted confirmed. |
| QA-003 | Verified | Task lifecycle verified in pytest (68/68), cross-device E2E, and 100/500/1000-image distributed benchmarks. |
| QA-004 | Verified | Verified in WebKitGTK 4.1 V2P: decoded 320x240 frame preview, continuous playback 00:01.000->00:02.474, Pause, Seek to 00:02.000, and extracted 2 valid JPEGs (12,569 & 12,126 bytes). |
| QA-005 | Verified | Root cause confirmed: WebKitGTK 4.1 accepts ctx.filter as a property but silently ignores it on drawImage(). Replaced with pixel-level ImageData adjustment pass in QuickEditorView.tsx; live canvas mean moved 103.33 -> 186.0 and exported PNG changed from [100,100,115] to [189,192,194.5]. |
| QA-006 | Verified | Same root cause as QA-005: pixel-level saturation/sepia/hue-rotate presets implemented in QuickEditorView.tsx with cached HTMLImageElement; original SHA-256 unchanged. |
| QA-007 | Verified | Added /api/desktop/v1/duplicates/scan and Scan for Duplicates UI; verified in test_phase3_desktop_remediation.py and Vite build. |
| QA-008 | Verified | End-to-end duplicate scan-to-review persistence verified in test_phase3_desktop_remediation.py. |
| QA-009 | Implemented | Added Restore & Unhide download button in PrivateVaultView.tsx; AES-256-GCM crypto verified in Vitest (25/25); Wayland password/download in owner checklist. |
| QA-010 | Previously resolved | Pinned Tailscale SSH alias photostudio-windows verified. |
| QA-011 | Verified | Same-socket _PinnedHTTPSConnection/_PinnedHTTPSHandler (no CERT_NONE), redirect pinning test, SAN on new controller certs; verified in test_phase1_remediation.py & test_priority2_verification.py. |
| QA-012 | Verified | Fresh verified SQLite backup with .meta.json SHA-256/counts and stale-reuse refusal; verified in test_phase1_remediation.py. |
| QA-013 | Verified | Plain WheelEvent inside WebKitGTK 4.1 Photo Viewer zoomed 100% -> 126%. |
| QA-014 | Verified (scoping noted) | O(k) pathToIndex selection ran in 1ms across 35 rendered virtualized cards from 200-item library; physical Wayland shift-drag visual check noted in owner list. |
| QA-015 | Verified | WebKitGTK 4.1 played H.264/AAC MP4 continuously (t0=0 -> t1=1.28s, readyState=4, paused=false) with Play/Pause, Seek +5s, Mute, Volume slider present. |
| QA-016 | Implemented | QuickEditorView fetch->Blob->objectURL + imageLoaded guard prevents 300x150 black PNG Save Copy. |
| QA-017 | Verified (GUI Session 2) | Visually verified via PrintWindow in Windows Session 2: clicking Pause/Resume while Disconnected kept State: Disconnected / Controller: Not Paired (no false Connected & Running). |
| QA-018 | Verified | DesktopConnectionViewModel triggers auto-reconnect once sessionStore loads; physically verified 'PC Online' on M51. |
| QA-019 | Verified | Added /api/desktop/v1/duplicates/ignore and wired store; verified in test_phase3_desktop_remediation.py. |
| QA-020 | Verified | Added synchronous /api/desktop/v1/trash/move & restore and wired store; verified in test_phase3_desktop_remediation.py. |
| QA-021 | Implemented | MoreFoundationScreen duplicate review AlertDialog wired with Compare Side-by-Side and Move Copy to Trash; APK built and installed on M51. |
| QA-022 | Verified | Updated worker.py deployed to PhotoStudioWorkerV9Test, PhotoStudioV9Worker running single instance with live Online heartbeats; Windows OS reboot test requires owner approval. |
| QA-023 | Implemented | DesktopConnectionViewModel tracks rawRemoteFetchedCount and auto-advances up to 5 pages for PHOTOS/VIDEOS filter; APK built and installed on M51. |
| QA-024 | Verified | Deterministic port 18767 + WebsiteDataManager + backend /api/desktop/v1/ui_prefs fallback persistence verified in test_priority2_verification.py and smoke test. |
| QA-025 | Verified | _handle_submit validates worker status, lease expiry, media_paths_json membership, and media_id atomically; verified in test_phase1_remediation.py. |
| QA-026 | Verified | _handle_submit rejects empty/incomplete results, accepts legitimate zero-face results, and preserves idempotent retries; verified in test_phase1_remediation.py & test_priority2_verification.py. |
| QA-027 | Implemented | PhotoStudioRootScreen applies startupTab once DataStore preferences load without overriding user navigation; APK built and installed on M51. |
| QA-028 | Verified | online_task_server.py parses scope_type, policy, device_id, removes duplicate route; verified via live HTTPS test in test_phase2_remediation.py and E2E. |
| QA-029 | Verified | QuickEditorView cross-origin fetch() omitted credentials: 'include', causing 401 on canvas load; fixed and re-verified. |
| QA-030 | Verified | Fixed _redirect_root ./ -> / (7498b4b) and updated user-facing headings to PhotoStudio V9 (2ac52ee), deployed live on PID 1903765. |
| QA-031 | Verified (exported pixels) | Added Crop & Rotate Undo/Redo history in PhotoEditorScreen.kt; verified parent IconButton states AND exported JPEG shapes on M51: orig [600,800,3], Rotate 90 [800,600,3], Rotate 90+Undo [600,800,3]. |
| QA-032 | Verified (physical M51) | Fixed BOTH SyncEngine.kt and DesktopConnectionViewModel.kt to infer MIME type from file extension. Verified on physical M51: qa_dl_sample.png (1703 B, exact_name_match=true, sha_match=true), qa_dl_sample.jpg (1967 B, exact_name_match=true, sha_match=true), qa_dl_sample.mp4 (11494 B, exact_name_match=true, sha_match=true). |
| QA-033 | Verified (physical M51) | PcControllerScreen.kt defaults manual HTTPS pairing portInput to 8767 with supportingText "V9: 8767 · V7: 8765", preserving ContractVersion.DEFAULT_HTTPS_PORT (8765). Physically verified on M51 plus custom-port pairing to 18794. |
| QA-034 | Verified (WebKitGTK 4.1 + SQLite) | Implemented full async, cancellable, batched media integrity scanner (media_health_service.py + desktop_bridge.py + controller_server.py + ToolsAndManagementViews.tsx). Verified on 7 synthetic files in WebKitGTK 4.1: before scan Verified Healthy=0, Not Yet Checked=7, no false pass; after clicking Scan Unchecked: Verified Healthy=3 (valid.jpg, valid.png, valid.mp4), Not Yet Checked=0, Needs Attention=4 (corrupt.jpg, truncated.jpg, missing.jpg, corrupt.mp4) persisted in SQLite media_health. |
| QA-035 | Verified (WebKitGTK 4.1) | LibraryViews.tsx refreshes summaryRows immediately on createPerson. Verified in WebKitGTK 4.1: newly created CODEX Retest Person appeared immediately without navigating away. |
| QA-036 | Fixed; isolated GUI verified | Active-library counts, full default scan coverage and issue pagination; verified 3007-item scan, 607-issue two-page GUI and targeted regressions. Physical installed runtime not yet deployed. |
| QA-037 | Fixed; isolated GUI verified | Preserve selected photo when navigating to People and detect references on demand in isolated mode; GUI reference enrollment and separate GUI review confirmation persisted. |
| QA-038 | Fixed; isolated GUI verified | Only detected faces passing recognition quality checks are offered as references. A quality-approved reference matched for review; non-face images did not match. |
| QA-039 | Fixed; physical M51 GUI verified | Android sync response upload and conflict types adapted; synthetic GUI upload SHA-256 matched. |
| QA-040 | Fixed; manual physical M51 GUI verified | Scoped PC-to-phone additions to enabled rules excluding private and trash; downloaded synthetic SHA-256 matched. Automatic sync remains unverified. |
| QA-041 | Fixed; physical M51 GUI verified | Content-hash comparison prevented another download in repeated synthetic GUI sync. Existing pre-fix copies removed. |

# PhotoStudio V9 — Static & Runtime Security Audit Report

## Boundaries & Guarantees Audited
1. **Path Traversal & Symlink Escape**:
   - `_resolve_desktop_path()`, `_resolve_desktop_output_dir()`, and `_try_read_existing_crop()` resolve paths cleanly, reject `..` parts and NUL bytes, and strictly enforce containment inside `SOURCE_DIR`, `APP_DIR`, `V9_TEST_OUTPUT_DIR`, or `AI_FACE_DIR`. Verified by `test_03_face_crop_cookie_auth_and_cache_headers` (`404` on `../../etc/passwd`) and `test_06_corrupt_video_and_path_traversal_rejection`.
2. **Loopback & Network Surface Control**:
   - `/api/desktop/v1/bootstrap` strictly rejects non-loopback client IPs (`403`).
   - Online Task Manager stays bound strictly to `127.0.0.1` (`PHOTOSTUDIO_ONLINE_TM_HOST=127.0.0.1`).
   - `ps_desktop_sid` cookie uses `HttpOnly; SameSite=Lax; Path=/api/` verified via `hmac.compare_digest` over SHA-256 hash; never logged or exported.
3. **Private Vault & Safe Preview Isolation**:
   - `private_media` rows are excluded from `build_library_snapshot`, `get_library_page`, `get_thumbnail_cached_or_generate`, and `/api/mobile/v1/media/stream/`.
   - `PHOTOSTUDIO_SAFE_PREVIEW_MODE=1` blocks write POST endpoints (`403`) and confines all V2P / trim outputs strictly to `V9_TEST_OUTPUT_DIR`.
4. **People Profile Non-Merge Lock & Worker Package Security**:
   - Manual-only People invariant preserved across backend and UI (`PeopleView` + `usePhotoStudioStore.ts`).
   - Ed25519 worker update manifest signature & ZIP slip rejection verified passing in `test_r2_worker_security.py`.
5. **Local-Only AI Inference & OpenAPI Contract**:
   - Zero cloud vision APIs; YuNet (`228K`) + SFace (`37M`) run locally via OpenCV DNN / ONNX.
   - `PhotoStudio-Contracts/openapi.yaml` (`56` paths / `62` operations, `1.1.1-ps7.0.0`) remains untouched and verified in `parity.test.ts`.

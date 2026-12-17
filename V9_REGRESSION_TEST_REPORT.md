# PhotoStudio V9 — Final Regression Test Report

Executed after final source edits and isolated installation:

## 1. Python Automated Suite (`pytest`) — `25 passed in 7.43s`
- `photostudio/tests/test_v9_optimization_and_scale.py` (`5/5` passed): People summary/detail tabs, Pending reviews pagination beyond 1,000-row cap (`1,250` synthetic rows), Face crop cookie auth & traversal block, Adaptive performance profiles + V2P 50ms preview cache, 40-thread concurrent burst & 100k SQLite index plan.
- `photostudio/tests/test_v9_native_integration.py` (`5/5` passed): Isolated data dir & offline drive guard, Bootstrap/CORS/V2P/FFmpeg trim, V2P people fallback, real YuNet+SFace ONNX check, Safe preview mode mutation block & output confinement.
- `photostudio/tests/test_video_to_picture.py` (`8/8` passed): FFprobe inspection, manual/interval/range/fixed/best_picture modes, portrait orientation, SHA-256 invariance, corrupt video rejection, immediate cancellation, end-to-end HTTP bridge.
- `photostudio/tests/test_core.py` (`3/3` passed): Vault crypto, file digest & thumbnail, smart crop & quality.
- `photostudio/tests/test_r2_worker_security.py` (`4/4` passed): Worker update signature & path traversal protections, unique recovery paths.

*(Note: legacy PySide6 interactive fixture test `test_ai_review_stress.py` requires `QApplication` fixture and is not part of the GTK/WebKitGTK headless pytest suite.)*

## 2. TypeScript, Vitest & Production Vite Bundle
- `npx tsc --noEmit`: `0` errors.
- `npm test -- --run` (`src/tests/parity.test.ts`): **`21/21` passed in `999 ms`** (Design System parity, Settings/Modules parity, 56-path OpenAPI client contract, 100k virtualization bounds, dynamic CSS token/face-crop URL generation).
- `VITE_RUNTIME_MODE=native npm run build`: Passed in `2.25s` (`dist/assets/index-*.js` `114.83 kB` gzip).

## 3. Isolated Native Launch Smoke Test
- `~/.local/bin/photostudio-v9 --smoke-test`: `SMOKE_OK ui=http://127.0.0.1:46743 controller=https://127.0.0.1:8767 cert_pinned=True`.

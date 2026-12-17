# PhotoStudio V9 — Video to Picture Test Report

## 1. Real Native FFmpeg + FFprobe Backend Test Suite

- **Command Executed**:
  ```bash
  python3 -m unittest -v photostudio/tests/test_video_to_picture.py
  ```
- **Execution Time**: `10.534s`
- **Result**: **7 / 7 tests passed (`OK`)** using real `/usr/bin/ffmpeg` and `/usr/bin/ffprobe` on synthetically generated videos in isolated temporary directories.

### Individual Backend Test Cases Verified
1. `test_01_ffprobe_inspection_and_hwaccel_probe` — Verifies `ffprobe` stream inspection (`1280x720`, `24.0 fps`, `h264`, SHA-256 computation) and hardware accelerator detection (`vaapi`, `qsv`, `vdpau`, `drm`, `opencl`).
2. `test_02_manual_exact_timestamp_and_formats` — Extracts exact decoded frames at `0.5s`, `1.25s`, and `2.1s` across `JPG`, `PNG`, `WebP`, `TIFF`, and `BMP`, verifying magic bytes and exact dimensions (`1280x720`).
3. `test_03_time_interval_and_range_extraction_preserves_video_hash` — Extracts frames every `0.5s` inside `[0.5s, 2.0s]` and verifies that the source video SHA-256 digest before and after extraction is identical (`originalHashVerified === True`).
4. `test_04_fixed_count_and_best_picture_modes` — Verifies `fixed_count` (`4` frames) and `best_picture` (`top 2` ranked frames) including EOF boundary clamping (`max_valid_ts`) and quality score metrics (`sharpness_score`, `brightness_score`, `contrast_score`, `dhash_hex`).
5. `test_05_portrait_aspect_ratio_and_non_colliding_filenames` — Tests a `720x1280` portrait video with downscaling (`max_height=640` -> `360x640`), verifies no artificial upscaling when `max_width=4000`, and confirms non-colliding `_001` suffix generation when extracting twice to the same output directory.
6. `test_06_corrupt_video_and_path_traversal_rejection` — Confirms that corrupt/truncated video files raise a clean error without leaving partial `.ps9_tmp_*` files behind, and that `../` or null-byte output paths raise `ValueError`.
7. `test_07_cancellation_stops_immediately` — Verifies that triggering `cancel_check` during frame analysis halts extraction immediately, returns `status: "Cancelled"`, and leaves the source video untouched.

---

## 2. Frontend Vitest Unit & Contract Suite

- **Command Executed**:
  ```bash
  npm run test
  ```
- **Execution Time**: `869ms` (`196ms` test execution)
- **Result**: **20 / 20 tests passed (`1 passed test file, 20 passed tests`)**

### Key Video-to-Picture & Platform Parity Assertions Verified
- `exposes 24 customizable modules (23 Android RC2 base modules + dedicated Video to Picture) with core safety locks`
- `formats Video-to-Picture filenames, defaults, and additive API endpoints without mutating the 56 frozen mobile OpenAPI paths`:
  - `formatV2PTimestampToken(14.375) === '00h00m14s375ms'`
  - `formatV2POutputFilename(...) === 'Birthday_Reel_1080p_00h00m14s375ms_f000431_0003.webp'`
  - `FROZEN_OPENAPI_56_PATHS.length === 56`
- `applies hardware-tuned presets across all 6 Performance Profiles` (`battery_saver`, `smooth_ui`, `balanced`, `automatic`, `maximum_processing`, `custom`)
- `bounds rendered DOM items to <= 72 at top, middle, and bottom of a 100,000-item library`
- `verifies .env.example contains zero uncommented KEY=VALUE lines so AI Studio never prompts for credentials`

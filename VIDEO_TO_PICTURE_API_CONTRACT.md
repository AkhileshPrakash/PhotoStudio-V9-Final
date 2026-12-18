# PhotoStudio V9 — Video to Picture API Contract

## 1. Frozen Mobile OpenAPI Contract Preservation (`1.1.1-ps7.0.0`)

The existing 56 frozen OpenAPI paths (62 operations) in `/PhotoStudio-Contracts/openapi.yaml` remain **100% unmodified** so the physical Android RC2 APK (`com.photostudio.gallery` `0.2.0-rc2`, versionCode `3`) retains full compatibility.

All Video-to-Picture endpoints are **additive desktop bridge routes** under `/api/desktop/v1/v2p/*` (and reuse existing `/api/mobile/v1/tasks/*` and `/api/mobile/v1/workers/*` routes for remote task monitoring and Windows worker distribution).

---

## 2. Additive Desktop Video-to-Picture Endpoints

### 2.1 `POST /api/desktop/v1/v2p/inspect`
Inspects a local video file using `ffprobe` (`VideoToPictureService.inspect_video`) and returns stream metadata and available hardware accelerators.

**Request JSON:**
```json
{
  "videoPath": "/media/photostudio/Library/2026/Dolomites_Drone_Reel.mp4"
}
```

**Response JSON (`200 OK`):**
```json
{
  "path": "/media/photostudio/Library/2026/Dolomites_Drone_Reel.mp4",
  "filename": "Dolomites_Drone_Reel.mp4",
  "size_bytes": 48210400,
  "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
  "duration_sec": 34.5,
  "width": 3840,
  "height": 2160,
  "fps": 29.97,
  "total_frames_est": 1034,
  "codec_name": "hevc",
  "pix_fmt": "yuv420p",
  "rotation": 0,
  "is_vfr": false,
  "is_hdr": false,
  "color_transfer": "bt709",
  "hwaccels": ["vaapi", "qsv"]
}
```

---

### 2.2 `POST /api/desktop/v1/v2p/frame_preview`
Extracts a single decoded video frame at `timestampSec` without player chrome or overlays, and returns frame quality metrics (`sharpness_score`, `brightness_score`, `contrast_score`, `overall_quality`, `dhash_hex`).

**Request JSON:**
```json
{
  "videoPath": "/media/photostudio/Library/2026/Dolomites_Drone_Reel.mp4",
  "timestampSec": 14.375,
  "outputFormat": "jpg",
  "jpegQuality": 94
}
```

---

### 2.3 `POST /api/desktop/v1/v2p/extract`
Starts or executes a single-video or batch Video-to-Picture extraction job (`VideoToPictureService.run_extraction_job`) and verifies that the source video SHA-256 hash is identical before and after extraction.

**Request JSON:**
```json
{
  "videoPaths": ["/media/photostudio/Library/2026/Dolomites_Drone_Reel.mp4"],
  "outputDir": "/media/photostudio/Library/2026/Extracted_Pictures/Dolomites_Drone_Reel",
  "config": {
    "mode": "best_picture",
    "best_count": 8,
    "skip_blurry": true,
    "skip_dark": true,
    "skip_overexposed": true,
    "skip_black": true,
    "skip_near_identical": true,
    "min_quality_threshold": 28.0,
    "min_time_gap_sec": 0.5,
    "output_format": "jpg",
    "jpeg_quality": 94,
    "preserve_aspect_ratio": true,
    "filename_pattern": "{video}_{timestamp}_{seq}.{ext}",
    "hwaccel_mode": "auto"
  }
}
```

**Response JSON (`200 OK`):**
```json
{
  "status": "Completed",
  "extractedCount": 8,
  "firstFrameMs": 410.61,
  "totalElapsedMs": 2661.02,
  "picturesPerSec": 1.88,
  "originalHashVerified": true
}
```

---

### 2.4 `GET /api/desktop/v1/v2p/tasks`
Lists active, paused, completed, and cancelled Video-to-Picture extraction tasks (`v2p_manual`, `v2p_interval`, `v2p_scene`, `v2p_smart`, `v2p_people`, `v2p_batch`).

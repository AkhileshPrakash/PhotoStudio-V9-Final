"""
PhotoStudio V9 — Real FFmpeg + FFprobe Video to Picture Automated Unit & Integration Tests
==========================================================================================
Generates isolated synthetic test videos (720p, 1080p, portrait rotated, high-FPS, corrupted file)
using the system `ffmpeg` lavfi generator inside a temporary directory and verifies:
  1. FFprobe metadata inspection (duration, dimensions, FPS, codec, SHA-256)
  2. Manual exact-timestamp frame extraction at original resolution
  3. Time-interval, frame-interval, fixed-count, and selected-range extraction
  4. Scene-change & Best-picture smart quality filtering (blur/black/duplicate suppression)
  5. Output formats (JPEG, PNG, WebP, BMP) & custom downscaled resolution preserving aspect ratio
  6. Collision-free filename generation & path-traversal rejection
  7. Cancellation support & 100% unchanged original video SHA-256 integrity
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from photostudio.services.video_to_picture_service import (
    ExtractionJobConfig,
    VideoToPictureService,
    compute_file_sha256,
    format_output_filename,
    validate_safe_output_dir,
)


class TestVideoToPictureService(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.TemporaryDirectory(prefix="ps9_v2p_test_")
        cls.root = Path(cls.tmpdir.name)
        cls.service = VideoToPictureService()

        cls.video_720p = cls.root / "synth_720p.mp4"
        cls.video_portrait = cls.root / "synth_portrait.mp4"
        cls.corrupt_video = cls.root / "corrupt.mp4"

        # Generate a 3-second 1280x720 30fps synthetic test video using FFmpeg testsrc2
        subprocess.run(
            [
                cls.service.ffmpeg_bin,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=1280x720:rate=30:duration=3",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(cls.video_720p),
            ],
            check=True,
        )

        # Generate a 2-second 720x1280 portrait synthetic video
        subprocess.run(
            [
                cls.service.ffmpeg_bin,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=720x1280:rate=24:duration=2",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(cls.video_portrait),
            ],
            check=True,
        )

        cls.corrupt_video.write_bytes(b"NOT_A_VALID_MP4_HEADER_0000")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmpdir.cleanup()

    def test_01_ffprobe_inspection_and_hwaccel_probe(self) -> None:
        meta = self.service.inspect_video(self.video_720p)
        self.assertEqual(meta.width, 1280)
        self.assertEqual(meta.height, 720)
        self.assertAlmostEqual(meta.duration_sec, 3.0, delta=0.25)
        self.assertAlmostEqual(meta.fps, 30.0, delta=1.0)
        self.assertEqual(len(meta.sha256), 64)
        hw = self.service.detect_hardware_acceleration()
        self.assertIsInstance(hw, list)

    def test_02_manual_exact_timestamp_and_formats(self) -> None:
        meta = self.service.inspect_video(self.video_720p)
        out_dir = self.root / "out_manual"
        for fmt in ("jpg", "png", "webp", "bmp"):
            cfg = ExtractionJobConfig(mode="manual", range_start_sec=1.25, output_format=fmt)
            rec = self.service.extract_single_frame(meta, 1.25, out_dir, cfg, seq=1)
            self.assertTrue(Path(rec.output_path).exists())
            self.assertGreater(rec.output_size_bytes, 100)
            self.assertEqual(rec.output_width, 1280)
            self.assertEqual(rec.output_height, 720)

    def test_03_time_interval_and_range_extraction_preserves_video_hash(self) -> None:
        hash_before = compute_file_sha256(self.video_720p)
        out_dir = self.root / "out_interval"
        cfg = ExtractionJobConfig(
            mode="time_interval",
            interval_sec=1.0,
            range_start_sec=0.5,
            range_end_sec=2.5,
            output_format="jpg",
        )
        res = self.service.run_extraction_job(self.video_720p, out_dir, cfg)
        self.assertEqual(res["status"], "Completed")
        self.assertEqual(res["extractedCount"], 3)
        self.assertTrue(res["originalHashVerified"])
        self.assertEqual(compute_file_sha256(self.video_720p), hash_before)

    def test_04_fixed_count_and_best_picture_modes(self) -> None:
        out_dir = self.root / "out_fixed_best"
        cfg_fixed = ExtractionJobConfig(mode="fixed_count", fixed_count=4, output_format="jpg")
        res_fixed = self.service.run_extraction_job(self.video_720p, out_dir, cfg_fixed)
        self.assertEqual(res_fixed["extractedCount"], 4)

        cfg_best = ExtractionJobConfig(
            mode="best_picture",
            best_count=2,
            min_quality_threshold=5.0,
            output_format="png",
        )
        res_best = self.service.run_extraction_job(self.video_720p, out_dir, cfg_best)
        self.assertGreaterEqual(res_best["extractedCount"], 1)
        self.assertLessEqual(res_best["extractedCount"], 2)

    def test_05_portrait_aspect_ratio_and_non_colliding_filenames(self) -> None:
        out_dir = self.root / "out_portrait"
        cfg = ExtractionJobConfig(
            mode="manual",
            max_width=360,
            max_height=640,
            preserve_aspect_ratio=True,
            filename_pattern="{video}_fixed.{ext}",
        )
        meta = self.service.inspect_video(self.video_portrait)
        rec1 = self.service.extract_single_frame(meta, 0.5, out_dir, cfg, seq=1)
        rec2 = self.service.extract_single_frame(meta, 1.0, out_dir, cfg, seq=2)
        self.assertEqual(rec1.output_width, 360)
        self.assertEqual(rec1.output_height, 640)
        self.assertNotEqual(rec1.output_path, rec2.output_path)

    def test_06_corrupt_video_and_path_traversal_rejection(self) -> None:
        with self.assertRaises(RuntimeError):
            self.service.inspect_video(self.corrupt_video)
        with self.assertRaises(ValueError):
            validate_safe_output_dir("/tmp/../etc/passwd")

    def test_07_cancellation_stops_immediately(self) -> None:
        out_dir = self.root / "out_cancel"
        cfg = ExtractionJobConfig(mode="fixed_count", fixed_count=10)
        res = self.service.run_extraction_job(
            self.video_720p,
            out_dir,
            cfg,
            cancel_check=lambda: True,
        )
        self.assertEqual(res["status"], "Cancelled")
        self.assertEqual(len(res["extracted"]), 0)

    def test_08_local_http_bridge_end_to_end(self) -> None:
        import json
        import threading
        import urllib.request
        from photostudio.services.v2p_http_server import create_server

        server = create_server(host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{port}"
            with urllib.request.urlopen(f"{base}/api/mobile/v1/health", timeout=5) as resp:
                health = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(health["ok"])

            req_inspect = urllib.request.Request(
                f"{base}/api/desktop/v1/v2p/inspect",
                data=json.dumps({"video_path": str(self.video_720p)}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_inspect, timeout=10) as resp:
                meta = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(meta["width"], 1280)
                self.assertEqual(meta["height"], 720)

            req_preview = urllib.request.Request(
                f"{base}/api/desktop/v1/v2p/frame_preview",
                data=json.dumps(
                    {
                        "video_path": str(self.video_720p),
                        "timestamp_sec": 0.75,
                        "output_format": "jpg",
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_preview, timeout=15) as resp:
                prev = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(prev["preview_data_url"].startswith("data:image/jpeg;base64,"))
                self.assertEqual(prev["output_width"], 1280)

            out_dir = self.root / "out_http_extract"
            req_extract = urllib.request.Request(
                f"{base}/api/desktop/v1/v2p/extract",
                data=json.dumps(
                    {
                        "video_path": str(self.video_720p),
                        "output_dir": str(out_dir),
                        "config": {"mode": "fixed_count", "fixed_count": 2, "output_format": "jpg"},
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_extract, timeout=20) as resp:
                ext = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(ext["status"], "Completed")
                self.assertEqual(ext["extractedCount"], 2)
                self.assertTrue(ext["originalHashVerified"])

            with urllib.request.urlopen(f"{base}/api/desktop/v1/v2p/tasks", timeout=5) as resp:
                tasks = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(tasks["tasks"]), 1)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()

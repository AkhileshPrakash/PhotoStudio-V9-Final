"""PhotoStudio V9 Native Integration Tests (Config, Controller Bridge, V2P, AI, Trim, Preferences)."""
from __future__ import annotations

import importlib
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image


class TestV9NativeIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmpdir = tempfile.TemporaryDirectory(prefix="ps9_int_test_")
        cls.root = Path(cls.tmpdir.name)
        cls.data_dir = cls.root / "isolated_data"
        cls.lib_dir = cls.root / "library"
        cls.lib_dir.mkdir(parents=True, exist_ok=True)
        cls.db_path = cls.data_dir / "database" / "photostudio.db"

        cls._old_env = {
            k: os.environ.get(k)
            for k in ("PHOTOSTUDIO_DATA_DIR", "PHOTOSTUDIO_DRIVE", "PHOTOSTUDIO_TEST_DB", "PHOTOSTUDIO_MODEL_DIR", "PHOTOSTUDIO_SAFE_PREVIEW_MODE")
        }
        os.environ["PHOTOSTUDIO_DATA_DIR"] = str(cls.data_dir)
        os.environ["PHOTOSTUDIO_DRIVE"] = str(cls.lib_dir)
        os.environ["PHOTOSTUDIO_TEST_DB"] = str(cls.db_path)
        os.environ["PHOTOSTUDIO_MODEL_DIR"] = str(cls.root / "models")
        os.environ["PHOTOSTUDIO_SAFE_PREVIEW_MODE"] = "0"

        # Reload config, database, and path-bound services so isolated paths apply cleanly
        import photostudio.core.config as cfg
        import photostudio.core.database as db
        import photostudio.services.mobile_sync_service as mss
        import photostudio.services.desktop_bridge as dbr
        importlib.reload(cfg)
        importlib.reload(db)
        importlib.reload(mss)
        importlib.reload(dbr)
        cls.cfg = cfg
        cls.db = db
        db.init_db()

        # Generate synthetic photo & video in isolated library
        cls.sample_photo = cls.lib_dir / "2026" / "Trip" / "IMG_0001.jpg"
        cls.sample_photo.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (640, 480), color=(40, 120, 180)).save(cls.sample_photo)

        cls.sample_video = cls.lib_dir / "2026" / "Trip" / "VID_0001.mp4"
        ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
        subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=640x360:rate=24:duration=2.5",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(cls.sample_video),
            ],
            check=True,
        )

        with db.get_db() as conn:
            conn.execute(
                "INSERT INTO media(path, kind, date, size, width, height, hidden, fav) VALUES(?, 'photo', '2026-08-01T12:00:00', ?, 640, 480, 0, 1)",
                ("2026/Trip/IMG_0001.jpg", cls.sample_photo.stat().st_size),
            )
            conn.execute(
                "INSERT INTO media(path, kind, date, size, width, height, duration, hidden, fav) VALUES(?, 'video', '2026-08-01T12:05:00', ?, 640, 360, 2.5, 0, 0)",
                ("2026/Trip/VID_0001.mp4", cls.sample_video.stat().st_size),
            )
            conn.execute("INSERT OR IGNORE INTO albums(name, description) VALUES('Trips', 'Test album')")
            conn.execute("INSERT OR IGNORE INTO people(name, color) VALUES('Aarav', '#C5F568')")

    @classmethod
    def tearDownClass(cls) -> None:
        for k, v in cls._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        import photostudio.core.config as cfg
        import photostudio.core.database as db
        import photostudio.services.mobile_sync_service as mss
        import photostudio.services.desktop_bridge as dbr
        importlib.reload(cfg)
        importlib.reload(db)
        importlib.reload(mss)
        importlib.reload(dbr)
        cls.tmpdir.cleanup()

    def test_01_isolated_data_dir_and_drive_guard(self) -> None:
        self.assertEqual(self.cfg.APP_DIR, self.data_dir.resolve())
        self.assertEqual(self.cfg.MODEL_DIR, (self.root / "models").resolve())
        self.assertTrue(self.cfg.is_drive_mounted())

    def test_02_controller_bootstrap_cors_v2p_and_trim(self) -> None:
        import photostudio.services.controller_server as cs
        importlib.reload(cs)
        srv = cs.ControllerServer()
        port = srv.start(host="127.0.0.1", port=0)
        ctx = ssl._create_unverified_context()
        base = f"https://127.0.0.1:{port}"

        try:
            # 1. Health endpoint includes ok=True and reflects loopback Origin only
            req = urllib.request.Request(
                f"{base}/api/mobile/v1/health",
                headers={"Origin": "http://127.0.0.1:3000"},
            )
            with urllib.request.urlopen(req, context=ctx, timeout=5) as resp:
                self.assertEqual(resp.headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:3000")
                health = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(health.get("ok"))

            # Untrusted origin must NOT be reflected
            req_evil = urllib.request.Request(
                f"{base}/api/mobile/v1/health",
                headers={"Origin": "https://evil.example.com"},
            )
            with urllib.request.urlopen(req_evil, context=ctx, timeout=5) as resp:
                self.assertIsNone(resp.headers.get("Access-Control-Allow-Origin"))

            # 2. Protected desktop route must reject unauthenticated caller
            req_unauth = urllib.request.Request(f"{base}/api/desktop/v1/library/snapshot")
            with self.assertRaises(urllib.error.HTTPError) as ctx_err:
                urllib.request.urlopen(req_unauth, context=ctx, timeout=5)
            self.assertEqual(ctx_err.exception.code, 401)

            # 3. Bootstrap local desktop session on loopback
            req_boot = urllib.request.Request(
                f"{base}/api/desktop/v1/bootstrap",
                data=b"{}",
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_boot, context=ctx, timeout=5) as resp:
                boot = json.loads(resp.read().decode("utf-8"))
                self.assertIn("device_id", boot)
                self.assertIn("auth_token", boot)

            auth_headers = {
                "Content-Type": "application/json",
                "X-PhotoStudio-Mobile-Device": boot["device_id"],
                "X-PhotoStudio-Mobile-Token": boot["auth_token"],
            }

            # 4. Snapshot hydrates real SQLite WAL media, albums, and people
            req_snap = urllib.request.Request(f"{base}/api/desktop/v1/library/snapshot", headers=auth_headers)
            with urllib.request.urlopen(req_snap, context=ctx, timeout=5) as resp:
                snap = json.loads(resp.read().decode("utf-8"))
                self.assertGreaterEqual(len(snap["media"]), 2)
                self.assertGreaterEqual(len(snap["albums"]), 1)
                self.assertGreaterEqual(len(snap["people"]), 1)

            # 5. V2P inspect, frame_preview & extract through controller_server
            req_insp = urllib.request.Request(
                f"{base}/api/desktop/v1/v2p/inspect",
                data=json.dumps({"video_path": "2026/Trip/VID_0001.mp4"}).encode("utf-8"),
                headers=auth_headers,
                method="POST",
            )
            with urllib.request.urlopen(req_insp, context=ctx, timeout=10) as resp:
                meta = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(meta["width"], 640)
                self.assertEqual(meta["height"], 360)

            out_dir = self.lib_dir / "2026" / "Trip" / "Extracted"
            req_ext = urllib.request.Request(
                f"{base}/api/desktop/v1/v2p/extract",
                data=json.dumps(
                    {
                        "video_path": "2026/Trip/VID_0001.mp4",
                        "output_dir": str(out_dir),
                        "index_in_library": True,
                        "config": {"mode": "fixed_count", "fixed_count": 2, "output_format": "jpg"},
                    }
                ).encode("utf-8"),
                headers=auth_headers,
                method="POST",
            )
            with urllib.request.urlopen(req_ext, context=ctx, timeout=20) as resp:
                ext = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(ext["status"], "Completed")
                self.assertEqual(ext["extractedCount"], 2)
                self.assertTrue(ext["originalHashVerified"])

            # Verify extracted frames were indexed in SQLite media table
            with self.db.get_db(readonly=True) as conn:
                cnt = conn.execute("SELECT COUNT(*) FROM media WHERE kind = 'photo'").fetchone()[0]
                self.assertGreaterEqual(cnt, 3)

            # 6. Video trim produces non-destructive edited copy
            req_trim = urllib.request.Request(
                f"{base}/api/desktop/v1/editor/video/trim",
                data=json.dumps({"video_path": "2026/Trip/VID_0001.mp4", "start_sec": 0.2, "end_sec": 1.2}).encode("utf-8"),
                headers=auth_headers,
                method="POST",
            )
            with urllib.request.urlopen(req_trim, context=ctx, timeout=20) as resp:
                trim_res = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(trim_res["ok"])
                self.assertTrue(trim_res["original_preserved"])
                self.assertTrue(Path(trim_res["output_abs_path"]).is_file())

            # 7. Preferences sync round-trip
            req_pref_post = urllib.request.Request(
                f"{base}/api/mobile/v1/preferences/sync",
                data=json.dumps({"themeId": "midnight_glass", "accentId": "lime_pulse"}).encode("utf-8"),
                headers=auth_headers,
                method="POST",
            )
            with urllib.request.urlopen(req_pref_post, context=ctx, timeout=5) as resp:
                pref_res = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(pref_res["ok"])

            req_pref_get = urllib.request.Request(f"{base}/api/mobile/v1/preferences/sync", headers=auth_headers)
            with urllib.request.urlopen(req_pref_get, context=ctx, timeout=5) as resp:
                pref_get = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(pref_get["preferences"]["themeId"], "midnight_glass")
        finally:
            srv.stop()

    def test_03_v2p_people_mode_graceful_without_models(self) -> None:
        from photostudio.services.video_to_picture_service import ExtractionJobConfig, VideoToPictureService
        svc = VideoToPictureService()
        out_dir = self.root / "v2p_people_nomodel"
        cfg = ExtractionJobConfig(mode="people", target_people=["Aarav"], max_output_count=3)
        res = svc.run_extraction_job(self.sample_video, out_dir, cfg)
        self.assertEqual(res["status"], "Completed")
        self.assertTrue(res["originalHashVerified"])
        # Without models in cls.root/models, check graceful handling if ~/.local/share/photostudio/models also absent
        if not self.cfg.YUNET_MODEL_PATH.is_file():
            self.assertIn("aiWarning", res)

    def test_04_real_yunet_sface_onnx_engine_when_models_present(self) -> None:
        shared_models = Path.home() / ".local" / "share" / "photostudio" / "models"
        yunet = shared_models / "face_detection_yunet_2023mar.onnx"
        sface = shared_models / "face_recognition_sface_2021dec.onnx"
        if not (yunet.is_file() and sface.is_file()):
            self.skipTest("Shared YuNet/SFace ONNX models not present")

        import numpy as np
        import photostudio.ai.face_engine as fe
        fe.YUNET_MODEL_PATH = yunet
        fe.SFACE_MODEL_PATH = sface
        engine = fe.FaceEngine()
        engine._ensure_models()
        # Deterministic inference check on synthetic BGR image (no crash, valid output list)
        blank = np.zeros((320, 320, 3), dtype=np.uint8)
        faces = engine.detect_and_embed_bgr(blank)
        self.assertIsInstance(faces, list)

        # Verify L2-normalized scoring and threshold invariants
        v1 = np.ones((1, 128), dtype=np.float32)
        v1 /= np.linalg.norm(v1)
        conf_1ref, top_sim, cons, _comp, _csim = fe.score_face_against_references(v1[0], v1)
        self.assertAlmostEqual(top_sim, 1.0, places=5)
        self.assertEqual(cons, 1)
        # Single ref routes to review (0.88) per multi-ref consensus rule; >=2 refs -> >=0.90
        self.assertEqual(conf_1ref, 0.88)
        v2 = np.vstack([v1, v1])
        conf_2ref, top_sim2, cons2, _, _ = fe.score_face_against_references(v1[0], v2)
        self.assertEqual(cons2, 2)
        self.assertGreaterEqual(conf_2ref, 0.90)

    def test_05_safe_preview_mode_blocks_mutations_and_confines_outputs(self) -> None:
        import photostudio.services.controller_server as cs
        importlib.reload(cs)
        old_safe = os.environ.get("PHOTOSTUDIO_SAFE_PREVIEW_MODE")
        os.environ["PHOTOSTUDIO_SAFE_PREVIEW_MODE"] = "1"
        srv = cs.ControllerServer()
        port = srv.start(host="127.0.0.1", port=0)
        ctx = ssl._create_unverified_context()
        base = f"https://127.0.0.1:{port}"
        try:
            req_boot = urllib.request.Request(
                f"{base}/api/desktop/v1/bootstrap",
                data=b"{}",
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req_boot, context=ctx, timeout=5) as resp:
                boot = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(boot["safe_preview_mode"])

            auth_headers = {
                "Content-Type": "application/json",
                "X-PhotoStudio-Mobile-Device": boot["device_id"],
                "X-PhotoStudio-Mobile-Token": boot["auth_token"],
            }

            # Destructive/mutating routes must return 403 in safe preview mode
            for path, payload in (
                ("/api/mobile/v1/trash/move", {"paths": ["2026/Trip/IMG_0001.jpg"]}),
                ("/api/mobile/v1/media/move", {"paths": ["2026/Trip/IMG_0001.jpg"], "dest_folder": "Other"}),
                ("/api/mobile/v1/reviews/decide", {"person_name": "Aarav", "path": "x.jpg", "decision": "confirm"}),
                ("/api/desktop/v1/sorting/drafts", {"sortingDrafts": {"a.jpg": "Aarav"}}),
            ):
                req_mut = urllib.request.Request(
                    f"{base}{path}",
                    data=json.dumps(payload).encode("utf-8"),
                    headers=auth_headers,
                    method="POST",
                )
                with self.assertRaises(urllib.error.HTTPError) as err_ctx:
                    urllib.request.urlopen(req_mut, context=ctx, timeout=5)
                self.assertEqual(err_ctx.exception.code, 403)

            # V2P extract must redirect output strictly under V9_TEST_OUTPUT_DIR
            req_ext = urllib.request.Request(
                f"{base}/api/desktop/v1/v2p/extract",
                data=json.dumps(
                    {
                        "video_path": "2026/Trip/VID_0001.mp4",
                        "output_dir": str(self.lib_dir / "should_not_write_here"),
                        "config": {"mode": "fixed_count", "fixed_count": 1, "output_format": "jpg"},
                    }
                ).encode("utf-8"),
                headers=auth_headers,
                method="POST",
            )
            with urllib.request.urlopen(req_ext, context=ctx, timeout=15) as resp:
                ext = json.loads(resp.read().decode("utf-8"))
                out_file = Path(ext["extracted"][0]["output_path"]).resolve()
                self.assertTrue(str(out_file).startswith(str(self.cfg.V9_TEST_OUTPUT_DIR.resolve())))
                self.assertFalse((self.lib_dir / "should_not_write_here").exists())
        finally:
            srv.stop()
            if old_safe is None:
                os.environ.pop("PHOTOSTUDIO_SAFE_PREVIEW_MODE", None)
            else:
                os.environ["PHOTOSTUDIO_SAFE_PREVIEW_MODE"] = old_safe


if __name__ == "__main__":
    unittest.main()

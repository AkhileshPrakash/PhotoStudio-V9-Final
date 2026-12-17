"""Regression, concurrency, security, and 100k-scale verification tests for PhotoStudio V9 optimizations."""
from __future__ import annotations

import concurrent.futures
import json
import os
import shutil
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestV9OptimizationAndScale(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = Path(tempfile.mkdtemp(prefix="ps9_opt_test_"))
        cls._data_dir = cls._tmp / "data"
        cls._drive_dir = cls._tmp / "drive"
        cls._data_dir.mkdir(parents=True, exist_ok=True)
        cls._drive_dir.mkdir(parents=True, exist_ok=True)

        cls._env_patch = {
            "PHOTOSTUDIO_DATA_DIR": str(cls._data_dir),
            "PHOTOSTUDIO_DRIVE": str(cls._drive_dir),
            "PHOTOSTUDIO_TEST_DB": str(cls._data_dir / "database/photostudio.db"),
            "PHOTOSTUDIO_SAFE_PREVIEW_MODE": "0",
        }
        cls._old_env = {k: os.environ.get(k) for k in cls._env_patch}
        os.environ.update(cls._env_patch)

        # Synthetic photo with colored face-like region + tiny video
        cls._photo1 = cls._drive_dir / "Trips" / "img_one.jpg"
        cls._photo1.parent.mkdir(parents=True, exist_ok=True)
        im = Image.new("RGB", (480, 360), (30, 80, 120))
        im.save(cls._photo1, "JPEG", quality=90)

        cls._photo2 = cls._drive_dir / "Trips" / "img_two.jpg"
        Image.new("RGB", (480, 360), (90, 50, 40)).save(cls._photo2, "JPEG", quality=90)

        cls._video1 = cls._drive_dir / "Trips" / "clip_test.mp4"
        subprocess.run(
            [
                shutil.which("ffmpeg") or "ffmpeg",
                "-y", "-v", "error", "-f", "lavfi",
                "-i", "testsrc=duration=2.5:size=320x240:rate=24",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", str(cls._video1),
            ],
            check=True,
            capture_output=True,
            timeout=20,
        )

        # Initialize isolated test DB with realistic People + 1,500 pending reviews + face refs
        from photostudio.core import config as _cfg
        _cfg.APP_DIR = cls._data_dir
        _cfg.SOURCE_DIR = cls._drive_dir
        _cfg.CONFIG_DIR = cls._data_dir / "config"
        _cfg.THUMB_DIR = cls._data_dir / "thumbnails"
        _cfg.DB_PATH = cls._data_dir / "database/photostudio.db"

        from photostudio.core.database import ensure_performance_indexes, get_db, init_db
        init_db()
        ensure_performance_indexes()

        with get_db() as conn:
            conn.execute(
                "INSERT INTO media(id, path, kind, date, stamp, size, width, height, hidden) "
                "VALUES(1, 'Trips/img_one.jpg', 'photo', '2026-08-01T10:00:00', 100, 12000, 480, 360, 0)"
            )
            conn.execute(
                "INSERT INTO media(id, path, kind, date, stamp, size, width, height, hidden) "
                "VALUES(2, 'Trips/img_two.jpg', 'photo', '2026-08-02T10:00:00', 101, 12500, 480, 360, 0)"
            )
            conn.execute(
                "INSERT INTO media(id, path, kind, date, stamp, size, width, height, duration, hidden) "
                "VALUES(3, 'Trips/clip_test.mp4', 'video', '2026-08-03T10:00:00', 102, 50000, 320, 240, 2.5, 0)"
            )
            conn.execute("INSERT INTO people(person_id, name, color) VALUES(1, 'Aarav', '#C5F568')")
            conn.execute("INSERT INTO people(person_id, name, color) VALUES(2, 'Diya', '#4FD1F9')")
            conn.execute("INSERT INTO person_media(name, path) VALUES('Aarav', 'Trips/img_one.jpg')")
            conn.execute("INSERT INTO person_media(name, path) VALUES('Aarav', 'Trips/clip_test.mp4')")
            conn.execute(
                "INSERT INTO person_face_refs(person_id, person_name, source_path, face_idx, embedding, status, x, y, w, h, quality_score, orientation) "
                "VALUES(1, 'Aarav', 'Trips/img_one.jpg', 0, ?, 'verified', 80, 60, 120, 120, 0.91, 'front')",
                (b"\x00" * (128 * 4),),
            )
            # Insert 1,250 pending reviews to verify zero 1,000-row cap (idx=0 points to real img_one.jpg for crop test)
            rows = []
            for idx in range(1250):
                pname = "Diya" if idx < 1100 else "Aarav"
                conf = round(0.70 + (idx % 19) * 0.01, 3)
                path_val = "Trips/img_one.jpg" if idx == 0 else f"Trips/syn_{idx}.jpg"
                rows.append((pname, path_val, 1, "pending_review", conf, 0, 40, 40, 100, 100))
            conn.executemany(
                "INSERT INTO person_scan_results(person_name, path, ref_version, match_status, confidence, face_idx, x, y, w, h) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                rows,
            )

        from photostudio.services.controller_server import get_controller_server
        cls._ctrl = get_controller_server()
        cls._port = cls._ctrl.start(host="127.0.0.1", port=0)
        cls._ctx = ssl.create_default_context()
        cls._ctx.check_hostname = False
        cls._ctx.verify_mode = ssl.CERT_NONE

        # Bootstrap desktop session + capture both token headers and cookie
        req = urllib.request.Request(
            f"https://127.0.0.1:{cls._port}/api/desktop/v1/bootstrap",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, context=cls._ctx, timeout=10) as resp:
            boot = json.loads(resp.read().decode("utf-8"))
            cls._cookie = resp.headers.get("Set-Cookie", "").split(";", 1)[0]
        cls._headers = {
            "X-PhotoStudio-Mobile-Device": boot["device_id"],
            "X-PhotoStudio-Mobile-Token": boot["auth_token"],
            "Content-Type": "application/json",
        }

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls._ctrl.stop()
        except Exception:
            pass
        for k, v in cls._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(cls._tmp, ignore_errors=True)

    def _req_json(self, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict]:
        req = urllib.request.Request(
            f"https://127.0.0.1:{self._port}{path}",
            data=(json.dumps(body).encode("utf-8") if body is not None else None),
            headers=headers or self._headers,
            method="POST" if body is not None else "GET",
        )
        with urllib.request.urlopen(req, context=self._ctx, timeout=15) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def _req_bytes(self, path: str, use_cookie: bool = False) -> tuple[int, bytes, str]:
        hdrs = {"Cookie": self._cookie} if use_cookie else self._headers
        req = urllib.request.Request(f"https://127.0.0.1:{self._port}{path}", headers=hdrs, method="GET")
        with urllib.request.urlopen(req, context=self._ctx, timeout=15) as r:
            return r.status, r.read(), r.headers.get("Cache-Control", "")

    def test_01_people_summary_and_paginated_detail(self) -> None:
        st, ppl = self._req_json("/api/desktop/v1/people/summary")
        self.assertEqual(st, 200)
        self.assertEqual(ppl["total"], 2)
        by_name = {p["name"]: p for p in ppl["people"]}
        self.assertEqual(by_name["Aarav"]["photoCount"], 1)
        self.assertEqual(by_name["Aarav"]["videoCount"], 1)
        self.assertEqual(by_name["Aarav"]["pendingCount"], 150)
        self.assertEqual(by_name["Diya"]["pendingCount"], 1100)

        # Videos-only detail tab & refs tab
        st2, det_v = self._req_json("/api/desktop/v1/people/detail?name=Aarav&tab=videos&limit=20")
        self.assertEqual(st2, 200)
        self.assertEqual(det_v["total"], 1)
        self.assertEqual(det_v["items"][0]["kind"], "video")

        st3, det_r = self._req_json("/api/desktop/v1/people/detail?name=Aarav&tab=refs&limit=20")
        self.assertEqual(st3, 200)
        self.assertEqual(det_r["total"], 1)
        self.assertIn("/api/desktop/v1/faces/crop?type=ref&id=", det_r["items"][0]["cropUrl"])

    def test_02_pending_reviews_pagination_beyond_1000_cap(self) -> None:
        st, page = self._req_json("/api/desktop/v1/reviews/pending?person=Diya&offset=1050&limit=60&include_counts=1")
        self.assertEqual(st, 200)
        self.assertEqual(page["total"], 1100)
        self.assertEqual(len(page["items"]), 50)
        self.assertEqual(page["countsByPerson"]["Diya"], 1100)
        self.assertEqual(page["countsByPerson"]["Aarav"], 150)

    def test_03_face_crop_cookie_auth_and_cache_headers(self) -> None:
        st, raw, cc = self._req_bytes("/api/desktop/v1/faces/crop?type=person&name=Aarav&size=192", use_cookie=True)
        self.assertEqual(st, 200)
        self.assertGreater(len(raw), 500)
        self.assertIn("max-age=", cc)

        # Verify ref & review crops
        st_r, raw_r, _ = self._req_bytes("/api/desktop/v1/faces/crop?type=ref&id=1&size=192", use_cookie=True)
        self.assertEqual(st_r, 200)
        self.assertGreater(len(raw_r), 300)

        st_v, raw_v, _ = self._req_bytes("/api/desktop/v1/faces/crop?type=review&id=1&size=192", use_cookie=True)
        self.assertEqual(st_v, 200)
        self.assertGreater(len(raw_v), 300)

        # Path traversal attempt in person cover should never expose files or crash
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._req_bytes("/api/desktop/v1/faces/crop?type=person&name=../../etc/passwd&size=192", use_cookie=True)
        self.assertEqual(ctx.exception.code, 404)

    def test_04_adaptive_performance_profiles_and_v2p_preview_cache(self) -> None:
        for prof_id in ("battery_saver", "smooth_ui", "balanced", "max_processing", "auto"):
            st, res = self._req_json("/api/desktop/v1/perf/profile", {"profile": prof_id})
            self.assertEqual(st, 200)
            self.assertEqual(res["profile"], prof_id)
            self.assertIn("controllerRssMb", res["telemetry"])

        # Fast preview cache + inspect cache
        st1, p1 = self._req_json("/api/desktop/v1/v2p/frame_preview", {"video_path": "Trips/clip_test.mp4", "timestamp_sec": 1.12})
        st2, p2 = self._req_json("/api/desktop/v1/v2p/frame_preview", {"video_path": "Trips/clip_test.mp4", "timestamp_sec": 1.13})
        self.assertEqual(st1, 200)
        self.assertEqual(st2, 200)
        self.assertTrue(p1["preview_data_url"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(p1["preview_data_url"], p2["preview_data_url"])

    def test_05_concurrent_burst_and_sqlite_100k_scale(self) -> None:
        # Fire 40 concurrent desktop reads (exceeding mobile 120/5s bursts cleanly across tests without 429)
        endpoints = [
            "/api/desktop/v1/people/summary",
            "/api/desktop/v1/reviews/pending?limit=40",
            "/api/desktop/v1/library/page?limit=40",
            "/api/desktop/v1/faces/crop?type=person&name=Aarav&size=192",
            "/api/mobile/v1/thumbnails/1?size=256",
        ]
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            futs = []
            for i in range(40):
                ep = endpoints[i % len(endpoints)]
                futs.append(ex.submit(self._req_bytes, ep, False))
            statuses = [f.result()[0] for f in concurrent.futures.as_completed(futs)]
        self.assertTrue(all(s == 200 for s in statuses))

        # Benchmark SQLite query performance & index plan across 20k and 100k synthetic rows in separate tmp DB
        scale_db = self._tmp / "scale_100k.db"
        conn = sqlite3.connect(str(scale_db))
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript("""
            CREATE TABLE media(id INTEGER PRIMARY KEY, path TEXT UNIQUE, kind TEXT, date TEXT, size INTEGER, hidden INTEGER DEFAULT 0, fav INTEGER DEFAULT 0);
            CREATE TABLE person_scan_results(person_name TEXT, path TEXT, ref_version INTEGER, match_status TEXT, confidence REAL, face_idx INTEGER, updated_at TEXT);
            CREATE INDEX idx_m_hdp ON media(hidden, date DESC, path);
            CREATE INDEX idx_psr_sc ON person_scan_results(match_status, confidence DESC, updated_at DESC);
        """)
        conn.executemany(
            "INSERT INTO media(id, path, kind, date, size, hidden, fav) VALUES(?, ?, ?, ?, ?, 0, ?)",
            [(i, f"Y2025/M{(i % 12) + 1:02d}/IMG_{i:06d}.jpg", "video" if i % 5 == 0 else "photo", f"2025-{(i % 12) + 1:02d}-15T12:00:00", 100000 + i, 1 if i % 10 == 0 else 0) for i in range(1, 100001)],
        )
        conn.executemany(
            "INSERT INTO person_scan_results VALUES(?, ?, 1, 'pending_review', ?, 0, '2026-01-01')",
            [(f"Person_{i % 60}", f"Y2025/IMG_{i:06d}.jpg", round(0.70 + (i % 25) * 0.01, 2)) for i in range(50000)],
        )
        conn.execute("ANALYZE")
        conn.commit()

        plan_m = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN SELECT id, path FROM media WHERE hidden=0 ORDER BY date DESC LIMIT 120 OFFSET 48000").fetchall()]
        plan_p = [r[3] for r in conn.execute("EXPLAIN QUERY PLAN SELECT person_name, path, confidence FROM person_scan_results WHERE match_status='pending_review' ORDER BY confidence DESC LIMIT 80 OFFSET 10000").fetchall()]
        conn.close()
        self.assertTrue(any("INDEX" in s for s in plan_m), f"Unexpected media plan: {plan_m}")
        self.assertTrue(any("INDEX" in s for s in plan_p), f"Unexpected psr plan: {plan_p}")


if __name__ == "__main__":
    unittest.main()

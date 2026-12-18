"""Integration tests for V9 Photo/Video Editors, Sorting Drafts, Ecosystem Workers/Mobile, and Multi-Person Scoped Scans."""
from __future__ import annotations

import base64
import io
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

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class TestV9EditorsAndEcosystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = Path(tempfile.mkdtemp(prefix="ps9_eco_test_"))
        cls._data_dir = cls._tmp / "isolated_data"
        cls._drive_dir = cls._tmp / "readonly_drive"
        cls._data_dir.mkdir(parents=True, exist_ok=True)
        (cls._drive_dir / "Trips").mkdir(parents=True, exist_ok=True)

        cls._photo = cls._drive_dir / "Trips" / "sunset.jpg"
        Image.new("RGB", (640, 480), (180, 90, 40)).save(cls._photo, "JPEG", quality=92)

        cls._video = cls._drive_dir / "Trips" / "sample_av.mp4"
        ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
        subprocess.run(
            [
                ffmpeg, "-y", "-v", "error",
                "-f", "lavfi", "-i", "testsrc=duration=3.0:size=1280x720:rate=24",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=3.0",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
                str(cls._video),
            ],
            check=True,
            capture_output=True,
            timeout=30,
        )

        cls._env_patch = {
            "PHOTOSTUDIO_DATA_DIR": str(cls._data_dir),
            "PHOTOSTUDIO_DRIVE": str(cls._drive_dir),
            "PHOTOSTUDIO_SAFE_PREVIEW_MODE": "1",
        }
        cls._old_env = {k: os.environ.get(k) for k in (*cls._env_patch.keys(), "PHOTOSTUDIO_TEST_DB")}
        os.environ.update(cls._env_patch)
        os.environ.pop("PHOTOSTUDIO_TEST_DB", None)

        import importlib
        import photostudio.core.config as _cfg
        import photostudio.core.database as _db
        import photostudio.services.mobile_sync_service as _mss
        import photostudio.services.desktop_bridge as _dbr
        import photostudio.services.controller_server as _cs
        import photostudio.services.person_ai_service as _pas
        for mod in (_cfg, _db, _mss, _dbr, _cs, _pas):
            importlib.reload(mod)
        _cfg.set_functional_test_mode(False)

        from photostudio.core.database import ensure_performance_indexes, get_db, init_db
        init_db()
        ensure_performance_indexes()

        with get_db() as conn:
            conn.execute(
                "INSERT INTO media(id, path, kind, date, stamp, size, width, height, hidden) "
                "VALUES(1, 'Trips/sunset.jpg', 'photo', '2026-10-01T10:00:00', 100, 12000, 640, 480, 0)"
            )
            conn.execute(
                "INSERT INTO media(id, path, kind, date, stamp, size, width, height, duration, hidden) "
                "VALUES(2, 'Trips/sample_av.mp4', 'video', '2026-10-02T10:00:00', 101, 50000, 1280, 720, 3.0, 0)"
            )
            conn.execute("INSERT INTO people(person_id, name, color) VALUES(1, 'Riya', '#C5F568')")
            conn.execute("INSERT INTO people(person_id, name, color) VALUES(2, 'Kiran', '#4FD1F9')")
            conn.execute(
                "INSERT INTO connected_devices(device_id, device_name, is_local, os_name, cpu_model, logical_threads, status, enabled, revoked) "
                "VALUES('wrk-win-laptop', 'Windows Laptop', 0, 'Windows 11', 'i5-1235U', 12, 'offline', 0, 0)"
            )
            conn.execute(
                "INSERT INTO mobile_devices(device_id, device_name, device_model, auth_token_hash, approval_status, revoked, installation_type, apk_version) "
                "VALUES('mob-m51', 'Galaxy M51', 'SM-M515F', 'hash123', 'approved', 0, 'normal', 'RC2')"
            )

        cls._ctrl = _cs.get_controller_server()
        cls._port = cls._ctrl.start(host="127.0.0.1", port=0)
        cls._ctx = ssl.create_default_context()
        cls._ctx.check_hostname = False
        cls._ctx.verify_mode = ssl.CERT_NONE

        req = urllib.request.Request(
            f"https://127.0.0.1:{cls._port}/api/desktop/v1/bootstrap",
            data=b"{}",
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, context=cls._ctx, timeout=10) as resp:
            boot = json.loads(resp.read().decode("utf-8"))
        cls._headers = {
            "X-PhotoStudio-Mobile-Device": boot["device_id"],
            "X-PhotoStudio-Mobile-Token": boot["auth_token"],
            "Content-Type": "application/json",
        }

    @classmethod
    def tearDownClass(cls) -> None:
        from photostudio.core import config as _cfg
        _cfg.set_functional_test_mode(False)
        try:
            cls._ctrl.stop()
        except Exception:
            pass
        for k, v in cls._old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        import importlib
        import photostudio.core.database as _db
        importlib.reload(_cfg)
        importlib.reload(_db)
        shutil.rmtree(cls._tmp, ignore_errors=True)

    def _req(self, path: str, body: dict | None = None) -> tuple[int, dict]:
        req = urllib.request.Request(
            f"https://127.0.0.1:{self._port}{path}",
            data=(json.dumps(body).encode("utf-8") if body is not None else None),
            headers=self._headers,
            method="POST" if body is not None else "GET",
        )
        try:
            with urllib.request.urlopen(req, context=self._ctx, timeout=60) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_01_photo_save_copy_and_video_trim_mute_scale(self) -> None:
        # Mode B enabled cleanly
        c, _ = self._req("/api/desktop/v1/mode/set", {"operatingMode": "functional_test", "confirm": True})
        self.assertEqual(c, 200)

        # Photo editor non-destructive save copy
        im = Image.new("RGB", (320, 240), (90, 180, 120))
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

        c_save, r_save = self._req(
            "/api/desktop/v1/editor/photo/save",
            {"sourcePath": "Trips/sunset.jpg", "dataUrl": data_url},
        )
        self.assertEqual(c_save, 200, r_save)
        self.assertTrue(r_save["original_preserved"])
        self.assertEqual(r_save["width"], 320)
        self.assertEqual(r_save["height"], 240)
        self.assertTrue(Path(r_save["output_abs_path"]).is_file())
        # Original photo completely untouched
        self.assertTrue(self._photo.is_file())

        # Video editor trim + mute + 720p scale (or 480 -> scales down from 720p source when 720p or test 720p)
        c_trim, r_trim = self._req(
            "/api/desktop/v1/editor/video/trim",
            {
                "video_path": "Trips/sample_av.mp4",
                "start_sec": 0.5,
                "end_sec": 2.0,
                "mute": True,
                "resolution": "720p",
            },
        )
        self.assertEqual(c_trim, 200, r_trim)
        self.assertTrue(r_trim["muted"])
        self.assertEqual(r_trim["resolution"], "720p")
        out_vid = Path(r_trim["output_abs_path"])
        self.assertTrue(out_vid.is_file())

        ffprobe = shutil.which("ffprobe") or "ffprobe"
        probe = subprocess.run(
            [ffprobe, "-v", "error", "-show_streams", "-of", "json", str(out_vid)],
            capture_output=True, text=True, check=True, timeout=15,
        )
        streams = json.loads(probe.stdout)["streams"]
        codec_types = {s["codec_type"] for s in streams}
        self.assertIn("video", codec_types)
        self.assertNotIn("audio", codec_types)  # Verified muted!

    def test_02_ecosystem_hydration_workers_mobile_sorting_and_multiscan_scope(self) -> None:
        self._req("/api/desktop/v1/mode/set", {"operatingMode": "functional_test", "confirm": True})

        # Compact snapshot hydrates workers, mobileDevices, storage, onlineTmEnabled
        cs, snap = self._req("/api/desktop/v1/library/snapshot?limit=100&compact=1")
        self.assertEqual(cs, 200)
        self.assertTrue(any(w["deviceId"] == "wrk-win-laptop" for w in snap["workers"]))
        self.assertTrue(any(m["deviceId"] == "mob-m51" for m in snap["mobileDevices"]))
        self.assertIn("storage", snap)
        self.assertGreater(snap["storage"]["total_bytes"], 0)

        # Approve and revoke Windows worker
        ca, ra = self._req("/api/desktop/v1/workers/manage", {"action": "approve", "deviceId": "wrk-win-laptop"})
        self.assertEqual(ca, 200, ra)
        self.assertTrue(ra["approved"])
        cr, rr = self._req("/api/desktop/v1/workers/manage", {"action": "revoke", "deviceId": "wrk-win-laptop"})
        self.assertEqual(cr, 200, rr)
        self.assertFalse(rr["approved"])

        # Mobile pairing code & revoke
        cp, rp = self._req("/api/desktop/v1/mobile/manage", {"action": "pair_code"})
        self.assertEqual(cp, 200, rp)
        self.assertTrue(rp.get("code"))
        cmr, rmr = self._req("/api/desktop/v1/mobile/manage", {"action": "revoke", "deviceId": "mob-m51"})
        self.assertEqual(cmr, 200, rmr)
        self.assertEqual(rmr["status"], "revoked")

        # Sorting drafts persist cleanly
        csd, rsd = self._req("/api/desktop/v1/sorting/drafts", {"sortingDrafts": {"Trips/sunset.jpg": "Riya"}})
        self.assertEqual(csd, 200, rsd)
        self.assertEqual(rsd["count"], 1)

        # Multi-person scan preserves scope_json in ai_tasks
        cmscan, rmscan = self._req(
            "/api/desktop/v1/tasks/scan",
            {
                "personNames": ["Riya", "Kiran"],
                "scanMode": "all",
                "scope": {"scope_type": "folders", "targets": ["Trips"], "media_kind": "photo"},
            },
        )
        self.assertEqual(cmscan, 200, rmscan)
        tid = rmscan["task_id"]
        self._req(f"/api/desktop/v1/tasks/{tid}/action", {"action": "cancel"})

        from photostudio.core.database import get_db
        with get_db(readonly=True) as conn:
            row = conn.execute("SELECT scope_json FROM ai_tasks WHERE task_id = ?", (tid,)).fetchone()
        self.assertIsNotNone(row)
        self.assertIn("Trips", str(row[0]))

        # Restore pre-test DB & return to Mode A
        self._req("/api/desktop/v1/mode/restore", {"confirm": True})
        self._req("/api/desktop/v1/mode/set", {"operatingMode": "readonly_preview", "confirm": True})

    def test_03_online_tm_login_csrf_and_android_56_contract(self) -> None:
        import re
        import urllib.parse
        from photostudio.services.online_task_server import (
            get_online_task_server,
            set_online_tm_password,
        )

        # 1. Online Task Manager HTTPS login, CSRF, task create & stop
        set_online_tm_password("PhotoStudioOTM99!")
        ots = get_online_task_server()
        otm_port = ots.start(host="127.0.0.1", port=0)
        try:
            opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(),
                urllib.request.HTTPSHandler(context=self._ctx),
            )
            login_req = urllib.request.Request(
                f"https://127.0.0.1:{otm_port}/login",
                data=urllib.parse.urlencode({"password": "PhotoStudioOTM99!"}).encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            )
            with opener.open(login_req, timeout=8) as r:
                html_body = r.read().decode("utf-8", errors="ignore")
                self.assertIn(r.status, (200, 303))
            m_csrf = re.search(r"name=['\"]csrf['\"] value=['\"]([^'\"]+)['\"]", html_body)
            self.assertIsNotNone(m_csrf)
            csrf = m_csrf.group(1)

            ct_req = urllib.request.Request(
                f"https://127.0.0.1:{otm_port}/action/create_task",
                data=urllib.parse.urlencode({"csrf": csrf, "person": "Riya", "priority": "4"}).encode(),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                method="POST",
            )
            with opener.open(ct_req, timeout=8) as r:
                self.assertIn(r.status, (200, 303))
            with opener.open(urllib.request.Request(f"https://127.0.0.1:{otm_port}/api/status"), timeout=8) as r:
                st_json = json.loads(r.read().decode())
                self.assertTrue(any(t.get("person_name") == "Riya" for t in st_json.get("tasks", [])))
        finally:
            ots.stop()

        # 2. Android OpenAPI contract (56 v1.1.1-ps7.0.0 base + 6 additive /v2p/* = 62 paths / 68 ops)
        oa_text = (REPO_ROOT / "PhotoStudio-Contracts" / "openapi.yaml").read_text(encoding="utf-8")
        paths = re.findall(r"^  (/api/[^:]+):", oa_text, re.M)
        ops = re.findall(r"^    (get|post|put|delete|patch):", oa_text, re.M)
        self.assertEqual(len(paths), 62)
        self.assertEqual(len(ops), 68)

        for ep in (
            "/api/mobile/v1/health",
            "/api/mobile/v1/openapi.json",
            "/api/mobile/v1/capabilities",
            "/api/mobile/v1/info",
            "/api/mobile/v1/library?limit=10&offset=0",
            "/api/mobile/v1/favourites",
            "/api/mobile/v1/search?q=sunset",
            "/api/mobile/v1/folders",
            "/api/mobile/v1/albums",
            "/api/mobile/v1/people",
            "/api/mobile/v1/reviews/pending",
            "/api/mobile/v1/tasks",
            "/api/mobile/v1/workers",
            "/api/mobile/v1/media_health",
            "/api/mobile/v1/storage",
            "/api/mobile/v1/trash",
            "/api/mobile/v1/diagnostics",
            "/api/mobile/v1/apk/manifest",
            "/api/mobile/v1/reports/summary",
        ):
            code, payload = self._req(ep)
            self.assertEqual(code, 200, f"{ep} returned {code}: {payload}")


if __name__ == "__main__":
    unittest.main()

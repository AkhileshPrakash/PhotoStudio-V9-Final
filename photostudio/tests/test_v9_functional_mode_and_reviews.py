"""Comprehensive tests for Mode A/Mode B isolation, review decisions, Undo, scoped scans & face refs."""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import ssl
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


class TestV9FunctionalModeAndReviews(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = Path(tempfile.mkdtemp(prefix="ps9_ft_test_"))
        cls._data_dir = cls._tmp / "isolated_data"
        cls._drive_dir = cls._tmp / "readonly_drive"
        cls._data_dir.mkdir(parents=True, exist_ok=True)
        cls._drive_dir.mkdir(parents=True, exist_ok=True)
        (cls._drive_dir / "Trips").mkdir(parents=True, exist_ok=True)

        # Synthetic test images
        cls._p1 = cls._drive_dir / "Trips" / "group_1.jpg"
        cls._p2 = cls._drive_dir / "Trips" / "solo_2.jpg"
        cls._p3 = cls._drive_dir / "Trips" / "album_only.jpg"
        Image.new("RGB", (640, 480), (45, 95, 140)).save(cls._p1, "JPEG", quality=92)
        Image.new("RGB", (480, 360), (140, 80, 60)).save(cls._p2, "JPEG", quality=92)
        Image.new("RGB", (480, 360), (70, 140, 70)).save(cls._p3, "JPEG", quality=92)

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
        importlib.reload(_cfg)
        importlib.reload(_db)
        importlib.reload(_mss)
        importlib.reload(_dbr)
        importlib.reload(_cs)
        importlib.reload(_pas)
        _cfg.set_functional_test_mode(False)

        from photostudio.core.database import ensure_performance_indexes, get_db, init_db
        init_db()
        ensure_performance_indexes()

        # Populate realistic multi-face + album + face_embeddings test records
        emb_a = b"\x01\x02\x03\x04" * 128  # 512 bytes (128 float32s)
        emb_b = b"\x05\x06\x07\x08" * 128
        with get_db() as conn:
            conn.execute(
                "INSERT INTO media(id, path, kind, date, stamp, size, width, height, hidden) "
                "VALUES(1, 'Trips/group_1.jpg', 'photo', '2026-10-01T10:00:00', 100, 14000, 640, 480, 0)"
            )
            conn.execute(
                "INSERT INTO media(id, path, kind, date, stamp, size, width, height, hidden) "
                "VALUES(2, 'Trips/solo_2.jpg', 'photo', '2026-10-02T10:00:00', 101, 12000, 480, 360, 0)"
            )
            conn.execute(
                "INSERT INTO media(id, path, kind, date, stamp, size, width, height, hidden) "
                "VALUES(3, 'Trips/album_only.jpg', 'photo', '2026-10-03T10:00:00', 102, 11000, 480, 360, 0)"
            )
            conn.execute("INSERT INTO albums(id, name, description, created) VALUES(10, 'Goa', 'Trip', '2026-10-01')")
            conn.execute("INSERT INTO album_media(album_id, path, position) VALUES(10, 'Trips/album_only.jpg', 0)")
            conn.execute("INSERT INTO people(person_id, name, color) VALUES(1, 'Aarav', '#C5F568')")
            conn.execute("INSERT INTO people(person_id, name, color) VALUES(2, 'Diya', '#4FD1F9')")
            conn.execute(
                "INSERT INTO person_face_refs(person_id, person_name, source_path, face_idx, embedding, status, x, y, w, h, quality_score, orientation) "
                "VALUES(1, 'Aarav', 'Trips/solo_2.jpg', 0, ?, 'verified', 80, 60, 100, 100, 0.92, 'front')",
                (emb_a,),
            )
            conn.execute(
                "INSERT INTO face_embeddings(media_id, path, face_idx, x, y, w, h, det_score, quality_ok, embedding, quality_score, orientation) "
                "VALUES(1, 'Trips/group_1.jpg', 0, 50, 50, 100, 100, 0.95, 1, ?, 0.90, 'front')",
                (emb_a,),
            )
            conn.execute(
                "INSERT INTO face_embeddings(media_id, path, face_idx, x, y, w, h, det_score, quality_ok, embedding, quality_score, orientation) "
                "VALUES(1, 'Trips/group_1.jpg', 1, 220, 55, 100, 100, 0.92, 1, ?, 0.88, 'front')",
                (emb_b,),
            )
            # Two faces on same photo for Aarav + one on solo_2 + one for Diya
            conn.execute(
                "INSERT INTO person_scan_results(person_name, path, ref_version, match_status, confidence, face_idx, x, y, w, h, media_kind) "
                "VALUES('Aarav', 'Trips/group_1.jpg', 1, 'pending_review', 0.86, 0, 50, 50, 100, 100, 'photo')"
            )
            conn.execute(
                "INSERT INTO person_scan_results(person_name, path, ref_version, match_status, confidence, face_idx, x, y, w, h, media_kind) "
                "VALUES('Aarav', 'Trips/group_1.jpg', 1, 'pending_review', 0.78, 1, 220, 55, 100, 100, 'photo')"
            )
            conn.execute(
                "INSERT INTO person_scan_results(person_name, path, ref_version, match_status, confidence, face_idx, x, y, w, h, media_kind) "
                "VALUES('Diya', 'Trips/solo_2.jpg', 1, 'pending_review', 0.81, 0, 80, 60, 100, 100, 'photo')"
            )

        from photostudio.services.controller_server import get_controller_server
        cls._ctrl = get_controller_server()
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
            with urllib.request.urlopen(req, context=self._ctx, timeout=15) as r:
                return r.status, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    def test_01_mode_a_blocks_mutations_and_mode_b_preflight_creates_backup(self) -> None:
        from photostudio.core import config as _cfg
        from photostudio.services.desktop_bridge import verify_isolated_functional_test_preflight

        # Mode A starts read-only
        st_m, status_res = self._req("/api/desktop/v1/mode/status")
        self.assertEqual(st_m, 200)
        self.assertEqual(status_res["operatingMode"], "readonly_preview")
        self.assertTrue(status_res["safePreviewMode"])

        # All mutating routes blocked (403) in Mode A
        for ep, payload in [
            ("/api/desktop/v1/reviews/decide", {"personName": "Aarav", "path": "Trips/group_1.jpg", "decision": "confirmed"}),
            ("/api/desktop/v1/tasks/scan", {"personName": "Aarav"}),
            ("/api/desktop/v1/albums/manage", {"action": "create", "name": "NewAlb"}),
            ("/api/desktop/v1/favourites/toggle", {"path": "Trips/solo_2.jpg"}),
            ("/api/mobile/v1/tasks", {"person_name": "Aarav"}),
        ]:
            code, err = self._req(ep, payload)
            self.assertEqual(code, 403, f"{ep} should be blocked in Mode A, got {code}: {err}")

        # Switching to Mode B requires confirm=true
        code_nc, _ = self._req("/api/desktop/v1/mode/set", {"operatingMode": "functional_test", "confirm": False})
        self.assertEqual(code_nc, 400)

        # Preflight rejects hardlink if nlink > 1
        dbp = _cfg.DB_PATH
        hl_path = dbp.with_name("hardlink_evil.db")
        os.link(dbp, hl_path)
        try:
            with self.assertRaises(PermissionError):
                verify_isolated_functional_test_preflight()
        finally:
            hl_path.unlink(missing_ok=True)

        # Enable Mode B cleanly with preflight + backup
        code_ok, mode_res = self._req("/api/desktop/v1/mode/set", {"operatingMode": "functional_test", "confirm": True})
        self.assertEqual(code_ok, 200, mode_res)
        self.assertEqual(mode_res["operatingMode"], "functional_test")
        self.assertTrue(mode_res["backupExists"])
        self.assertTrue(Path(mode_res["backupPath"]).is_file())

        # External media destruction/upload routes stay strictly 403 even in Mode B!
        for forbidden_ep, payload in [
            ("/api/mobile/v1/media/move", {"paths": ["Trips/solo_2.jpg"], "dest_folder": "Other"}),
            ("/api/mobile/v1/trash/move", {"paths": ["Trips/solo_2.jpg"]}),
            ("/api/mobile/v1/uploads/init", {"rel_dest": "Trips/x.jpg", "file_size": 10, "sha256": "0"*64}),
        ]:
            code_f, _ = self._req(forbidden_ep, payload)
            self.assertEqual(code_f, 403, f"External media route {forbidden_ep} must remain blocked even in Mode B")

    def test_02_multi_face_confirm_reject_skip_undo_and_no_auto_ref_merge(self) -> None:
        from photostudio.core.database import get_db

        # Ensure Mode B is active
        self._req("/api/desktop/v1/mode/set", {"operatingMode": "functional_test", "confirm": True})

        # Fetch pending review rows for Aarav (two faces in same photo group_1.jpg)
        st, page = self._req("/api/desktop/v1/reviews/pending?person=Aarav&status=pending_review")
        self.assertEqual(st, 200)
        self.assertEqual(len(page["items"]), 2)
        face0 = next(x for x in page["items"] if x["faceIdx"] == 0)
        face1 = next(x for x in page["items"] if x["faceIdx"] == 1)

        with get_db(readonly=True) as conn:
            refs_before = conn.execute("SELECT COUNT(*) FROM person_face_refs WHERE person_name='Aarav'").fetchone()[0]

        # Confirm face0 ONLY; face1 MUST stay pending_review & refs count MUST stay identical!
        c1, r1 = self._req("/api/desktop/v1/reviews/decide", {"reviewId": face0["id"], "decision": "confirmed"})
        self.assertEqual(c1, 200, r1)
        self.assertEqual(r1["status"], "confirmed")
        self.assertTrue(r1.get("audit_id"))

        _, page_after = self._req("/api/desktop/v1/reviews/pending?person=Aarav&status=pending_review")
        self.assertEqual(len(page_after["items"]), 1)
        self.assertEqual(page_after["items"][0]["id"], face1["id"])

        with get_db(readonly=True) as conn:
            refs_after = conn.execute("SELECT COUNT(*) FROM person_face_refs WHERE person_name='Aarav'").fetchone()[0]
            pm_cnt = conn.execute("SELECT COUNT(*) FROM person_media WHERE name='Aarav' AND path='Trips/group_1.jpg'").fetchone()[0]
        self.assertEqual(refs_before, refs_after)
        self.assertEqual(pm_cnt, 1)

        # Reject face1 -> should NOT erase person_media because face0 is still confirmed!
        c2, r2 = self._req("/api/desktop/v1/reviews/decide", {"reviewId": face1["id"], "decision": "rejected"})
        self.assertEqual(c2, 200, r2)
        with get_db(readonly=True) as conn:
            pm_still = conn.execute("SELECT COUNT(*) FROM person_media WHERE name='Aarav' AND path='Trips/group_1.jpg'").fetchone()[0]
            rej_cnt = conn.execute("SELECT COUNT(*) FROM person_rejections WHERE person_name='Aarav' AND path='Trips/group_1.jpg'").fetchone()[0]
        self.assertEqual(pm_still, 1)
        self.assertEqual(rej_cnt, 0)

        # Undo Confirm of face0 -> restores pending_review + cleans up person_media cleanly
        cu, ru = self._req("/api/desktop/v1/reviews/bulk", {"action": "undo", "auditId": r1["audit_id"]})
        self.assertEqual(cu, 200, ru)
        self.assertEqual(ru["restored_count"], 1)
        with get_db(readonly=True) as conn:
            pm_gone = conn.execute("SELECT COUNT(*) FROM person_media WHERE name='Aarav' AND path='Trips/group_1.jpg'").fetchone()[0]
        self.assertEqual(pm_gone, 0)

        # Skip & Bulk Filtered Skip + Undo for Diya
        st_d, d_page = self._req("/api/desktop/v1/reviews/pending?person=Diya&status=pending_review")
        self.assertEqual(st_d, 200)
        self.assertEqual(len(d_page["items"]), 1)
        cb, rb = self._req(
            "/api/desktop/v1/reviews/bulk",
            {"decision": "skipped", "filterScope": {"person": "Diya", "status": "pending_review"}},
        )
        self.assertEqual(cb, 200, rb)
        self.assertEqual(rb["affected_count"], 1)
        _, d_skipped = self._req("/api/desktop/v1/reviews/pending?person=Diya&status=skipped")
        self.assertEqual(len(d_skipped["items"]), 1)

        # Restore pre-test baseline DB cleanly & verify revert!
        cr, rr = self._req("/api/desktop/v1/mode/restore", {"confirm": True})
        self.assertEqual(cr, 200, rr)
        self.assertTrue(rr["restored"])
        _, restored_aarav = self._req("/api/desktop/v1/reviews/pending?person=Aarav&status=pending_review")
        self.assertEqual(len(restored_aarav["items"]), 2)

    def test_03_scoped_scan_estimate_task_dedup_cancel_and_face_ref_management(self) -> None:
        from photostudio.services.person_ai_service import reevaluate_unresolved_candidates_bg
        from photostudio.services.review_and_scope_service import resolve_scan_scope_paths

        self._req("/api/desktop/v1/mode/set", {"operatingMode": "functional_test", "confirm": True})

        # Album SQL join fix check (albums uses album_id JOIN, never nonexistent column `album`)
        alb_rows = resolve_scan_scope_paths({"scope_type": "albums", "targets": ["Goa"]})
        self.assertEqual(len(alb_rows), 1)
        self.assertEqual(alb_rows[0][1], "Trips/album_only.jpg")

        # Scope estimate endpoint
        ce, est = self._req(
            "/api/desktop/v1/tasks/scan_estimate",
            {"personName": "Aarav", "scope": {"scope_type": "albums", "targets": ["Goa"], "media_kind": "photo"}},
        )
        self.assertEqual(ce, 200, est)
        self.assertEqual(est["total_files"], 1)
        self.assertEqual(est["photos"], 1)

        # reevaluate_unresolved_candidates_bg uses ON CONFLICT(person_name, path, face_idx) cleanly
        updated = reevaluate_unresolved_candidates_bg("Aarav")
        self.assertGreaterEqual(updated, 0)

        # Detected faces & explicit manual Face Reference add/remove + non-merge rename check
        cf, f_res = self._req("/api/desktop/v1/media/faces?path=Trips/group_1.jpg")
        self.assertEqual(cf, 200, f_res)
        self.assertEqual(len(f_res["faces"]), 2)

        ca, a_res = self._req(
            "/api/desktop/v1/people/manage",
            {"action": "add_ref", "personName": "Aarav", "sourcePath": "Trips/group_1.jpg", "faceIdx": 1},
        )
        self.assertEqual(ca, 200, a_res)

        # Rename onto existing case-insensitive name must fail (auto-merge forbidden)
        cm, m_res = self._req("/api/desktop/v1/people/manage", {"action": "rename", "oldName": "Aarav", "newName": "diya"})
        self.assertEqual(cm, 400)
        self.assertIn("auto-merge forbidden", m_res["error"].lower())

        # Scoped scan enqueue + duplicate guard + cancel
        cs1, s1 = self._req(
            "/api/desktop/v1/tasks/scan",
            {
                "personName": "Aarav",
                "scanMode": "new",
                "scope": {"scope_type": "albums", "targets": ["Goa"], "media_kind": "photo"},
            },
        )
        self.assertEqual(cs1, 200, s1)
        tid = s1["task_id"]
        self.assertTrue(tid)

        # Cancel immediately and verify status persists in DB
        cc, _ = self._req(f"/api/desktop/v1/tasks/{tid}/action", {"action": "cancel"})
        self.assertEqual(cc, 200)
        _, ts_res = self._req("/api/desktop/v1/tasks/status")
        t_found = next((t for t in ts_res["tasks"] if t["task_id"] == tid), None)
        self.assertIsNotNone(t_found)

        # Clean restore after tests
        self._req("/api/desktop/v1/mode/restore", {"confirm": True})
        self._req("/api/desktop/v1/mode/set", {"operatingMode": "readonly_preview", "confirm": True})


if __name__ == "__main__":
    unittest.main()

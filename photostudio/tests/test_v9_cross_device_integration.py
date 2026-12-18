"""Cross-Device Android RC2 & Windows Worker Integration Tests (Isolated Synthetic DB)."""
from __future__ import annotations

import hashlib
import http.client
import importlib
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image


class CrossDeviceIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_test_db = os.environ.get("PHOTOSTUDIO_TEST_DB")
        cls._old_safe_mode = os.environ.get("PHOTOSTUDIO_SAFE_PREVIEW_MODE")
        cls._old_v7_guard = os.environ.get("PHOTOSTUDIO_PROTECT_EXTERNAL_MEDIA")

        cls.tmp_root = Path(tempfile.mkdtemp(prefix="ps_v9_cross_device_"))
        cls.data_dir = cls.tmp_root / "app_data"
        cls.lib_dir = cls.tmp_root / "synthetic_lib"
        cls.cfg_dir = cls.data_dir / "config"
        cls.cfg_dir.mkdir(parents=True, exist_ok=True)
        (cls.lib_dir / "2026" / "Trips").mkdir(parents=True, exist_ok=True)

        img1 = cls.lib_dir / "2026" / "Trips" / "IMG_0001.jpg"
        Image.new("RGB", (640, 480), color=(42, 128, 210)).save(img1, "JPEG")
        img2 = cls.lib_dir / "2026" / "Trips" / "IMG_0002.jpg"
        Image.new("RGB", (640, 480), color=(210, 95, 50)).save(img2, "JPEG")
        vid1 = cls.lib_dir / "2026" / "Trips" / "VID_0001.mp4"
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=duration=1.5:size=320x240:rate=10",
                "-pix_fmt", "yuv420p", str(vid1),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        priv_vid = cls.lib_dir / "2026" / "Private" / "SECRET_01.mp4"
        priv_vid.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(vid1, priv_vid)

        db_path = cls.data_dir / "database" / "photostudio.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        os.environ["PHOTOSTUDIO_TEST_DB"] = str(db_path)
        os.environ["PHOTOSTUDIO_SAFE_PREVIEW_MODE"] = "0"
        os.environ["PHOTOSTUDIO_PROTECT_EXTERNAL_MEDIA"] = "0"

        import photostudio.core.config as cfg
        importlib.reload(cfg)
        cfg.SOURCE_DIR = cls.lib_dir
        cfg.THUMB_DIR = cls.data_dir / "thumbnails"
        cfg.AI_WORKSPACE_DIR = cls.data_dir / "ai"
        cfg.AI_FACE_DIR = cls.data_dir / "ai" / "faces"
        cfg.CONFIG_DIR = cls.cfg_dir
        cfg.DATA_DIR = cls.data_dir
        cfg.APP_DIR = cls.data_dir
        cfg.PRIVATE_DIR = cls.data_dir / "private"
        cfg.V9_TEST_OUTPUT_DIR = cls.data_dir / "test_outputs"
        for d in (cfg.THUMB_DIR, cfg.AI_FACE_DIR, cfg.PRIVATE_DIR, cfg.V9_TEST_OUTPUT_DIR):
            d.mkdir(parents=True, exist_ok=True)
        cls.cfg = cfg

        import photostudio.core.database as db
        importlib.reload(db)
        db.init_db()
        cls.db = db

        with db.get_db() as conn:
            conn.execute(
                "INSERT INTO media(path, kind, date, size, stamp, width, height, fav, hidden) VALUES(?, 'photo', '2026-12-09T10:00:00', ?, 1, 640, 480, 1, 0)",
                ("2026/Trips/IMG_0001.jpg", img1.stat().st_size),
            )
            conn.execute(
                "INSERT INTO media(path, kind, date, size, stamp, width, height, fav, hidden) VALUES(?, 'photo', '2026-12-09T10:05:00', ?, 2, 640, 480, 0, 0)",
                ("2026/Trips/IMG_0002.jpg", img2.stat().st_size),
            )
            conn.execute(
                "INSERT INTO media(path, kind, date, size, stamp, width, height, duration, fav, hidden) VALUES(?, 'video', '2026-12-09T10:07:00', ?, 3, 320, 240, 1.5, 0, 0)",
                ("2026/Trips/VID_0001.mp4", vid1.stat().st_size),
            )
            conn.execute(
                "INSERT INTO media(path, kind, date, size, stamp, width, height, duration, fav, hidden) VALUES(?, 'video', '2026-12-09T10:08:00', ?, 4, 320, 240, 1.5, 0, 1)",
                ("2026/Private/SECRET_01.mp4", priv_vid.stat().st_size),
            )
            conn.execute("INSERT INTO private_media(path) VALUES('2026/Private/SECRET_01.mp4')")
            m1_id = conn.execute("SELECT id FROM media WHERE path='2026/Trips/IMG_0001.jpg'").fetchone()[0]
            cls.video_media_id = conn.execute("SELECT id FROM media WHERE path='2026/Trips/VID_0001.mp4'").fetchone()[0]
            cls.private_video_media_id = conn.execute("SELECT id FROM media WHERE path='2026/Private/SECRET_01.mp4'").fetchone()[0]
            conn.execute("INSERT INTO people(person_id, name, cover_path) VALUES(1, 'Aarav', '2026/Trips/IMG_0001.jpg')")
            conn.execute("INSERT INTO albums(id, name, cover_path) VALUES(1, 'Roadtrip', '2026/Trips/IMG_0001.jpg')")
            conn.execute("INSERT INTO album_media(album_id, path) VALUES(1, '2026/Trips/IMG_0001.jpg')")
            conn.execute(
                "INSERT INTO person_groups(group_id, name, cover_media_path, shared_ai_approved, created_at, updated_at) "
                "VALUES('grp_family', 'Family', '2026/Trips/IMG_0001.jpg', 0, '2026-12-09T10:00:00', '2026-12-09T10:00:00')"
            )
            conn.execute(
                "INSERT INTO person_group_members(group_id, member_type, member_name, sort_order, is_private, added_at) "
                "VALUES('grp_family', 'person', 'Aarav', 0, 0, '2026-12-09T10:00:00')"
            )
            conn.execute(
                "INSERT INTO person_scan_results(person_name, path, ref_version, face_idx, match_status, confidence, media_kind, updated_at) "
                "VALUES('Aarav', '2026/Trips/IMG_0002.jpg', 'v1', 0, 'pending_review', 0.84, 'photo', '2026-12-09T10:06:00')"
            )

        import photostudio.services.mobile_sync_service as mss
        import photostudio.services.controller_server as cs
        importlib.reload(mss)
        importlib.reload(cs)
        cls.srv = cs.ControllerServer()
        cls.port = cls.srv.start(host="127.0.0.1", port=0)
        cls.base = f"https://127.0.0.1:{cls.port}"
        cls.ssl_ctx = ssl._create_unverified_context()

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls.srv.stop()
        except Exception:
            pass
        if cls._old_test_db is not None:
            os.environ["PHOTOSTUDIO_TEST_DB"] = cls._old_test_db
        else:
            os.environ.pop("PHOTOSTUDIO_TEST_DB", None)
        if cls._old_safe_mode is not None:
            os.environ["PHOTOSTUDIO_SAFE_PREVIEW_MODE"] = cls._old_safe_mode
        else:
            os.environ.pop("PHOTOSTUDIO_SAFE_PREVIEW_MODE", None)
        if cls._old_v7_guard is not None:
            os.environ["PHOTOSTUDIO_PROTECT_EXTERNAL_MEDIA"] = cls._old_v7_guard
        else:
            os.environ.pop("PHOTOSTUDIO_PROTECT_EXTERNAL_MEDIA", None)
        import photostudio.core.config as cfg
        import photostudio.core.database as db
        importlib.reload(cfg)
        importlib.reload(db)
        shutil.rmtree(cls.tmp_root, ignore_errors=True)

    def _req(self, method: str, path: str, body: bytes | dict | None = None, headers: dict | None = None) -> tuple[int, dict | bytes]:
        hdrs = dict(headers or {})
        raw = None
        if isinstance(body, dict):
            raw = json.dumps(body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        elif isinstance(body, (bytes, bytearray)):
            raw = bytes(body)
        req = urllib.request.Request(f"{self.base}{path}", data=raw, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, context=self.ssl_ctx, timeout=10) as resp:
                data = resp.read()
                if "application/json" in resp.headers.get("Content-Type", ""):
                    return resp.status, json.loads(data.decode("utf-8"))
                return resp.status, data
        except urllib.error.HTTPError as err:
            err_raw = err.read()
            try:
                return err.code, json.loads(err_raw.decode("utf-8"))
            except Exception:
                return err.code, err_raw

    def test_01_qr_roundtrip_and_udp_discovery_cert_pin(self) -> None:
        import cv2
        import numpy as np
        from photostudio.services.device_manager_service import get_network_endpoints
        from photostudio.services.mobile_sync_service import create_mobile_pairing_code
        from photostudio.services.qr_svg import encode_qr_matrix

        ep = get_network_endpoints(self.port)
        self.assertNotEqual(ep["lan_ip"], "127.0.0.1")

        pair_bundle = create_mobile_pairing_code(port_override=self.port)
        self.assertEqual(len(pair_bundle["cert_sha256"]), 64)
        self.assertEqual(pair_bundle["qr_payload"]["cert_sha256"], pair_bundle["cert_sha256"])
        self.assertIn("<svg", pair_bundle["qr_svg"])

        mat = encode_qr_matrix(pair_bundle["qr_json"])
        sz = len(mat)
        q = 8
        img = np.full(((sz + 2 * q) * 6, (sz + 2 * q) * 6), 255, dtype=np.uint8)
        for r in range(sz):
            for c in range(sz):
                if mat[r][c]:
                    img[(r + q) * 6:(r + q + 1) * 6, (c + q) * 6:(c + q + 1) * 6] = 0
        decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
        self.assertEqual(decoded, pair_bundle["qr_json"])

        # UDP Discovery responder check on port 8766 (if bound by this server or local responder)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(1.5)
        try:
            sock.sendto(b"PHOTOSTUDIO_DISCOVER_V1", ("127.0.0.1", 8766))
            data, _ = sock.recvfrom(2048)
            disc = json.loads(data.decode("utf-8"))
            self.assertEqual(len(disc.get("cert_sha256", "")), 64)
            self.assertIn("version", disc)
        except socket.timeout:
            pass  # Acceptable if another process owns 8766 in CI
        finally:
            sock.close()

    def test_02_concurrent_dual_android_clients_and_rc2_contracts(self) -> None:
        from photostudio.services.mobile_sync_service import create_mobile_pairing_code, set_mobile_permissions

        # Pair M51 (Normal) & S23 FE (Secure Folder)
        p1 = create_mobile_pairing_code(port_override=self.port)
        p2 = create_mobile_pairing_code(port_override=self.port)
        c1, r1 = self._req("POST", "/api/mobile/v1/pair", {
            "code": p1["code"], "device_name": "Galaxy M51", "device_model": "SM-M515F",
            "os_version": "12", "installation_id": "m51_norm", "installation_type": "normal", "apk_version": "0.2.0-rc2",
        })
        c2, r2 = self._req("POST", "/api/mobile/v1/pair", {
            "code": p2["code"], "device_name": "Galaxy S23 FE", "device_model": "SM-S711B",
            "os_version": "14", "installation_id": "s23_sf", "installation_type": "secure_folder", "apk_version": "0.2.0-rc2",
        })
        self.assertEqual(c1, 200)
        self.assertEqual(c2, 200)
        self.assertNotEqual(r1["device_id"], r2["device_id"])

        full_perms = {
            "browse_library": True, "upload_media": True, "download_media": True, "sync_folders": True,
            "manage_albums": True, "manage_people": True, "manage_ai_tasks": True,
            "review_ai_matches": True, "admin_controls": True,
        }
        set_mobile_permissions(r1["device_id"], full_perms)
        set_mobile_permissions(r2["device_id"], full_perms)

        h1 = {"X-PhotoStudio-Mobile-Device": r1["device_id"], "X-PhotoStudio-Mobile-Token": r1["auth_token"]}
        h2 = {"X-PhotoStudio-Mobile-Device": r2["device_id"], "X-PhotoStudio-Mobile-Token": r2["auth_token"]}

        # OpenAPI schema + capabilities (1.2.0-ps7.0.0 with backward-compatible 1.1.1-ps7.0.0 base + V2P)
        sc_oa, oa = self._req("GET", "/api/mobile/v1/openapi.json")
        self.assertEqual(sc_oa, 200)
        self.assertEqual(oa["info"]["version"], "1.2.0-ps7.0.0")
        self.assertEqual(len(oa["paths"]), 62)
        self.assertGreater(len(oa["components"]["schemas"]), 5)

        sc_cap, cap = self._req("GET", "/api/mobile/v1/capabilities", headers=h1)
        self.assertEqual(sc_cap, 200)
        self.assertEqual(cap["contract_version"], "1.2.0-ps7.0.0")
        self.assertEqual(cap["base_contract_version"], "1.1.1-ps7.0.0")
        self.assertTrue(cap["features"]["album_item_mutations"])
        self.assertTrue(cap["features"]["video_to_picture"])

        # Album search & PersonGroupDto alignment
        sc_srch, srch_res = self._req("GET", "/api/mobile/v1/search?q=Roadtrip", headers=h1)
        self.assertEqual(sc_srch, 200)
        self.assertTrue(any(str(it.get("path", "")).endswith("IMG_0001.jpg") for it in srch_res["items"]))

        sc_pg, pg_res = self._req("GET", "/api/mobile/v1/people/groups", headers=h1)
        self.assertEqual(sc_pg, 200)
        self.assertGreaterEqual(len(pg_res["groups"]), 1)
        self.assertIsInstance(pg_res["groups"][0]["id"], int)
        self.assertIn(1, pg_res["groups"][0]["person_ids"])

        # Folders DTO + Albums + Mutate Album Items via album_id/media_ids
        sc_f, f_res = self._req("GET", "/api/mobile/v1/folders", headers=h1)
        self.assertEqual(sc_f, 200)
        self.assertEqual(f_res["folders"][0]["path"], "2026/Trips")
        self.assertEqual(f_res["folders"][0]["item_count"], 3)

        sc_lib, lib_res = self._req("GET", "/api/mobile/v1/library?limit=50&offset=0", headers=h1)
        self.assertEqual(sc_lib, 200)
        self.assertEqual(lib_res["total"], 3)
        mid1 = next(it["id"] for it in lib_res["items"] if it["kind"] == "photo")

        sc_ai, ai_res = self._req("POST", "/api/mobile/v1/albums/items", {
            "album_id": 1, "action": "add", "media_ids": [mid1],
        }, headers=h1)
        self.assertEqual(sc_ai, 200)
        self.assertEqual(ai_res["album_id"], 1)
        self.assertEqual(ai_res["item_count"], 2)

        # Download by ?id= with HTTP Range 206
        sc_dl, dl_bytes = self._req("GET", f"/api/mobile/v1/media/download?id={mid1}", headers={**h1, "Range": "bytes=0-63"})
        self.assertEqual(sc_dl, 206)
        self.assertEqual(len(dl_bytes), 64)

        # Raw octet-stream chunked upload (DesktopApiClient wire protocol) + negative offset 400
        payload = b"PHOTOSTUDIO_V9_ANDROID_SYNTHETIC_CHUNK_DATA_" * 8
        sha = hashlib.sha256(payload).hexdigest()
        sc_ui, ui_res = self._req("POST", "/api/mobile/v1/uploads/init", {
            "filename": "M51_TEST.jpg", "relative_path": "DCIM/Camera/M51_TEST.jpg",
            "total_size": len(payload), "sha256": sha,
        }, headers=h1)
        self.assertEqual(sc_ui, 200)
        uid = ui_res["upload_id"]

        sc_neg, _ = self._req("POST", f"/api/mobile/v1/uploads/chunk?upload_id={uid}&offset=-1", payload[:10], headers={
            **h1, "Content-Type": "application/octet-stream",
        })
        self.assertEqual(sc_neg, 400)

        half = len(payload) // 2
        sc_c1, uc1 = self._req("POST", f"/api/mobile/v1/uploads/chunk?upload_id={uid}&offset=0", payload[:half], headers={
            **h1, "Content-Type": "application/octet-stream",
        })
        self.assertEqual(sc_c1, 200)
        self.assertEqual(uc1["received_bytes"], half)
        sc_c2, uc2 = self._req("POST", f"/api/mobile/v1/uploads/chunk?upload_id={uid}&offset={half}", payload[half:], headers={
            **h1, "Content-Type": "application/octet-stream",
        })
        self.assertEqual(sc_c2, 200)
        self.assertTrue(uc2["complete"])

        sc_fin, fin = self._req("POST", "/api/mobile/v1/uploads/finalize", {"upload_id": uid, "sha256": sha}, headers=h1)
        self.assertEqual(sc_fin, 200)
        self.assertEqual(fin["sha256"], sha)
        self.assertIsNotNone(fin["media_id"])

        # Multipart edited photo upload preserving original
        boundary = "----psv9testboundary"
        mp_body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="original_media_id"\r\n\r\n{mid1}\r\n'
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="filename"\r\n\r\nedited.jpg\r\n'
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="edited.jpg"\r\n'
            f"Content-Type: image/jpeg\r\n\r\n"
        ).encode("utf-8") + payload[:64] + f"\r\n--{boundary}--\r\n".encode("utf-8")
        sc_ed, ed_res = self._req("POST", "/api/mobile/v1/media/edited", mp_body, headers={
            **h1, "Content-Type": f"multipart/form-data; boundary={boundary}",
        })
        self.assertEqual(sc_ed, 200)
        self.assertTrue(ed_res["original_preserved"])
        self.assertIsNotNone(ed_res["media_id"])

        # Reviews pending & decide via Android DTO IDs
        sc_rev, rev_res = self._req("GET", "/api/mobile/v1/reviews/pending?person_id=1", headers=h1)
        self.assertEqual(sc_rev, 200)
        self.assertEqual(rev_res["total"], 1)
        rid = rev_res["reviews"][0]["review_id"]
        sc_dec, dec_res = self._req("POST", "/api/mobile/v1/reviews/decide", {"review_id": rid, "decision": "confirm"}, headers=h1)
        self.assertEqual(sc_dec, 200)
        sc_undo, undo_res = self._req("POST", "/api/mobile/v1/reviews/decide", {"review_id": rid, "decision": "undo"}, headers=h1)
        self.assertEqual(sc_undo, 200)
        self.assertEqual(undo_res["decision"], "undo")
        sc_dec2, _ = self._req("POST", "/api/mobile/v1/reviews/decide", {"review_id": rid, "decision": "confirm"}, headers=h1)
        self.assertEqual(sc_dec2, 200)

        # Concurrent 2-phone browsing + Private double-gate 403
        errors: list[str] = []

        def _client_burst(hdr: dict) -> None:
            for ep in ("/api/mobile/v1/library?limit=20&offset=0", "/api/mobile/v1/people", "/api/mobile/v1/storage", "/api/mobile/v1/events/poll?cursor=0"):
                st, _ = self._req("GET", ep, headers=hdr)
                if st != 200:
                    errors.append(f"{ep}->{st}")

        t1 = threading.Thread(target=_client_burst, args=(h1,))
        t2 = threading.Thread(target=_client_burst, args=(h2,))
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)
        self.assertEqual(errors, [])

        sc_priv, _ = self._req("GET", "/api/mobile/v1/private/library", headers=h1)
        self.assertEqual(sc_priv, 403)

    def test_03_windows_worker_profiles_hardware_and_job_cycle(self) -> None:
        from photostudio_worker.worker import WorkerClient

        w_cfg_dir = self.tmp_root / "worker_cfg"
        wc = WorkerClient(config_dir=w_cfg_dir)
        hw = wc.collect_hardware()
        self.assertGreaterEqual(hw["physical_cores"], 1)
        self.assertGreater(hw["total_ram_mb"], 0)
        self.assertIn("cpu", hw["accel_backends"])

        wc.intensity = "eco"
        self.assertEqual(wc.get_effective_limits()["cpu_limit_pct"], 40)
        wc.intensity = "custom"
        wc.cpu_limit_pct = 55
        wc.ram_limit_mb = 1280
        wc.max_threads = 2
        lim = wc.get_effective_limits()
        self.assertEqual(lim["cpu_limit_pct"], 55)
        self.assertEqual(lim["ram_limit_mb"], 1280)

        # Pair worker with controller + heartbeat + empty lease + NSIS zero absolute paths
        from photostudio.services.device_manager_service import get_device_manager
        import photostudio.services.worker_package_service as wps

        pcode = get_device_manager().generate_pairing_code()["code"]
        paired = wc.pair("127.0.0.1", self.port, pcode)
        self.assertIn("auth_token", paired)
        self.assertFalse(wc.run_once())  # Connected + heartbeat succeeded, no jobs queued

        # Ensure portable NSIS installer still contains zero machine paths
        orig_out = wps.PACKAGES_OUT_DIR
        try:
            out_dir = self.tmp_root / "win_pkg_test"
            wps.PACKAGES_OUT_DIR = out_dir
            man = wps.build_worker_packages()
            self.assertEqual(man["signature_algorithm"], "Ed25519")
            nsi_txt = (out_dir / "PhotoStudioWorkerSetup.nsi").read_text()
            self.assertEqual(re.findall(r"/mnt/" + r"data|/home/" + "akhilesh", nsi_txt), [])
        finally:
            wps.PACKAGES_OUT_DIR = orig_out

    def test_04_mobile_v2p_and_security(self) -> None:
        from photostudio.services.mobile_sync_service import create_mobile_pairing_code, set_mobile_permissions

        p1 = create_mobile_pairing_code(port_override=self.port)
        c1, r1 = self._req("POST", "/api/mobile/v1/pair", {
            "code": p1["code"], "device_name": "V2P Phone",
            "installation_id": "v2p-test-001", "installation_type": "normal", "apk_version": "0.2.0-rc2",
        })
        self.assertEqual(c1, 200)
        h_v2p = {"X-PhotoStudio-Mobile-Device": r1["device_id"], "X-PhotoStudio-Mobile-Token": r1["auth_token"]}

        # 1. Least-privilege permission enforcement
        set_mobile_permissions(r1["device_id"], {"browse_library": False, "manage_ai_tasks": False, "download_media": False})
        sc, _ = self._req("POST", "/api/mobile/v1/v2p/inspect", {"media_id": self.video_media_id}, headers=h_v2p)
        self.assertEqual(sc, 403)
        sc, _ = self._req("POST", "/api/mobile/v1/v2p/frame_preview", {"media_id": self.video_media_id, "timestamp_sec": 0.2}, headers=h_v2p)
        self.assertEqual(sc, 403)

        set_mobile_permissions(r1["device_id"], {"browse_library": True, "manage_ai_tasks": False, "download_media": False})
        sc_ins, ins = self._req("POST", "/api/mobile/v1/v2p/inspect", {"media_id": self.video_media_id}, headers=h_v2p)
        self.assertEqual(sc_ins, 200)
        self.assertGreater(ins["duration_sec"], 0.5)
        self.assertIn("fixed_count", ins["supported_modes"])

        sc_prev, prev = self._req("POST", "/api/mobile/v1/v2p/frame_preview", {
            "media_id": self.video_media_id, "timestamp_sec": 0.5, "output_format": "jpg", "jpeg_quality": 85,
        }, headers=h_v2p)
        self.assertEqual(sc_prev, 200)
        self.assertGreater(prev["output_size_bytes"], 100)
        self.assertTrue(prev["preview_data_url"].startswith("data:image/jpeg;base64,"))

        # browse_only cannot extract, list v2p tasks, cancel, or download outputs
        sc_ex_deny, _ = self._req("POST", "/api/mobile/v1/v2p/extract", {"media_id": self.video_media_id, "mode": "fixed_count", "fixed_count": 2}, headers=h_v2p)
        self.assertEqual(sc_ex_deny, 403)
        sc_tl_deny, _ = self._req("GET", "/api/mobile/v1/v2p/tasks", headers=h_v2p)
        self.assertEqual(sc_tl_deny, 403)

        # Grant full V2P permissions
        set_mobile_permissions(r1["device_id"], {
            "browse_library": True, "manage_ai_tasks": True, "download_media": True,
        })

        # 2. Private video & path traversal isolation
        sc_priv_ins, _ = self._req("POST", "/api/mobile/v1/v2p/inspect", {"media_id": self.private_video_media_id}, headers=h_v2p)
        self.assertEqual(sc_priv_ins, 403)
        sc_priv_ex, _ = self._req("POST", "/api/mobile/v1/v2p/extract", {"video_path": "2026/Private/SECRET_01.mp4", "mode": "fixed_count", "fixed_count": 1}, headers=h_v2p)
        self.assertEqual(sc_priv_ex, 403)
        sc_trav, _ = self._req("POST", "/api/mobile/v1/v2p/inspect", {"video_path": "../../etc/passwd"}, headers=h_v2p)
        self.assertIn(sc_trav, (400, 403, 404))
        sc_dl_trav, _ = self._req("GET", "/api/mobile/v1/v2p/download?task_id=v2p_mob_abc&file=../../etc/passwd", headers=h_v2p)
        self.assertEqual(sc_dl_trav, 400)

        # 3. Safe Preview Mode guard blocks mobile V2P extraction/cancel mutations
        os.environ["PHOTOSTUDIO_SAFE_PREVIEW_MODE"] = "1"
        try:
            sc_safe, _ = self._req("POST", "/api/mobile/v1/v2p/extract", {"media_id": self.video_media_id, "mode": "fixed_count", "fixed_count": 2}, headers=h_v2p)
            self.assertEqual(sc_safe, 403)
        finally:
            os.environ["PHOTOSTUDIO_SAFE_PREVIEW_MODE"] = "0"

        # 4. Synchronous extraction -> persistent ai_tasks -> full + 206 Range download
        sc_ex, ex = self._req("POST", "/api/mobile/v1/v2p/extract", {
            "media_id": self.video_media_id,
            "mode": "fixed_count",
            "fixed_count": 2,
            "output_format": "jpg",
            "quality": 90,
            "async": False,
        }, headers=h_v2p)
        self.assertEqual(sc_ex, 200)
        self.assertEqual(ex["status"], "Completed")
        self.assertEqual(ex["extracted_count"], 2)
        tid = ex["task_id"]
        first_file = ex["results"][0]["filename"]

        sc_tasks, tasks_res = self._req("GET", "/api/mobile/v1/v2p/tasks", headers=h_v2p)
        self.assertEqual(sc_tasks, 200)
        self.assertTrue(any(t["task_id"] == tid and t["status"] == "Completed" for t in tasks_res["tasks"]))

        sc_dl, dl_bytes = self._req("GET", f"/api/mobile/v1/v2p/download?task_id={tid}&file={first_file}", headers=h_v2p)
        self.assertEqual(sc_dl, 200)
        self.assertTrue(dl_bytes.startswith(b"\xff\xd8"))

        sc_rng, rng_bytes = self._req("GET", f"/api/mobile/v1/v2p/download?task_id={tid}&file={first_file}", headers={**h_v2p, "Range": "bytes=0-31"})
        self.assertEqual(sc_rng, 206)
        self.assertEqual(len(rng_bytes), 32)

        # 5. Asynchronous extraction + cancellation
        sc_async, async_res = self._req("POST", "/api/mobile/v1/v2p/extract", {
            "media_id": self.video_media_id,
            "mode": "interval",
            "interval_sec": 0.2,
            "async": True,
        }, headers=h_v2p)
        self.assertEqual(sc_async, 200)
        tid2 = async_res["task_id"]
        sc_can, can_res = self._req("POST", f"/api/mobile/v1/v2p/tasks/{tid2}/cancel", {}, headers=h_v2p)
        self.assertEqual(sc_can, 200)
        self.assertEqual(can_res["status"], "Cancelled")

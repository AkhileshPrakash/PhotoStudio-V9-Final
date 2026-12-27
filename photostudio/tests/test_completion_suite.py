"""Targeted regression suite verifying PhotoStudio V9 completion fixes using stdlib unittest."""
from __future__ import annotations

import hashlib
import importlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock


def _install_optional_stubs() -> None:
    """Provide lightweight stubs only when optional GUI/CV wheels are absent."""
    if "numpy" not in sys.modules:
        try:
            importlib.import_module("numpy")
        except ImportError:
            np_mod = types.ModuleType("numpy")
            np_mod.ndarray = object  # type: ignore[attr-defined]
            np_mod.float32 = float  # type: ignore[attr-defined]
            np_mod.uint8 = int  # type: ignore[attr-defined]
            np_mod.array = lambda x, dtype=None: x  # type: ignore[attr-defined]
            np_mod.asarray = lambda x, dtype=None: x  # type: ignore[attr-defined]
            np_mod.zeros = lambda shape, dtype=None: []  # type: ignore[attr-defined]
            np_mod.frombuffer = lambda buf, dtype=None: bytes(buf)  # type: ignore[attr-defined]
            np_mod.linalg = types.SimpleNamespace(norm=lambda x: 1.0)  # type: ignore[attr-defined]
            sys.modules["numpy"] = np_mod

    if "cv2" not in sys.modules:
        try:
            importlib.import_module("cv2")
        except ImportError:
            cv2_mod = types.ModuleType("cv2")
            cv2_mod.IMREAD_COLOR = 1  # type: ignore[attr-defined]
            cv2_mod.imdecode = lambda arr, flags=1: arr if bytes(arr).startswith(b"\x89PNG") else None  # type: ignore[attr-defined]
            cv2_mod.setNumThreads = lambda n: None  # type: ignore[attr-defined]
            cv2_mod.FaceDetectorYN = types.SimpleNamespace(create=lambda *a, **kw: None)  # type: ignore[attr-defined]
            cv2_mod.FaceRecognizerSF = types.SimpleNamespace(create=lambda *a, **kw: None)  # type: ignore[attr-defined]
            sys.modules["cv2"] = cv2_mod

    if "PIL" not in sys.modules:
        try:
            importlib.import_module("PIL")
        except ImportError:
            pil_mod = types.ModuleType("PIL")
            img_mod = types.ModuleType("PIL.Image")
            ops_mod = types.ModuleType("PIL.ImageOps")
            pil_mod.Image = img_mod  # type: ignore[attr-defined]
            pil_mod.ImageOps = ops_mod  # type: ignore[attr-defined]
            sys.modules["PIL"] = pil_mod
            sys.modules["PIL.Image"] = img_mod
            sys.modules["PIL.ImageOps"] = ops_mod

    if "psutil" not in sys.modules:
        try:
            importlib.import_module("psutil")
        except ImportError:
            ps_mod = types.ModuleType("psutil")
            ps_mod.virtual_memory = lambda: types.SimpleNamespace(  # type: ignore[attr-defined]
                total=8 * 1024 * 1024 * 1024,
                available=4 * 1024 * 1024 * 1024,
            )
            ps_mod.cpu_count = lambda logical=True: 4  # type: ignore[attr-defined]
            ps_mod.cpu_percent = lambda interval=0.05: 5.0  # type: ignore[attr-defined]
            ps_mod.sensors_battery = lambda: None  # type: ignore[attr-defined]
            sys.modules["psutil"] = ps_mod

    if "PySide6" not in sys.modules:
        try:
            importlib.import_module("PySide6.QtCore")
        except ImportError:
            class _Signal:
                def __init__(self, *args, **kwargs):
                    self._cbs = []
                def connect(self, cb):
                    self._cbs.append(cb)
                def emit(self, *args, **kwargs):
                    for cb in list(self._cbs):
                        try:
                            cb(*args, **kwargs)
                        except Exception:
                            pass
                def __get__(self, obj, objtype=None):
                    return self

            class _QObject:
                def __init__(self, *args, **kwargs):
                    pass

            pyside_mod = types.ModuleType("PySide6")
            qtcore_mod = types.ModuleType("PySide6.QtCore")
            qtcore_mod.QObject = _QObject  # type: ignore[attr-defined]
            qtcore_mod.Signal = _Signal  # type: ignore[attr-defined]
            qtcore_mod.Slot = lambda *a, **kw: (lambda fn: fn)  # type: ignore[attr-defined]
            qtcore_mod.QThread = _QObject  # type: ignore[attr-defined]
            qtcore_mod.QTimer = _QObject  # type: ignore[attr-defined]
            pyside_mod.QtCore = qtcore_mod  # type: ignore[attr-defined]
            sys.modules["PySide6"] = pyside_mod
            sys.modules["PySide6.QtCore"] = qtcore_mod


class PhotoStudioCompletionRegressionTest(unittest.TestCase):
    """End-to-end backend, desktop bridge, media health, and worker IPC tests."""

    @classmethod
    def setUpClass(cls) -> None:
        _install_optional_stubs()
        cls._tmp = tempfile.TemporaryDirectory(prefix="ps_v9_suite_")
        cls._root = Path(cls._tmp.name)
        cls.app_dir = cls._root / "app_data"
        cls.src_dir = cls._root / "source_media"
        cls.app_dir.mkdir(parents=True, exist_ok=True)
        cls.src_dir.mkdir(parents=True, exist_ok=True)
        cls.db_path = cls.app_dir / "photostudio_test.db"

        cls._env_patch = mock.patch.dict(
            os.environ,
            {
                "PHOTOSTUDIO_DATA_DIR": str(cls.app_dir),
                "PHOTOSTUDIO_DRIVE": str(cls.src_dir),
                "PHOTOSTUDIO_TEST_DB": str(cls.db_path),
                "PHOTOSTUDIO_SAFE_PREVIEW_MODE": "1",
                "PHOTOSTUDIO_ALLOW_SYNTHETIC_MEDIA_WRITES": "1",
            },
        )
        cls._env_patch.start()

        import photostudio.core.config as cfg
        import photostudio.core.database as db
        import photostudio.services.mobile_sync_service as mobile_sync
        import photostudio.services.media_health_service as health_svc
        import photostudio.services.desktop_bridge as bridge
        import photostudio.services.controller_server as ctrl

        cls.cfg = importlib.reload(cfg)
        cls.db = importlib.reload(db)
        cls.mobile_sync = importlib.reload(mobile_sync)
        cls.health_svc = importlib.reload(health_svc)
        cls.bridge = importlib.reload(bridge)
        cls.ctrl = importlib.reload(ctrl)

        cls.cfg.set_functional_test_mode(False)
        cls.cfg.ensure_dirs()
        cls.db.init_db()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._env_patch.stop()
        cls._tmp.cleanup()

    def setUp(self) -> None:
        self.cfg.set_functional_test_mode(False)
        with self.db.get_db() as conn:
            for tbl in (
                "mobile_sync_rules",
                "mobile_devices",
                "person_group_members",
                "person_groups",
                "person_media",
                "people",
                "albums",
                "media_health",
                "media",
            ):
                conn.execute(f"DELETE FROM {tbl}")
            conn.execute(
                "INSERT INTO mobile_devices(device_id, device_name, revoked) VALUES('m51-dev', 'Galaxy M51', 0)"
            )
            conn.execute(
                "INSERT INTO mobile_devices(device_id, device_name, revoked) VALUES('s23-dev', 'Galaxy S23', 0)"
            )

    def _seed_media(self, rel_path: str, content: bytes = b"PHOTO", hidden: int = 0) -> str:
        full = self.src_dir / rel_path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_bytes(content)
        digest = hashlib.sha256(content).hexdigest()
        kind = "video" if rel_path.endswith(".mp4") else "photo"
        with self.db.get_db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO media(path, kind, hash, size, hidden) VALUES(?, ?, ?, ?, ?)",
                (rel_path, kind, digest, len(content), hidden),
            )
        return digest

    def test_sync_rules_normalization_upsert_toggle_delete_and_isolation(self) -> None:
        self.assertEqual(self.mobile_sync.normalize_sync_folder("DCIM\\Camera/"), "DCIM/Camera")
        with self.assertRaises(ValueError):
            self.mobile_sync.normalize_sync_folder("../secrets")
        with self.assertRaises(ValueError):
            self.mobile_sync.normalize_sync_folder("C:\\Windows\\System32")

        r1 = self.mobile_sync.upsert_mobile_sync_rule(
            device_id="m51-dev",
            phone_folder="DCIM\\Camera",
            pc_dest_folder="DCIM/Camera",
            sync_mode="upload_only",
            enabled=True,
        )
        # Upserting same normalized pair updates instead of duplicating
        r1_upd = self.mobile_sync.upsert_mobile_sync_rule(
            device_id="m51-dev",
            phone_folder="DCIM/Camera/",
            pc_dest_folder="DCIM/Camera",
            sync_mode="two_way",
            enabled=True,
        )
        self.assertEqual(r1["rule_id"], r1_upd["rule_id"])
        self.assertEqual(len(self.mobile_sync.list_mobile_sync_rules("m51-dev")), 1)
        self.assertEqual(len(self.mobile_sync.list_mobile_sync_rules("s23-dev")), 0)

        self.mobile_sync.set_mobile_sync_rule_enabled("m51-dev", r1["rule_id"], False)
        rules_after_disable = self.mobile_sync.list_mobile_sync_rules("m51-dev")
        self.assertFalse(rules_after_disable[0]["enabled"])

        deleted = self.mobile_sync.delete_mobile_sync_rule("m51-dev", r1["rule_id"])
        self.assertTrue(deleted)
        self.assertEqual(self.mobile_sync.list_mobile_sync_rules("m51-dev"), [])

    def test_dde633c_sync_diff_directions_and_fail_closed_rules(self) -> None:
        cam_digest = self._seed_media("DCIM/Camera/pc_cam.jpg", b"PC_CAM_1")
        dl_digest = self._seed_media("Download/pc_dl.jpg", b"PC_DL_1")
        self._seed_media("Private/secret.jpg", b"PRIVATE_1", hidden=1)

        # Case-insensitive PC folder matching & mode aliases
        diff_dl = self.mobile_sync.compute_sync_diff(
            device_id="m51-dev",
            sync_mode="download_only",
            pc_folder="dcim/camera",
            phone_manifest=[{"rel_path": "DCIM/Camera/new_phone.jpg", "sha256": "a" * 64, "size": 10}],
        )
        # download_only never requests uploads even when phone has un-synced files
        self.assertEqual(diff_dl["to_upload"], [])
        self.assertEqual([x["path"] for x in diff_dl["to_download"]], ["DCIM/Camera/pc_cam.jpg"])
        self.assertEqual(diff_dl["to_download"][0]["sha256"], cam_digest)

        diff_ul = self.mobile_sync.compute_sync_diff(
            device_id="m51-dev",
            sync_mode="upload_only",
            pc_folder="DCIM/Camera",
            phone_manifest=[{"rel_path": "DCIM/Camera/new_phone.jpg", "sha256": "b" * 64, "size": 10}],
        )
        self.assertEqual(diff_ul["to_download"], [])
        self.assertEqual([x["rel_path"] for x in diff_ul["to_upload"]], ["DCIM/Camera/new_phone.jpg"])

        # Same content + same relative path (or matching SHA-256) is deduplicated in two-way sync
        diff_dedup = self.mobile_sync.compute_sync_diff(
            device_id="m51-dev",
            sync_mode="two_way",
            pc_folder="Download",
            phone_manifest=[{"rel_path": "pc_dl.jpg", "sha256": dl_digest, "size": 7}],
        )
        self.assertEqual(diff_dedup["to_download"], [])
        self.assertEqual(diff_dedup["to_upload"], [])

        # Controller adapter fail-closed on empty rules [] and disabled rules
        raw = {
            "to_upload": ["DCIM/Camera/up1.jpg", "Download/up2.jpg", "../escape.jpg"],
            "to_download": [
                {"path": "DCIM/Camera/pc_cam.jpg", "sha256": cam_digest},
                {"path": "Download/pc_dl.jpg", "sha256": dl_digest},
            ],
            "conflicts": [{"rel_path": "Download/c.jpg"}],
        }
        empty_adapted = self.ctrl._adapt_android_sync_diff(raw, rules=[])
        self.assertEqual(empty_adapted["to_upload"], [])
        self.assertEqual(empty_adapted["conflicts"], [])

        disabled_rule = [{
            "rule_id": "r-dis",
            "phone_folder": "DCIM/Camera",
            "pc_dest_folder": "DCIM/Camera",
            "sync_mode": "two_way",
            "enabled": False,
        }]
        dis_adapted = self.ctrl._adapt_android_sync_diff(raw, rules=disabled_rule)
        self.assertEqual(dis_adapted["to_upload"], [])

        upload_rule = [{
            "rule_id": "r-up",
            "phone_folder": "DCIM/Camera",
            "pc_dest_folder": "DCIM/Camera",
            "sync_mode": "phone_to_pc",
            "enabled": True,
        }]
        up_adapted = self.ctrl._adapt_android_sync_diff(raw, rules=upload_rule)
        self.assertEqual(up_adapted["to_upload"], ["DCIM/Camera/up1.jpg"])

        self.mobile_sync.upsert_mobile_sync_rule(
            device_id="m51-dev",
            phone_folder="DCIM/Camera",
            pc_dest_folder="dcim/camera",
            sync_mode="pc_to_phone",
            enabled=True,
        )
        scoped_dl = self.ctrl._android_scoped_sync_downloads("m51-dev", [])
        self.assertEqual([d["path"] for d in scoped_dl], ["DCIM/Camera/pc_cam.jpg"])

    def test_people_groups_crud_mode_guards_and_never_auto_merge(self) -> None:
        with self.db.get_db() as conn:
            conn.execute("INSERT INTO people(name, color) VALUES('Alice', '#C5F568')")
            conn.execute("INSERT INTO people(name, color) VALUES('Bob', '#5FA2FF')")
            conn.execute("INSERT INTO albums(name) VALUES('Summer Trip')")

        # Mode A must reject mutations cleanly
        with self.assertRaises(PermissionError):
            self.bridge.handle_desktop_people_groups_manage({"action": "create", "name": "Family"})

        # Enable Mode B (Functional Test Mode)
        self.bridge.set_operating_mode("functional_test")

        # Never auto-merge conflicting profiles during rename
        with self.assertRaises(ValueError):
            self.bridge.handle_desktop_people_manage({
                "action": "rename",
                "oldName": "Alice",
                "newName": "Bob",
            })

        created = self.bridge.handle_desktop_people_groups_manage({
            "action": "create",
            "name": "Family",
            "personIds": ["Alice", "Bob"],
        })
        self.assertTrue(created["ok"])
        self.assertTrue(created["profilesPreserved"])
        self.assertEqual(len(created["groups"]), 1)
        gid = created["groups"][0]["group_id"]

        added = self.bridge.handle_desktop_people_groups_manage({
            "action": "add_member",
            "groupId": gid,
            "memberType": "album",
            "memberName": "Summer Trip",
        })
        members = {(m["member_type"], m["member_name"]) for m in added["groups"][0]["members"]}
        self.assertIn(("album", "Summer Trip"), members)
        self.assertIn(("person", "Alice"), members)

        renamed = self.bridge.handle_desktop_people_groups_manage({
            "action": "rename",
            "groupId": gid,
            "newName": "Close Family",
        })
        self.assertEqual(renamed["groups"][0]["name"], "Close Family")

        removed = self.bridge.handle_desktop_people_groups_manage({
            "action": "remove_member",
            "groupId": gid,
            "memberType": "person",
            "memberName": "Bob",
        })
        rem_members = {m["member_name"] for m in removed["groups"][0]["members"]}
        self.assertNotIn("Bob", rem_members)

        ungrouped = self.bridge.handle_desktop_people_groups_manage({
            "action": "ungroup",
            "groupId": gid,
        })
        self.assertTrue(ungrouped["profilesPreserved"])
        self.assertEqual(ungrouped["groups"], [])

        # Confirm underlying People profiles & album remain intact
        with self.db.get_db(readonly=True) as conn:
            p_cnt = conn.execute("SELECT COUNT(*) FROM people").fetchone()[0]
            a_cnt = conn.execute("SELECT COUNT(*) FROM albums").fetchone()[0]
        self.assertEqual(p_cnt, 2)
        self.assertEqual(a_cnt, 1)

    def test_system_diagnostics_and_non_destructive_video_recovery(self) -> None:
        diag = self.bridge.get_system_diagnostics_desktop()
        self.assertTrue(diag["ok"])
        self.assertEqual(diag["onlineTmHost"], "127.0.0.1")
        self.assertEqual(diag["autoMergePolicy"], "never_auto_merge")
        self.assertEqual(diag["database"]["journalMode"], "wal")
        self.assertTrue(diag["database"]["integrityOk"])

        # Traversal rejection must fail cleanly without touching filesystem
        bad_trav = self.health_svc.recover_video_safe("../outside.mp4")
        self.assertFalse(bad_trav["ok"])
        self.assertEqual(bad_trav["status"], "Invalid path")

        # Real FFmpeg non-destructive recovery test when ffmpeg/ffprobe exist
        ffmpeg_bin = shutil.which("ffmpeg")
        ffprobe_bin = shutil.which("ffprobe")
        if ffmpeg_bin and ffprobe_bin:
            sample_rel = "Videos/sample_clip.mp4"
            sample_abs = self.src_dir / sample_rel
            sample_abs.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=blue:s=64x64:d=0.3",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    str(sample_abs),
                ],
                check=True,
                capture_output=True,
                timeout=20,
            )
            orig_bytes = sample_abs.read_bytes()
            orig_hash = hashlib.sha256(orig_bytes).hexdigest()
            with self.db.get_db() as conn:
                conn.execute(
                    "INSERT INTO media(path, kind, hash, size, hidden) VALUES(?, 'video', ?, ?, 0)",
                    (sample_rel, orig_hash, len(orig_bytes)),
                )

            rec = self.health_svc.recover_video_safe(sample_rel)
            self.assertTrue(rec["ok"], rec)
            self.assertTrue(rec["original_preserved"])
            rec_file = Path(rec["recovered_path"])
            self.assertTrue(rec_file.is_file())
            self.assertIn(str(self.app_dir / "recovered"), str(rec_file))
            # Original media must be byte-for-byte untouched
            self.assertEqual(hashlib.sha256(sample_abs.read_bytes()).hexdigest(), orig_hash)

            # Corrupt bytes that cannot be recovered report failure cleanly and do not alter source
            bad_rel = "Videos/irrecoverable.mp4"
            bad_abs = self.src_dir / bad_rel
            bad_abs.write_bytes(b"NOT_A_VALID_MP4_CONTAINER_HEADER_00000000")
            bad_rec = self.health_svc.recover_video_safe(bad_rel)
            self.assertFalse(bad_rec["ok"])
            self.assertIn("error", bad_rec)
            self.assertEqual(bad_abs.read_bytes(), b"NOT_A_VALID_MP4_CONTAINER_HEADER_00000000")

    def test_worker_diagnostic_limits_and_headless_gui_ipc(self) -> None:
        worker_dir = Path(__file__).resolve().parents[2] / "photostudio_worker"
        if str(worker_dir) not in sys.path:
            sys.path.insert(0, str(worker_dir))

        import diagnostic as w_diag  # type: ignore
        import worker as w_mod  # type: ignore

        with tempfile.TemporaryDirectory(prefix="ps_worker_diag_") as dtmp:
            diag_out = w_diag.run_diagnostic(out_dir=Path(dtmp))
            self.assertIn("generated_at", diag_out)
            self.assertIn("dependencies", diag_out)
            self.assertTrue(any(p.name.endswith(".json") for p in Path(dtmp).iterdir()))

        with tempfile.TemporaryDirectory(prefix="ps_worker_cfg_") as wtmp:
            cfg_dir = Path(wtmp)
            client = w_mod.WorkerClient(config_dir=cfg_dir)
            client.intensity = "custom"
            client.cpu_limit_pct = 55
            client.ram_limit_mb = 1024
            client.max_threads = 2
            eff_custom = client.get_effective_limits()
            self.assertEqual(eff_custom["cpu_limit_pct"], 55)
            self.assertEqual(eff_custom["ram_limit_mb"], 1024)
            self.assertEqual(eff_custom["max_threads"], 2)

            with mock.patch.dict(
                os.environ,
                {
                    "PHOTOSTUDIO_WORKER_CPU_LIMIT": "40",
                    "PHOTOSTUDIO_WORKER_RAM_LIMIT_MB": "768",
                    "PHOTOSTUDIO_WORKER_THREADS": "1",
                },
            ):
                eff = client.get_effective_limits()
                self.assertEqual(eff["cpu_limit_pct"], 40)
                self.assertEqual(eff["ram_limit_mb"], 768)
                self.assertEqual(eff["max_threads"], 1)
                self.assertEqual(client.apply_thread_limits(), 1)
                self.assertEqual(os.environ.get("OMP_NUM_THREADS"), "1")

            # Atomic status snapshot & cross-process external status inspection + control IPC round-trip
            client._running = True
            client.connection_status = "Online"
            client.worker_state = "Connected-Idle"
            client.write_status_snapshot()
            raw_snap = json.loads(client.status_path.read_text(encoding="utf-8"))
            self.assertEqual(raw_snap["worker_state"], "Connected-Idle")
            self.assertEqual(raw_snap["intensity"], "custom")

            # Simulate another PID watching headless worker via read_external_status()
            watcher = w_mod.WorkerClient(config_dir=cfg_dir)
            with mock.patch.object(w_mod.os, "getpid", return_value=os.getpid() + 9999):
                ext = watcher.read_external_status(max_age_sec=15.0)
                self.assertIsNotNone(ext)
                self.assertEqual(ext["worker_state"], "Connected-Idle")  # type: ignore[index]

            watcher.send_control_command("pause")
            client._poll_control_ipc()
            self.assertTrue(client._paused)
            self.assertEqual(client.worker_state, "Paused")

            watcher.send_control_command("resume")
            client._poll_control_ipc()
            self.assertFalse(client._paused)
            self.assertEqual(client.worker_state, "Connected-Idle")

            watcher.send_control_command("set_profile", intensity="balanced")
            client._poll_control_ipc()
            self.assertEqual(client.intensity, "balanced")
            self.assertEqual(client.cfg["intensity"], "balanced")

    def test_lan_only_controller_bind_and_discovery_scoping(self) -> None:
        # Loopback, private LAN, Tailscale CGNAT, and wildcard interface binds are allowed
        self.assertEqual(self.ctrl.validate_controller_bind_host("127.0.0.1"), "127.0.0.1")
        self.assertEqual(self.ctrl.validate_controller_bind_host("localhost"), "127.0.0.1")
        self.assertEqual(self.ctrl.validate_controller_bind_host("::1"), "::1")
        self.assertEqual(self.ctrl.validate_controller_bind_host("192.168.1.50"), "192.168.1.50")
        self.assertEqual(self.ctrl.validate_controller_bind_host("10.0.0.10"), "10.0.0.10")
        self.assertEqual(self.ctrl.validate_controller_bind_host("100.64.0.12"), "100.64.0.12")
        self.assertEqual(self.ctrl.validate_controller_bind_host("0.0.0.0"), "0.0.0.0")

        # Public IPs are rejected unless explicitly allowed
        with self.assertRaises(ValueError):
            self.ctrl.validate_controller_bind_host("8.8.8.8")
        self.assertEqual(
            self.ctrl.validate_controller_bind_host("8.8.8.8", allow_public=True),
            "8.8.8.8",
        )
        with self.assertRaises(ValueError):
            self.ctrl.validate_controller_bind_host("not-an-ip")

        # Loopback controller must never open UDP 8766 discovery socket
        responder = self.ctrl._DiscoveryResponder(lambda: 8767, "deadbeef", bind_host="127.0.0.1")
        responder.start()
        self.assertIsNone(responder._sock)
        self.assertIsNone(responder._thread)

        # Remote IPC query must fail closed (return None) when pinned certificate is absent
        with mock.patch.object(self.ctrl, "_control_file_path") as mock_cf:
            cf = self.app_dir / "ctrl_state.json"
            cf.write_text(
                json.dumps({"pid": os.getpid(), "port": 8767, "control_token": "tok"}),
                encoding="utf-8",
            )
            mock_cf.return_value = cf
            missing_cert_res = self.ctrl._query_remote_controller("/api/v1/local/status")
            self.assertIsNone(missing_cert_res)

    def test_verified_backup_tamper_detection_rollback_and_migration(self) -> None:
        self._seed_media("DCIM/BackupTest/keep_me.jpg", b"KEEP_ME_CONTENT")
        with self.db.get_db() as conn:
            conn.execute("INSERT INTO people(name, color) VALUES('KeepPerson', '#C5F568')")

        backup_path = self.db.backup_db(self.db_path, label="unit_check")
        self.assertIsNotNone(backup_path)
        assert backup_path is not None
        meta_path = backup_path.with_suffix(backup_path.suffix + ".meta.json")
        self.assertTrue(backup_path.is_file())
        self.assertTrue(meta_path.is_file())

        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        self.assertEqual(meta["schema_version"], self.db.SCHEMA_VERSION)
        self.assertEqual(meta["row_counts"]["media"], 1)
        self.assertEqual(meta["row_counts"]["people"], 1)
        self.assertEqual(len(meta["sha256"]), 64)

        ok, reason = self.db.verify_backup(backup_path)
        self.assertTrue(ok, reason)

        # Simulate tampering with a copy of the backup and confirm verification rejects it
        tampered = backup_path.parent / "tampered_copy.db"
        tampered_meta = tampered.with_suffix(tampered.suffix + ".meta.json")
        shutil.copy2(backup_path, tampered)
        shutil.copy2(meta_path, tampered_meta)
        raw = bytearray(tampered.read_bytes())
        raw[-1] ^= 0xFF
        tampered.write_bytes(bytes(raw))
        bad_ok, bad_reason = self.db.verify_backup(tampered)
        self.assertFalse(bad_ok)
        self.assertIn("checksum", bad_reason.lower())
        with self.assertRaises(ValueError):
            self.db.restore_db_backup(tampered, target_db_path=self.db_path)

        # Mutate live DB, then restore from verified backup and confirm data recovery + pre_rollback snapshot
        with self.db.get_db() as conn:
            conn.execute("DELETE FROM media")
            conn.execute("DELETE FROM people")
        res = self.db.restore_db_backup(backup_path, target_db_path=self.db_path)
        self.assertTrue(res["ok"])
        self.assertTrue(res["verified"])
        self.assertIsNotNone(res["safety_backup"])
        self.assertTrue(Path(res["safety_backup"]).is_file())
        with self.db.get_db(readonly=True) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM people").fetchone()[0], 1)

        # Lower schema_version on a copy and verify init_db() preserves rows and creates pre-migration backup
        mig_db = self._root / "migration_old.db"
        shutil.copy2(self.db_path, mig_db)
        import sqlite3
        c = sqlite3.connect(str(mig_db))
        c.execute("UPDATE meta SET value='14' WHERE key='schema_version'")
        c.commit()
        c.close()

        before_backups = set(self.cfg.BACKUP_DIR.glob("*pre_v14_to_v*.db"))
        with mock.patch.dict(os.environ, {"PHOTOSTUDIO_TEST_DB": str(mig_db)}):
            self.db.init_db()
        after_backups = set(self.cfg.BACKUP_DIR.glob("*pre_v14_to_v*.db"))
        self.assertTrue(len(after_backups - before_backups) >= 1)
        c2 = sqlite3.connect(str(mig_db))
        try:
            ver_after = int(c2.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0])
            media_after = int(c2.execute("SELECT COUNT(*) FROM media").fetchone()[0])
            people_after = int(c2.execute("SELECT COUNT(*) FROM people").fetchone()[0])
        finally:
            c2.close()
        self.assertEqual(ver_after, self.db.SCHEMA_VERSION)
        self.assertEqual(media_after, 1)
        self.assertEqual(people_after, 1)


if __name__ == "__main__":
    unittest.main()

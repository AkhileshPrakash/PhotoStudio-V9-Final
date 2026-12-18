"""Phase 3 Desktop Remediation Tests: QA-007, QA-019, QA-020, QA-024."""
from __future__ import annotations

import importlib
from pathlib import Path

import pytest


def test_qa007_019_020_duplicates_scan_ignore_and_trash_persistence(tmp_path, monkeypatch):
    app_dir = tmp_path / "app_data"
    src_dir = tmp_path / "source_media"
    app_dir.mkdir(parents=True, exist_ok=True)
    src_dir.mkdir(parents=True, exist_ok=True)

    # Create two identical synthetic files and one distinct file
    (src_dir / "dup1.jpg").write_bytes(b"SAME_IMAGE_BYTES_1234567890")
    (src_dir / "dup2.jpg").write_bytes(b"SAME_IMAGE_BYTES_1234567890")
    (src_dir / "unique.jpg").write_bytes(b"UNIQUE_IMAGE_BYTES_0987654321")

    monkeypatch.setenv("PHOTOSTUDIO_DATA_DIR", str(app_dir))
    monkeypatch.setenv("PHOTOSTUDIO_DRIVE", str(src_dir))
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(app_dir / "photostudio_test.db"))
    monkeypatch.setenv("PHOTOSTUDIO_SAFE_PREVIEW_MODE", "1")

    import photostudio.core.config as cfg
    import photostudio.core.database as db
    import photostudio.services.desktop_bridge as bridge

    importlib.reload(cfg)
    importlib.reload(db)
    importlib.reload(bridge)
    cfg.set_functional_test_mode(False)
    db.init_db()

    with db.get_db() as conn:
        for p in ("dup1.jpg", "dup2.jpg", "unique.jpg"):
            conn.execute("INSERT INTO media(path, kind, hidden) VALUES(?, 'photo', 0)", (p,))

    # Mode A must refuse duplicate scan
    with pytest.raises(PermissionError):
        bridge.handle_desktop_duplicates_scan({})

    # Switch to Mode B and run scan
    bridge.set_operating_mode("functional_test")
    scan_res = bridge.handle_desktop_duplicates_scan({})
    assert scan_res["ok"] is True
    assert scan_res["groupsCount"] == 1
    grp = scan_res["duplicates"][0]
    assert set(grp["paths"]) == {"dup1.jpg", "dup2.jpg"}
    assert grp["ignored"] is False

    # QA-019: Ignore group persists in DB
    ign_res = bridge.handle_desktop_duplicates_ignore({"groupId": grp["groupId"]})
    assert ign_res["ignored"] is True
    snap = bridge.build_library_snapshot(limit=10, compact=True)
    assert snap["duplicates"][0]["ignored"] is True

    # QA-020: Trash duplicate persists in DB & restore works
    tr_res = bridge.handle_desktop_trash_move({"paths": ["dup2.jpg"]})
    assert tr_res["ok"] is True
    assert tr_res["count"] == 1
    with db.get_db(readonly=True) as conn:
        td = conn.execute("SELECT trash_date FROM media WHERE path = 'dup2.jpg'").fetchone()[0]
        tr_cnt = conn.execute("SELECT COUNT(*) FROM trash WHERE path = 'dup2.jpg'").fetchone()[0]
    assert td is not None
    assert tr_cnt == 1

    rst_res = bridge.handle_desktop_trash_restore({"paths": ["dup2.jpg"]})
    assert rst_res["ok"] is True
    with db.get_db(readonly=True) as conn:
        td2 = conn.execute("SELECT trash_date FROM media WHERE path = 'dup2.jpg'").fetchone()[0]
    assert td2 is None


def test_qa024_webkit_shell_uses_stable_port_and_persistent_storage():
    shell_src = (
        Path(__file__).resolve().parents[2]
        / "desktop-shell"
        / "ubuntu"
        / "photostudio_webkit_shell.py"
    ).read_text(encoding="utf-8")
    assert "18767" in shell_src
    assert "WebsiteDataManager" in shell_src
    assert "webkit_data" in shell_src

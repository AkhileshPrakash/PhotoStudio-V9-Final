"""Regression tests for Agent 2 CodeRabbit remediation fixes."""
from pathlib import Path
import numpy as np
from PIL import Image
import pytest

from photostudio.ai.smart_features import smart_crop_suggestion
from photostudio.services.bulk_operation_service import BulkOperationEngine
from photostudio.services.distributed_scheduler_service import get_device_runtime_state
from photostudio.services.review_and_scope_service import resolve_scan_scope_paths
from photostudio_worker.worker import check_system_requirements


def test_smart_crop_saliency_fallback_without_faces(tmp_path: Path):
    """Non-face crop uses image content saliency rather than blind center."""
    img_path = tmp_path / "saliency.png"
    arr = np.zeros((200, 400, 3), dtype=np.uint8)
    # Place high-contrast pattern on the far right
    arr[40:160, 300:380] = 255
    Image.fromarray(arr).save(img_path)

    left, top, right, bottom = smart_crop_suggestion(img_path, aspect_ratio=1.0, prefer_faces=False)
    assert (right - left) == 200
    assert (bottom - top) == 200
    # Crop should shift right toward the high-contrast region
    assert left > 100


def test_bulk_operation_rejects_unsupported_type():
    engine = BulkOperationEngine()
    with pytest.raises(ValueError, match="Unsupported bulk operation"):
        engine.submit("invalid_op_type", ["a.jpg"])


def test_distributed_disabled_worker_excluded():
    state = get_device_runtime_state({"device_id": "w1", "enabled": 0, "is_local": 0})
    assert state["eligible"] is False
    assert state["state"] == "Disabled"


def test_resolve_scan_scope_incomplete_returns_empty():
    assert resolve_scan_scope_paths({"scope_type": "folders", "targets": []}) == []
    assert resolve_scan_scope_paths({"scope_type": "albums", "targets": []}) == []


def test_worker_requirements_check_runs():
    req = check_system_requirements()
    assert "python" in req["components"]
    assert "overall" in req


def test_publish_exclusive_hardlink_and_fat32_fallback(tmp_path: Path, monkeypatch):
    """Verify _publish_exclusive works with hard links and when os.link raises EPERM (FAT32)."""
    import errno
    import os
    from photostudio.services.bulk_operation_service import _publish_exclusive, _collision_safe

    dest_dir = tmp_path / "dest"
    dest_dir.mkdir()
    existing = dest_dir / "photo.jpg"
    existing.write_bytes(b"existing-user-file")

    # 1. Hard-link supported
    tmp1 = tmp_path / ".tmp1"
    tmp1.write_bytes(b"new-copy-1")
    out1 = _publish_exclusive(tmp1, lambda: _collision_safe(dest_dir / "photo.jpg"))
    assert out1 != existing
    assert existing.read_bytes() == b"existing-user-file"
    assert out1.read_bytes() == b"new-copy-1"
    assert not tmp1.exists()

    # 2. Hard-link unsupported (FAT32 / exFAT -> EPERM)
    def fail_link(src, dst):
        raise OSError(errno.EPERM, "Operation not permitted")

    monkeypatch.setattr(os, "link", fail_link)
    tmp2 = tmp_path / ".tmp2"
    tmp2.write_bytes(b"new-copy-2")
    out2 = _publish_exclusive(tmp2, lambda: _collision_safe(dest_dir / "photo.jpg"))
    assert out2 != existing
    assert out2 != out1
    assert existing.read_bytes() == b"existing-user-file"
    assert out2.read_bytes() == b"new-copy-2"
    assert not tmp2.exists()


def test_apply_review_decision_real_db(tmp_path: Path, monkeypatch):
    """Integration test for Agent 1's apply_review_decision dependency using isolated DB."""
    db_file = tmp_path / "test_agent2.db"
    monkeypatch.setenv("PHOTOSTUDIO_TEST_DB", str(db_file))
    from photostudio.core.database import init_db, get_db
    init_db()
    with get_db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO media(path, kind, date, hidden) VALUES('photos/a.jpg', 'photo', '2026-01-01', 0)"
        )

    from photostudio.services.person_ai_service import apply_review_decision

    with pytest.raises(ValueError):
        apply_review_decision("", "a.jpg", True)

    res1 = apply_review_decision("Alice", "photos/a.jpg", True)
    assert res1["ok"] is True
    assert res1["status"] == "confirmed"
    assert res1["idempotent"] is False

    # Idempotent repeat
    res2 = apply_review_decision("Alice", "photos/a.jpg", True)
    assert res2["idempotent"] is True

    # Reject
    res3 = apply_review_decision("Alice", "photos/a.jpg", False)
    assert res3["status"] == "rejected"


def test_diagnostic_handles_invalid_port(tmp_path: Path, monkeypatch):
    """Verify run_diagnostic writes report even if saved port is invalid."""
    from photostudio_worker import diagnostic
    monkeypatch.setattr(
        diagnostic,
        "check_worker_credentials",
        lambda: {"controller_host": "127.0.0.1", "controller_port": "not_a_port"},
    )
    rep = diagnostic.run_diagnostic(out_dir=tmp_path)
    assert "credentials" in rep
    assert any(p.suffix == ".json" for p in tmp_path.iterdir())

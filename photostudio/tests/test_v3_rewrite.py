"""Comprehensive V3 Mandatory Regression Test Suite (uses isolated temp DB & copies)."""
import glob
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
from pathlib import Path

from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import QApplication


def get_rss_mb() -> float:
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return 0.0


def run_all_tests():
    app = QApplication.instance() or QApplication(sys.argv)

    # 1. Startup & rapid navigation test on real UI (read-only / non-destructive)
    t_start = time.time()
    from photostudio.ui.main_window import MainWindow
    from photostudio.ui.dialogs.viewer import MediaViewer

    exceptions = []
    orig_hook = sys.excepthook
    def catch_hook(exc_type, exc_val, exc_tb):
        exceptions.append((exc_type, exc_val))
        orig_hook(exc_type, exc_val, exc_tb)
    sys.excepthook = catch_hook

    import sqlite3, tempfile
    import photostudio.core.config as cfg
    import photostudio.core.database as db_mod
    _iso_tmp = Path(tempfile.mkdtemp(prefix="ps_v3_rewrite_"))
    _iso_db = _iso_tmp / "photostudio.db"
    if Path(cfg.DB_PATH).exists():
        with sqlite3.connect(cfg.DB_PATH) as sc, sqlite3.connect(_iso_db) as dc:
            sc.backup(dc)
    orig_env_db = os.environ.get("PHOTOSTUDIO_TEST_DB")
    os.environ["PHOTOSTUDIO_TEST_DB"] = str(_iso_db)
    db_mod.DB_PATH = _iso_db
    db_mod.init_db()

    win = MainWindow()
    win.show()
    app.processEvents()
    startup_sec = time.time() - t_start

    # Trigger initial load
    win._initial_load()
    for _ in range(15):
        app.processEvents()
        time.sleep(0.02)

    # Rapidly navigate all sidebar sections while thumbnails load
    sections = [
        "Home", "Photos", "Videos", "People", "Albums", "Folders",
        "AI Face", "Sorting", "Favourites", "Duplicates", "Trash",
        "Storage", "Private Album", "Settings", "Help", "Home",
    ]
    for sec in sections:
        win._navigate(sec)
        app.processEvents()
        time.sleep(0.01)

    assert len(exceptions) == 0, f"Unhandled exceptions during navigation: {exceptions}"
    sys.excepthook = orig_hook
    assert hasattr(win._sorting_view, "_lookup"), "SortingWorkspace missing _lookup"

    # 2. Verify distinct thumbnails & stale generation rejection
    from photostudio.core.thumbnail_service import ThumbnailService
    from photostudio.ui.widgets.gallery_model import GalleryModel
    model = win._model
    assert model.rowCount() > 500, f"Expected >500 items, got {model.rowCount()}"

    # Stale generation callback must be ignored
    old_gen = model.generation_id - 1
    dirty_before = set(model._dirty_indices)
    failed_before = set(model._failed)
    model.on_thumbnail_ready(1, "nonexistent.jpg", "", 512, old_gen)
    assert set(model._dirty_indices) == dirty_before, "Stale callback mutated _dirty_indices"
    assert set(model._failed) == failed_before, "Stale callback mutated _failed"

    # Verify two distinct files get distinct disk thumbnail keys
    r0 = model._rows[0]
    r1 = model._rows[1]
    from photostudio.core.thumbnail_service import thumb_disk_filename
    k0 = thumb_disk_filename(r0[9], r0[0], int(r0[3] or 0), int(r0[4] or 0), 512)
    k1 = thumb_disk_filename(r1[9], r1[0], int(r1[3] or 0), int(r1[4] or 0), 512)
    assert k0 != k1, "Distinct media items produced identical cache keys!"

    # 3. Scroll through 500+ media items & change columns repeatedly while loading
    t_scroll0 = time.time()
    sb = win._gallery_view.verticalScrollBar()
    for frac in (0.05, 0.1, 0.2, 0.35, 0.5, 0.15, 0.0):
        sb.setValue(int(sb.maximum() * frac))
        app.processEvents()
    scroll_ms = (time.time() - t_scroll0) * 1000.0

    prev_gen = win._model.generation_id
    for col_val in (2, 4, 6, 8, 12, 0):
        idx = win._cols_combo.findData(col_val)
        win._cols_combo.setCurrentIndex(idx)
        app.processEvents()
    assert win._model.generation_id == prev_gen, "Changing columns triggered full model reload!"
    win._toggle_display_mode()
    app.processEvents()
    win._toggle_display_mode()

    # 4. Full-resolution viewer test
    photo_rows = [r for r in model._rows[:50] if r[1] == "photo"]
    assert photo_rows, "No photo rows found for viewer test"
    viewer = MediaViewer(win, photo_rows[:5], 0)
    viewer.show()
    app.processEvents()
    assert viewer._image_label._pixmap is not None and not viewer._image_label._pixmap.isNull()
    viewer.close()

    rss_mb = get_rss_mb()

    # 5. Isolated temp DB + temp Face_Sorted test for AI Engine, Continuous Learning & Manual Sorting
    import photostudio.core.config as cfg
    import photostudio.core.database as db_mod
    import photostudio.core.media as media_mod
    import photostudio.services.person_ai_service as ai_svc

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        test_src = tmp / "m51"
        test_sorted = tmp / "Face_Sorted"
        test_ai = tmp / "AI_Face"
        test_db = tmp / "test.db"
        test_src.mkdir()
        test_sorted.mkdir()
        (test_ai / "embeddings").mkdir(parents=True)
        (test_ai / "review").mkdir(parents=True)
        (test_ai / "reports").mkdir(parents=True)

        # Copy real sample photos into temp library (or generate synthetic fixtures if external drive is absent)
        aishu_real = sorted(glob.glob("/run/media/akhilesh/AKHILESH/Face_Sorted/aishu/Photos/*.jpg"))[:10]
        janani_real = sorted(glob.glob("/run/media/akhilesh/AKHILESH/Face_Sorted/janani/Photos/*.jpg"))[:5]
        (test_sorted / "aishu" / "Photos").mkdir(parents=True)
        (test_sorted / "janani" / "Photos").mkdir(parents=True)
        if len(aishu_real) >= 6 and len(janani_real) >= 3:
            for i, p in enumerate(aishu_real[:4]):
                shutil.copy2(p, test_sorted / "aishu" / "Photos" / f"ref_{i}.jpg")
            for i, p in enumerate(aishu_real[4:]):
                shutil.copy2(p, test_src / f"cand_aishu_{i}.jpg")
            for i, p in enumerate(janani_real):
                shutil.copy2(p, test_src / f"cand_janani_{i}.jpg")
        else:
            from PIL import Image
            for i in range(4):
                Image.new("RGB", (64, 64), (120, 80, 60)).save(test_sorted / "aishu" / "Photos" / f"ref_{i}.jpg")
            for i in range(6):
                Image.new("RGB", (64, 64), (120, 80, 60)).save(test_src / f"cand_aishu_{i}.jpg")
            for i in range(5):
                Image.new("RGB", (64, 64), (60, 100, 140)).save(test_src / f"cand_janani_{i}.jpg")

        # Patch DB & paths to isolated temp directory
        orig_db_path = db_mod.DB_PATH
        orig_src_svc, orig_sorted_svc = ai_svc.SOURCE_DIR, ai_svc.FACE_SORTED_DIR
        orig_ai_dir, orig_emb_dir, orig_rev_dir = ai_svc.AI_FACE_DIR, ai_svc.AI_FACE_EMBEDDINGS_DIR, ai_svc.AI_FACE_REVIEW_DIR
        orig_media_src, orig_media_sorted = media_mod.SOURCE_DIR, media_mod.FACE_SORTED_DIR

        try:
            db_mod.DB_PATH = test_db
            ai_svc.SOURCE_DIR = test_src
            ai_svc.FACE_SORTED_DIR = test_sorted
            ai_svc.AI_FACE_DIR = test_ai
            ai_svc.AI_FACE_EMBEDDINGS_DIR = test_ai / "embeddings"
            ai_svc.AI_FACE_REVIEW_DIR = test_ai / "review"
            media_mod.SOURCE_DIR = test_src
            media_mod.FACE_SORTED_DIR = test_sorted

            db_mod.init_db()
            with db_mod.get_db() as conn:
                conn.execute("INSERT INTO people(name, color) VALUES('aishu', '#e11d48')")
                conn.execute("INSERT INTO people(name, color) VALUES('janani', '#dc2626')")
                for p in sorted(test_src.glob("*.jpg")):
                    st = p.stat()
                    conn.execute(
                        "INSERT INTO media(path, kind, date, stamp, size) VALUES(?, 'photo', '2026-11-28T10:00:00', ?, ?)",
                        (p.name, st.st_mtime_ns, st.st_size),
                    )

            ref_info = ai_svc.build_person_references("aishu")
            assert ref_info["usable_refs"] >= 1, f"Expected usable refs, got {ref_info}"

            # Scan library for aishu
            t_scan0 = time.time()
            scan_res = ai_svc.scan_library_for_person("aishu", mode="new")
            scan_sec = time.time() - t_scan0
            throughput = scan_res["scanned"] / max(0.01, scan_sec)

            # Verify no janani photo was auto-assigned to aishu
            with db_mod.get_db(readonly=True) as conn:
                assigned = [r[0] for r in conn.execute("SELECT path FROM person_media WHERE name='aishu'").fetchall()]
                for ap in assigned:
                    assert not ap.startswith("cand_janani_"), f"False auto-assign of negative sample: {ap}"

            # Test pause & cancel
            cancel_ev = threading.Event()
            cancel_ev.set()
            cancelled_res = ai_svc.scan_library_for_person("aishu", mode="all", cancel_check=cancel_ev.is_set)
            assert cancelled_res["cancelled"] is True

            # Test confirm updates ref_version & rejection is remembered
            ai_svc.reject_candidate("aishu", "cand_janani_0.jpg")
            with db_mod.get_db(readonly=True) as conn:
                rej = conn.execute("SELECT 1 FROM person_rejections WHERE person_name='aishu' AND path='cand_janani_0.jpg'").fetchone()
                assert rej is not None, "Rejection was not persisted!"

            ver_before = ref_info["ref_version"]
            new_ver = ai_svc.confirm_candidate("aishu", "cand_aishu_0.jpg", 0)
            assert new_ver > ver_before, "Confirming candidate did not increment ref_version!"

        finally:
            db_mod.DB_PATH = orig_db_path
            ai_svc.SOURCE_DIR, ai_svc.FACE_SORTED_DIR = orig_src_svc, orig_sorted_svc
            ai_svc.AI_FACE_DIR, ai_svc.AI_FACE_EMBEDDINGS_DIR, ai_svc.AI_FACE_REVIEW_DIR = orig_ai_dir, orig_emb_dir, orig_rev_dir
            media_mod.SOURCE_DIR, media_mod.FACE_SORTED_DIR = orig_media_src, orig_media_sorted

    win.close()
    print("=== V3 REGRESSION SUITE PASSED ===")
    print(f"Startup: {startup_sec:.2f}s | RAM: {rss_mb:.1f} MB | Scroll 500+: {scroll_ms:.1f} ms | AI Scan Throughput: {throughput:.1f} img/s")


if __name__ == "__main__":
    run_all_tests()

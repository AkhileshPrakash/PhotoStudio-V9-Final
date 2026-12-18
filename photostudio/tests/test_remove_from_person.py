"""Acceptance tests for 'Remove from person' (1, 10, 50, 100 items, safety, AI refs, Undo, context menu)."""
from __future__ import annotations

import glob
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QApplication

REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V3_2_VERIFICATION_REPORT"


def run_tests():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)

    import photostudio.core.database as db_mod
    import photostudio.core.media as media_mod
    import photostudio.services.person_ai_service as ai_svc
    from photostudio.ui.main_window import MainWindow

    # 1. Capture live context menu screenshot from real MainWindow (read-only!)
    win = MainWindow()
    win.show()
    for _ in range(10):
        app.processEvents()
        time.sleep(0.02)
    win._drilldown_person_gallery("janani")
    app.processEvents()
    assert win._model.rowCount() > 0, "Expected rows in janani gallery"
    idx0 = win._model.index(0)
    menu = win._build_context_menu(idx0)
    assert menu is not None
    actions = [a.text() for a in menu.actions() if a.text()]
    assert "Assign to person" in actions
    assert "Remove from janani" in actions, f"Missing 'Remove from janani' in {actions}"
    assert actions.index("Remove from janani") == actions.index("Assign to person") + 1
    menu.popup(win.mapToGlobal(win._gallery_view.pos()))
    app.processEvents()
    menu.grab().save(str(REPORT_DIR / "context_menu_remove_from_person.png"))
    menu.close()
    win.close()

    # 2. Isolated temp DB & files test for 1, 10, 50, 100 items
    real_sample = sorted(glob.glob("/run/media/akhilesh/AKHILESH/Face_Sorted/aishu/Photos/*.jpg"))[0]
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        test_src = tmp / "m51"
        test_sorted = tmp / "Face_Sorted"
        test_ai = tmp / "AI_Face"
        test_db = tmp / "remove_test.db"
        test_src.mkdir()
        (test_sorted / "aishu" / "Photos").mkdir(parents=True)
        (test_sorted / "aishu" / "Videos").mkdir(parents=True)
        (test_sorted / "janani" / "Photos").mkdir(parents=True)
        (test_ai / "embeddings").mkdir(parents=True)
        (test_ai / "review").mkdir(parents=True)
        (test_ai / "reports").mkdir(parents=True)
        (test_ai / "backups").mkdir(parents=True)

        orig_db = db_mod.DB_PATH
        orig_src_svc, orig_sorted_svc = ai_svc.SOURCE_DIR, ai_svc.FACE_SORTED_DIR
        orig_ai, orig_emb, orig_rev = ai_svc.AI_FACE_DIR, ai_svc.AI_FACE_EMBEDDINGS_DIR, ai_svc.AI_FACE_REVIEW_DIR
        orig_msrc, orig_msort = media_mod.SOURCE_DIR, media_mod.FACE_SORTED_DIR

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
            dummy_emb = (np.ones(128, dtype=np.float32) / np.sqrt(128)).tobytes()

            with db_mod.get_db() as conn:
                conn.execute("INSERT INTO people(name, color) VALUES('aishu', '#e11d48')")
                conn.execute("INSERT INTO people(name, color) VALUES('janani', '#dc2626')")
                a_id = db_mod.get_person_id(conn, "aishu")

                # Create 170 test photos + 1 missing-original test case
                for i in range(170):
                    p = test_src / f"item_{i:03d}.jpg"
                    shutil.copy2(real_sample, p)
                    st = p.stat()
                    conn.execute(
                        "INSERT INTO media(path, kind, date, stamp, size) VALUES(?, 'photo', '2026-11-29T10:00:00', ?, ?)",
                        (p.name, st.st_mtime_ns, st.st_size),
                    )
                    media_mod.copy_to_face_sorted(p, "aishu")
                    conn.execute("INSERT INTO person_media(path, name) VALUES(?, 'aishu')", (p.name,))
                    # Item 0..9 also assigned to janani (must remain intact!)
                    if i < 10:
                        media_mod.copy_to_face_sorted(p, "janani")
                        conn.execute("INSERT INTO person_media(path, name) VALUES(?, 'janani')", (p.name,))
                    # Global embedding + person_face_refs
                    conn.execute(
                        "INSERT INTO face_embeddings(media_id, path, face_idx, x, y, w, h, det_score, quality_ok, embedding) "
                        "VALUES(?, ?, 0, 10, 10, 80, 80, 0.95, 1, ?)",
                        (i + 1, p.name, dummy_emb),
                    )
                    conn.execute(
                        "INSERT INTO person_face_refs(person_id, person_name, source_path, face_idx, embedding, status, ref_version) "
                        "VALUES(?, 'aishu', ?, 0, ?, 'verified', 1)",
                        (a_id, str(p), dummy_emb),
                    )

                # Missing-original safety case
                conn.execute("INSERT INTO media(path, kind, date, stamp, size) VALUES('missing_orig.jpg', 'photo', '2026-11-29T10:00:00', 1, 100)")
                conn.execute("INSERT INTO person_media(path, name) VALUES('missing_orig.jpg', 'aishu')")
                preserved_file = test_sorted / "aishu" / "Photos" / "missing_orig.jpg"
                shutil.copy2(real_sample, preserved_file)

            # Test missing original preserves sorted copy
            r_miss = ai_svc.bulk_remove_person_assignments("aishu", ["missing_orig.jpg"])
            assert "missing_orig.jpg" in r_miss["preserved_missing_originals"]
            assert preserved_file.is_file(), "Sorted copy was deleted even though original was missing!"

            # Test removal of 1, 10, 50, 100 items
            timings = {}
            offset = 0
            for batch_sz in (1, 10, 50, 100):
                batch = [f"item_{k:03d}.jpg" for k in range(offset, offset + batch_sz)]
                offset += batch_sz
                mark_ai = (batch_sz == 10)  # mark batch of 10 as incorrect AI match
                t0 = time.perf_counter()
                res = ai_svc.bulk_remove_person_assignments("aishu", batch, mark_incorrect_ai=mark_ai)
                timings[f"remove_{batch_sz}_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                assert res["completed"] == batch_sz and res["failed"] == 0

                # Verify originals intact, sorted copies removed for aishu, janani intact, AI refs removed
                for rp in batch:
                    assert (test_src / rp).is_file(), f"Original deleted: {rp}"
                    assert not ai_svc._find_sorted_copies(test_src / rp, "aishu"), f"Sorted copy left behind: {rp}"
                if batch_sz == 1:
                    last_undo = res["undo_records"]

            with db_mod.get_db(readonly=True) as conn:
                # Janani's 10 items must all still be intact
                j_cnt = conn.execute("SELECT COUNT(*) FROM person_media WHERE name='janani'").fetchone()[0]
                assert j_cnt == 10, f"Janani assignments affected: {j_cnt}"
                # Global face_embeddings must still have 170 entries
                fe_cnt = conn.execute("SELECT COUNT(*) FROM face_embeddings").fetchone()[0]
                assert fe_cnt == 170, f"Global face_embeddings affected: {fe_cnt}"
                # Remaining aishu refs: 170 - (1+10+50+100) = 9
                ref_cnt = conn.execute("SELECT COUNT(*) FROM person_face_refs WHERE person_name='aishu'").fetchone()[0]
                assert ref_cnt == 9, f"Expected 9 remaining refs, got {ref_cnt}"
                # Rejections recorded for the batch of 10
                rej_cnt = conn.execute("SELECT COUNT(*) FROM person_rejections WHERE person_name='aishu'").fetchone()[0]
                assert rej_cnt == 10, f"Expected 10 rejections, got {rej_cnt}"

            # Test Undo restores assignment, sorted copy, and AI ref
            u_res = ai_svc.undo_remove_person_assignments(last_undo)
            assert u_res["restored"] == 1
            assert len(ai_svc._find_sorted_copies(test_src / "item_000.jpg", "aishu")) == 1
            with db_mod.get_db(readonly=True) as conn:
                assert conn.execute("SELECT 1 FROM person_media WHERE name='aishu' AND path='item_000.jpg'").fetchone() is not None
                assert conn.execute("SELECT COUNT(*) FROM person_face_refs WHERE person_name='aishu'").fetchone()[0] == 10

            print("=== REMOVE FROM PERSON TESTS PASSED ===")
            print(json.dumps(timings, indent=2))
        finally:
            db_mod.DB_PATH = orig_db
            ai_svc.SOURCE_DIR, ai_svc.FACE_SORTED_DIR = orig_src_svc, orig_sorted_svc
            ai_svc.AI_FACE_DIR, ai_svc.AI_FACE_EMBEDDINGS_DIR, ai_svc.AI_FACE_REVIEW_DIR = orig_ai, orig_emb, orig_rev
            media_mod.SOURCE_DIR, media_mod.FACE_SORTED_DIR = orig_msrc, orig_msort


if __name__ == "__main__":
    run_tests()

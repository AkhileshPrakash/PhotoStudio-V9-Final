"""V3.2 Incremental AI Face Learning, Video, Global Cache & Threshold Acceptance Suite."""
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


def run_suite():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)

    import photostudio.core.database as db_mod
    import photostudio.core.media as media_mod
    import photostudio.services.person_ai_service as ai_svc
    from photostudio.ai.face_engine import cosine_to_confidence, estimate_face_orientation
    from photostudio.ui.dialogs.person_scan_dialog import PersonAIScanDialog

    # 1. Threshold boundary & orientation checks
    assert cosine_to_confidence(0.30, 3, 5) < 0.70
    assert 0.70 <= cosine_to_confidence(0.363, 3, 5) < 0.90
    assert 0.70 <= cosine_to_confidence(0.49, 3, 5) < 0.90
    assert cosine_to_confidence(0.55, 3, 5) >= 0.90
    assert cosine_to_confidence(0.55, 1, 5) < 0.90  # single ref lacks consensus -> review
    assert cosine_to_confidence(0.55, 3, 5, competing_sim=0.52) < 0.90  # ambiguous -> review

    assert estimate_face_orientation([(100, 100), (200, 100), (150, 130), (120, 170), (180, 170)]) == "front"
    assert estimate_face_orientation([(100, 100), (200, 100), (185, 130), (120, 170), (180, 170)]) == "left"
    assert estimate_face_orientation([(100, 100), (200, 100), (115, 130), (120, 170), (180, 170)]) == "right"
    assert estimate_face_orientation([(100, 100), (200, 100), (220, 130), (120, 170), (180, 170)]) == "side"
    assert estimate_face_orientation([(100, 100), (200, 100), (150, 110), (120, 170), (180, 170)]) == "up"
    assert estimate_face_orientation([(100, 100), (200, 100), (150, 160), (120, 170), (180, 170)]) == "down"
    assert estimate_face_orientation([(100, 100), (200, 150), (150, 130), (120, 170), (180, 170)]) == "tilted"

    aishu_photos = sorted(glob.glob("/run/media/akhilesh/AKHILESH/Face_Sorted/aishu/Photos/*.jpg"))[:30]
    aishu_videos = sorted(glob.glob("/run/media/akhilesh/AKHILESH/Face_Sorted/aishu/Videos/*.mp4"))[:2]
    janani_photos = sorted(glob.glob("/run/media/akhilesh/AKHILESH/Face_Sorted/janani/Photos/*.jpg"))[:20]
    assert len(aishu_photos) >= 20 and len(janani_photos) >= 10

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        test_src = tmp / "m51"
        test_sorted = tmp / "Face_Sorted"
        test_ai = tmp / "AI_Face"
        test_db = tmp / "v32.db"
        test_src.mkdir()
        (test_sorted / "aishu" / "Photos").mkdir(parents=True)
        (test_sorted / "aishu" / "Videos").mkdir(parents=True)
        (test_sorted / "janani" / "Photos").mkdir(parents=True)
        (test_ai / "embeddings").mkdir(parents=True)
        (test_ai / "review").mkdir(parents=True)
        (test_ai / "reports").mkdir(parents=True)
        (test_ai / "backups").mkdir(parents=True)

        # 13 photos + up to 2 videos for aishu
        for i, p in enumerate(aishu_photos[:13]):
            shutil.copy2(p, test_sorted / "aishu" / "Photos" / f"ref_{i:02d}.jpg")
        for i, v in enumerate(aishu_videos):
            shutil.copy2(v, test_sorted / "aishu" / "Videos" / f"ref_vid_{i:02d}.mp4")
        for i, p in enumerate(janani_photos[:5]):
            shutil.copy2(p, test_sorted / "janani" / "Photos" / f"jref_{i:02d}.jpg")

        # 200 library photos (copies/links of real aishu + janani samples)
        for i in range(100):
            src_p = aishu_photos[13 + (i % (len(aishu_photos) - 13))]
            os.link(src_p, test_src / f"lib_pos_{i:03d}.jpg") if False else shutil.copy2(src_p, test_src / f"lib_pos_{i:03d}.jpg")
        for i in range(100):
            src_p = janani_photos[5 + (i % (len(janani_photos) - 5))]
            shutil.copy2(src_p, test_src / f"lib_neg_{i:03d}.jpg")

        orig_env_db = os.environ.get("PHOTOSTUDIO_TEST_DB")
        orig_db = db_mod.DB_PATH
        orig_src_svc, orig_sorted_svc = ai_svc.SOURCE_DIR, ai_svc.FACE_SORTED_DIR
        orig_ai, orig_emb, orig_rev = ai_svc.AI_FACE_DIR, ai_svc.AI_FACE_EMBEDDINGS_DIR, ai_svc.AI_FACE_REVIEW_DIR
        orig_msrc, orig_msort = media_mod.SOURCE_DIR, media_mod.FACE_SORTED_DIR

        try:
            os.environ["PHOTOSTUDIO_TEST_DB"] = str(test_db)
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
                        "INSERT INTO media(path, kind, date, stamp, size) VALUES(?, 'photo', '2026-11-29T10:00:00', ?, ?)",
                        (p.name, st.st_mtime_ns, st.st_size),
                    )

            # Build initial references (13 photos + 2 videos)
            ref1 = ai_svc.build_person_references("aishu")
            for amb in ref1["ambiguous_ref_photos"]:
                ai_svc.select_reference_faces("aishu", amb["source_path"], [amb["faces"][0]])
            ref_j = ai_svc.build_person_references("janani")
            for amb in ref_j["ambiguous_ref_photos"]:
                ai_svc.select_reference_faces("janani", amb["source_path"], [amb["faces"][0]])

            # First scan on 200 library files
            t_s1 = time.perf_counter()
            s1 = ai_svc.scan_library_for_person("aishu", mode="new")
            scan1_sec = round(time.perf_counter() - t_s1, 2)

            # Backup & restore test
            bak = ai_svc.backup_person_ai_profile("aishu")
            assert bak.is_file()
            rest_msg = ai_svc.restore_person_ai_profile(bak)
            assert "Restored" in rest_msg

            # Add 5 more photos directly to aishu's folder + 1,000 new library files
            for i in range(5):
                shutil.copy2(aishu_photos[13 + i], test_sorted / "aishu" / "Photos" / f"extra_ref_{i}.jpg")
            ref2 = ai_svc.build_person_references("aishu")
            assert ref2["unchanged_reprocessed"] == 0, f"Reprocessed unchanged refs: {ref2}"
            assert ref2["skipped_unchanged"] >= 10

            with db_mod.get_db() as conn:
                new_rows = []
                for i in range(1000):
                    p = test_src / f"new_1000_{i:04d}.jpg"
                    shutil.copy2(janani_photos[i % len(janani_photos)], p)
                    st = p.stat()
                    new_rows.append((p.name, st.st_mtime_ns, st.st_size))
                conn.executemany(
                    "INSERT INTO media(path, kind, date, stamp, size) VALUES(?, 'photo', '2026-11-29T11:00:00', ?, ?)",
                    new_rows,
                )

            # Second incremental scan (only 1,000 new files; 200 old files skipped or cached!)
            t_s2 = time.perf_counter()
            s2 = ai_svc.scan_library_for_person("aishu", mode="new")
            scan2_sec = round(time.perf_counter() - t_s2, 2)

            # Cross-person scan for janani on same library -> MUST reuse cached embeddings!
            t_sj = time.perf_counter()
            sj = ai_svc.scan_library_for_person("janani", mode="new")
            scan_j_sec = round(time.perf_counter() - t_sj, 2)
            assert sj["reused_cached"] > 0, f"Expected global cache reuse, got {sj}"

            # Open UI dashboard & capture screenshots
            dlg = PersonAIScanDialog("aishu")
            dlg.show()
            for _ in range(8):
                app.processEvents()
                time.sleep(0.01)
            dlg.grab().save(str(REPORT_DIR / "ai_dashboard_v3_2.png"))

            prof = ai_svc.get_person_ai_profile if hasattr(ai_svc, "get_person_ai_profile") else ai_svc.get_person_dashboard_stats("aishu")
            dlg.close()

            results = {
                "first_scan_200_sec": scan1_sec,
                "first_scan_auto_assigned": s1["auto_assigned"],
                "first_scan_pending_review": s1["pending_review"],
                "first_scan_newly_extracted": s1["newly_extracted"],
                "incremental_ref_unchanged_reprocessed": ref2["unchanged_reprocessed"],
                "incremental_ref_skipped_unchanged": ref2["skipped_unchanged"],
                "second_scan_1000_new_sec": scan2_sec,
                "second_scan_scanned": s2["scanned"],
                "janani_cross_person_sec": scan_j_sec,
                "janani_reused_cached_embeddings": sj["reused_cached"],
                "janani_newly_extracted": sj["newly_extracted"],
                "orientation_coverage": prof["orientation_coverage"],
            }
            (REPORT_DIR / "v3_2_metrics.json").write_text(json.dumps(results, indent=2))
            print("=== V3.2 INCREMENTAL AI SUITE PASSED ===")
            print(json.dumps(results, indent=2))

        finally:
            db_mod.DB_PATH = orig_db
            ai_svc.SOURCE_DIR, ai_svc.FACE_SORTED_DIR = orig_src_svc, orig_sorted_svc
            ai_svc.AI_FACE_DIR, ai_svc.AI_FACE_EMBEDDINGS_DIR, ai_svc.AI_FACE_REVIEW_DIR = orig_ai, orig_emb, orig_rev
            media_mod.SOURCE_DIR, media_mod.FACE_SORTED_DIR = orig_msrc, orig_msort


if __name__ == "__main__":
    run_suite()

"""Live GUI Stress Test for ReferenceFacePickerDialog & Virtualized PersonAIScanDialog."""
from __future__ import annotations

import glob
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from PySide6.QtCore import Qt, QTimer, QItemSelectionModel
from PySide6.QtWidgets import QApplication

ARTIFACT_SCRATCH = Path(
    "/home/akhilesh/.gemini/antigravity/brain/5a7b0783-703c-4c74-a939-a79cd463e5c7/scratch"
)


def rss_mb() -> float:
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return 0.0


def test_face_picker_and_screenshots(app: QApplication, tmp: Path):
    from photostudio.ui.dialogs.reference_face_picker import ReferenceFacePickerDialog

    ARTIFACT_SCRATCH.mkdir(parents=True, exist_ok=True)
    orig_img = tmp / "collage.jpg"
    im = Image.new("RGB", (800, 600), (32, 42, 64))
    draw = ImageDraw.Draw(im)
    draw.rectangle([40, 40, 760, 560], outline=(100, 140, 220), width=4)
    im.save(orig_img)

    # Create 30 crisp synthetic face crops
    crops = []
    for i in range(30):
        cp = tmp / f"crop_{i}.jpg"
        cim = Image.new("RGB", (140, 160), (45 + (i * 5) % 150, 70, 110 + (i * 7) % 120))
        d = ImageDraw.Draw(cim)
        d.ellipse([25, 25, 115, 135], fill=(220, 185, 155), outline=(255, 255, 255), width=2)
        d.text((52, 72), f"F{i+1}", fill=(20, 20, 30))
        cim.save(cp)
        crops.append({
            "face_idx": i,
            "crop_path": str(cp),
            "embedding": np.ones(128, dtype=np.float32) / np.sqrt(128),
        })

    for count in (1, 2, 6, 18, 30):
        dlg = ReferenceFacePickerDialog(
            "aishu",
            str(orig_img),
            crops[:count],
            preselected={0, 2} if count >= 3 else set(),
            photo_num=3,
            total_photos=12,
        )
        dlg.show()
        for _ in range(5):
            app.processEvents()
            time.sleep(0.01)

        # Verify card widths >= 150 and zero overlaps
        rects = [c.geometry() for c in dlg._cards]
        for r in rects:
            assert r.width() >= 150, f"Card width {r.width()} < 150"
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                assert not rects[i].intersects(rects[j]), f"Overlap between cards {i} and {j} at count={count}"

        # Test multi-selection toggle without closing dialog
        if count >= 6:
            dlg._cards[1].set_selected(True, emit_signal=True)
            dlg._cards[4].set_selected(True, emit_signal=True)
            app.processEvents()
            assert dlg.isVisible(), "Dialog closed unexpectedly on face toggle!"
            assert sum(1 for c in dlg._cards if c.is_selected()) >= 3

        if count in (6, 18, 30):
            shot_path = ARTIFACT_SCRATCH / f"face_picker_{count}_faces.png"
            dlg.grab().save(str(shot_path))
            print(f"Saved screenshot: {shot_path}")

        dlg.close()


def run_stress_tests():
    app = QApplication.instance() or QApplication(sys.argv)

    import photostudio.core.database as db_mod
    import photostudio.core.media as media_mod
    import photostudio.services.person_ai_service as ai_svc
    from photostudio.ui.dialogs.person_scan_dialog import PersonAIScanDialog

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        test_face_picker_and_screenshots(app, tmp)

        # Setup isolated stress environment: 1,050 refs + 2,000 pending candidates
        test_src = tmp / "m51"
        test_sorted = tmp / "Face_Sorted"
        test_ai = tmp / "AI_Face"
        test_db = tmp / "stress.db"
        test_src.mkdir()
        (test_sorted / "aishu" / "Photos").mkdir(parents=True)
        (test_ai / "embeddings").mkdir(parents=True)
        (test_ai / "review").mkdir(parents=True)
        (test_ai / "reports").mkdir(parents=True)

        # Create 1 real small sample image and clone/link it fast for 1,050 refs & 2,000 pending
        real_samples = sorted(glob.glob("/run/media/akhilesh/AKHILESH/Face_Sorted/aishu/Photos/*.jpg"))[:3]
        assert real_samples, "Need at least 1 real sample photo"
        base_img = tmp / "base_sample.jpg"
        with Image.open(real_samples[0]) as im:
            im.thumbnail((256, 256))
            im.save(base_img, "JPEG", quality=85)

        for i in range(1050):
            os.link(base_img, test_sorted / "aishu" / "Photos" / f"ref_{i:04d}.jpg")
        for i in range(2000):
            os.link(base_img, test_src / f"cand_{i:04d}.jpg")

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
            dummy_emb = (np.ones(128, dtype=np.float32) / np.sqrt(128)).tobytes()
            with db_mod.get_db() as conn:
                conn.execute("INSERT INTO people(name, color) VALUES('aishu', '#e11d48')")
                media_rows = [(f"cand_{i:04d}.jpg", "photo", "2026-11-28T10:00:00", 1000 + i, 5000) for i in range(2000)]
                conn.executemany(
                    "INSERT INTO media(path, kind, date, stamp, size) VALUES(?, ?, ?, ?, ?)",
                    media_rows,
                )
                emb_rows = [(i + 1, f"cand_{i:04d}.jpg", 0, 10, 10, 80, 80, 0.95, 1, dummy_emb, str(base_img)) for i in range(2000)]
                conn.executemany(
                    "INSERT INTO face_embeddings(media_id, path, face_idx, x, y, w, h, det_score, quality_ok, embedding, crop_path) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    emb_rows,
                )
                scan_rows = [
                    ("aishu", f"cand_{i:04d}.jpg", 1, "pending_review", 0.52 + (i % 27) * 0.01, 0, 10, 10, 80, 80, str(base_img))
                    for i in range(2000)
                ]
                conn.executemany(
                    "INSERT INTO person_scan_results(person_name, path, ref_version, match_status, confidence, face_idx, x, y, w, h, crop_path) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    scan_rows,
                )

            # Measure UI event-loop latency with a 16ms heartbeat timer
            latencies = []
            last_t = [time.perf_counter()]
            def on_tick():
                now = time.perf_counter()
                latencies.append((now - last_t[0]) * 1000.0)
                last_t[0] = now
            hb = QTimer()
            hb.setInterval(16)
            hb.timeout.connect(on_tick)
            hb.start()

            t_open0 = time.perf_counter()
            dlg = PersonAIScanDialog("aishu")
            dlg.show()
            for _ in range(10):
                app.processEvents()
                time.sleep(0.01)
            open_ms = (time.perf_counter() - t_open0) * 1000.0

            assert dlg._ref_model.rowCount() == 1050, f"Expected 1050 refs, got {dlg._ref_model.rowCount()}"
            assert dlg._cand_model.rowCount() == 100, f"Expected 100 page-1 candidates, got {dlg._cand_model.rowCount()}"
            assert dlg._stats["total_pending"] == 2000, f"Expected 2000 total pending, got {dlg._stats['total_pending']}"

            # Helper to run bulk op on N items and wait cleanly without blocking event loop
            def run_bulk(op_kind: str, n: int):
                sel_model = dlg._cand_view.selectionModel()
                sel_model.clearSelection()
                for r in range(min(n, dlg._cand_model.rowCount())):
                    sel_model.select(dlg._cand_model.index(r), QItemSelectionModel.SelectionFlag.Select)
                app.processEvents()
                t0 = time.perf_counter()
                if op_kind == "confirm":
                    dlg._bulk_confirm()
                elif op_kind == "reject":
                    dlg._bulk_reject()
                elif op_kind == "trash":
                    ai_svc.bulk_trash_candidates(
                        "aishu",
                        [it["path"] for it in dlg._selected_items()],
                    )
                    dlg._refresh_dashboard(reload_refs=False)
                    return (time.perf_counter() - t0) * 1000.0

                while dlg._op_in_progress:
                    app.processEvents()
                    time.sleep(0.01)
                return (time.perf_counter() - t0) * 1000.0

            # Test 1, 10, 50, 100 Confirmations (verifying auto-refill after 100!)
            for n in (1, 10, 50, 100):
                ms = run_bulk("confirm", n)
                print(f"Bulk confirm {n} items: {ms:.1f} ms | remaining pending: {dlg._stats['total_pending']} | shown: {dlg._cand_model.rowCount()}")
                assert dlg._cand_model.rowCount() == 100, "Page did not auto-refill to 100!"

            # Test 500 Rejections (page size 100 * 5 or direct service + UI refill)
            t500 = time.perf_counter()
            for _ in range(5):
                run_bulk("reject", 100)
            ms_500_rej = (time.perf_counter() - t500) * 1000.0
            print(f"Bulk reject 500 items (5x100): {ms_500_rej:.1f} ms | remaining pending: {dlg._stats['total_pending']}")
            assert dlg._stats["total_pending"] == 2000 - (1 + 10 + 50 + 100 + 500)

            # Test Trash (10 items)
            ms_trash = run_bulk("trash", 10)
            print(f"Bulk trash 10 items: {ms_trash:.1f} ms | remaining pending: {dlg._stats['total_pending']}")

            # Test confidence filter 70-79%
            idx70 = dlg._filter_combo.findData("70_79")
            dlg._filter_combo.setCurrentIndex(idx70)
            app.processEvents()
            for it in dlg._cand_model.all_items():
                assert 0.70 <= it["confidence"] < 0.80

            # Persistence check after closing & reopening dialog
            expected_pending = dlg._stats["total_pending"]
            dlg.close()
            dlg2 = PersonAIScanDialog("aishu")
            dlg2.show()
            app.processEvents()
            assert dlg2._stats["total_pending"] == expected_pending
            dlg2.close()
            hb.stop()

            max_lat = max(latencies) if latencies else 0.0
            avg_lat = sum(latencies) / len(latencies) if latencies else 0.0
            print(f"=== STRESS TEST PASSED ===")
            print(f"Dashboard Open (1050 refs, 2000 pending): {open_ms:.1f} ms | Peak RAM: {rss_mb():.1f} MB")
            print(f"UI Heartbeat Latency -> avg: {avg_lat:.1f} ms, max: {max_lat:.1f} ms")
        finally:
            db_mod.DB_PATH = orig_db
            ai_svc.SOURCE_DIR, ai_svc.FACE_SORTED_DIR = orig_src_svc, orig_sorted_svc
            ai_svc.AI_FACE_DIR, ai_svc.AI_FACE_EMBEDDINGS_DIR, ai_svc.AI_FACE_REVIEW_DIR = orig_ai, orig_emb, orig_rev
            media_mod.SOURCE_DIR, media_mod.FACE_SORTED_DIR = orig_msrc, orig_msort


if __name__ == "__main__":
    run_stress_tests()

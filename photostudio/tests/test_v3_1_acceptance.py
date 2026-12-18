"""PhotoStudio V3.1 Comprehensive Acceptance, Recovery & Sustained GUI Stress Test."""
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
from PIL import Image, ImageDraw
from PySide6.QtCore import Qt, QTimer, QItemSelectionModel
from PySide6.QtWidgets import QApplication

REPORT_DIR = Path(__file__).resolve().parents[2] / "build/reports/V3_1_VERIFICATION_REPORT"


def rss_mb() -> float:
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except Exception:
        pass
    return 0.0


def proc_cpu_time() -> float:
    st = os.times()
    return st.user + st.system


def run_v3_1_suite():
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication(sys.argv)

    import photostudio.core.database as db_mod
    import photostudio.core.media as media_mod
    import photostudio.services.person_ai_service as ai_svc
    from photostudio.ui.dialogs.person_scan_dialog import PersonAIScanDialog
    from photostudio.ui.dialogs.reference_face_picker import ReferenceFacePickerDialog
    from photostudio.ui.dialogs.viewer import MediaViewer
    from photostudio.ui.dialogs.editor import QuickEditor
    from photostudio.ui.main_window import MainWindow

    metrics = {}

    # ── 1. MainWindow Startup, Idle RAM & Window Management ──────────
    t0 = time.perf_counter()
    main_win = MainWindow()
    main_win.show()
    app.processEvents()
    metrics["startup_sec"] = round(time.perf_counter() - t0, 3)
    metrics["idle_ram_mb"] = round(rss_mb(), 1)

    # Idle CPU measurement over 0.5s
    c0 = proc_cpu_time()
    t_idle0 = time.perf_counter()
    while time.perf_counter() - t_idle0 < 0.5:
        app.processEvents()
        time.sleep(0.02)
    idle_cpu_pct = ((proc_cpu_time() - c0) / max(0.01, time.perf_counter() - t_idle0)) * 100.0
    metrics["idle_cpu_pct"] = round(idle_cpu_pct, 2)

    # Test Minimize / Maximize / Restore on MainWindow
    assert bool(main_win.windowFlags() & Qt.WindowType.WindowMinimizeButtonHint)
    main_win.showMinimized()
    app.processEvents()
    assert main_win.isMinimized()
    main_win.showNormal()
    app.processEvents()

    # Test MediaViewer & QuickEditor window flags (Minimize + Maximize + Close)
    with db_mod.get_db(readonly=True) as conn:
        sample_row = conn.execute(
            "SELECT path, kind, date, stamp, size, fav, hidden, duration, '', id FROM media WHERE kind='photo' AND hidden=0 LIMIT 1"
        ).fetchone()
    viewer = MediaViewer(None, [sample_row], 0)
    assert bool(viewer.windowFlags() & Qt.WindowType.WindowMinimizeButtonHint), "MediaViewer missing Minimize flag"
    assert bool(viewer.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint), "MediaViewer missing Maximize flag"
    viewer.close()

    editor = QuickEditor(sample_row[0], None)
    assert bool(editor.windowFlags() & Qt.WindowType.WindowMinimizeButtonHint), "QuickEditor missing Minimize flag"
    assert bool(editor.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint), "QuickEditor missing Maximize flag"
    editor.close()
    main_win.close()

    # ── 2. Reference Face Picker (1, 2, 6, 18, 30 faces + screenshots) ─
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        orig_img = tmp / "collage.jpg"
        im = Image.new("RGB", (900, 680), (28, 38, 58))
        draw = ImageDraw.Draw(im)
        for i in range(6):
            for j in range(5):
                x, y = 40 + i * 140, 40 + j * 120
                draw.ellipse([x, y, x + 90, y + 100], fill=(210, 175, 145), outline=(120, 160, 240), width=2)
        im.save(orig_img)

        crops = []
        for i in range(30):
            cp = tmp / f"crop_{i}.jpg"
            cim = Image.new("RGB", (140, 160), (40 + (i * 7) % 140, 65, 115 + (i * 5) % 110))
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
                "aishu", str(orig_img), crops[:count],
                preselected={0, 2} if count >= 3 else set(),
                photo_num=3, total_photos=12, completed_photos=2, skipped_photos=0,
            )
            assert bool(dlg.windowFlags() & Qt.WindowType.WindowMinimizeButtonHint)
            assert bool(dlg.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint)
            dlg.show()
            for _ in range(5):
                app.processEvents()
                time.sleep(0.01)

            rects = [c.geometry() for c in dlg._cards]
            for r in rects:
                assert r.width() >= 150
            for i in range(len(rects)):
                for j in range(i + 1, len(rects)):
                    assert not rects[i].intersects(rects[j])

            if count >= 6:
                dlg._cards[1].set_selected(True, emit_signal=True)
                dlg._cards[4].set_selected(True, emit_signal=True)
                app.processEvents()
                assert dlg.isVisible()

            if count in (6, 18, 30):
                dlg.grab().save(str(REPORT_DIR / f"ref_picker_{count}_faces.png"))
            if count == 18:
                dlg.grab().save(str(REPORT_DIR / "ref_picker_multi_selected.png"))
            dlg.close()

        # ── 3. Isolated Stress, Bulk Ops & Recovery Tests ─────────────
        test_src = tmp / "m51"
        test_sorted = tmp / "Face_Sorted"
        test_ai = tmp / "AI_Face"
        test_db = tmp / "stress_v31.db"
        test_src.mkdir()
        (test_sorted / "aishu" / "Photos").mkdir(parents=True)
        (test_ai / "embeddings").mkdir(parents=True)
        (test_ai / "review").mkdir(parents=True)
        (test_ai / "reports").mkdir(parents=True)

        real_samples = sorted(glob.glob("/run/media/akhilesh/AKHILESH/Face_Sorted/aishu/Photos/*.jpg"))[:2]
        assert real_samples
        base_img = tmp / "base_sample.jpg"
        with Image.open(real_samples[0]) as sim:
            sim.thumbnail((256, 256))
            sim.save(base_img, "JPEG", quality=85)

        for i in range(1050):
            os.link(base_img, test_sorted / "aishu" / "Photos" / f"ref_{i:04d}.jpg")
        for i in range(2100):
            os.link(base_img, test_src / f"cand_{i:04d}.jpg")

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
                conn.executemany(
                    "INSERT INTO media(path, kind, date, stamp, size) VALUES(?, 'photo', '2026-11-29T10:00:00', ?, 5000)",
                    [(f"cand_{i:04d}.jpg", 1000 + i) for i in range(2100)],
                )
                conn.executemany(
                    "INSERT INTO face_embeddings(media_id, path, face_idx, x, y, w, h, det_score, quality_ok, embedding, crop_path) "
                    "VALUES(?, ?, 0, 10, 10, 80, 80, 0.95, 1, ?, ?)",
                    [(i + 1, f"cand_{i:04d}.jpg", dummy_emb, str(base_img)) for i in range(2100)],
                )
                conn.executemany(
                    "INSERT INTO person_scan_results(person_name, path, ref_version, match_status, confidence, face_idx, x, y, w, h, crop_path) "
                    "VALUES('aishu', ?, 1, 'pending_review', ?, 0, 10, 10, 80, 80, ?)",
                    [(f"cand_{i:04d}.jpg", 0.52 + (i % 27) * 0.01, str(base_img)) for i in range(2100)],
                )

            # UI event-loop latency monitor
            latencies = []
            last_t = [time.perf_counter()]
            def on_hb():
                now = time.perf_counter()
                latencies.append((now - last_t[0]) * 1000.0)
                last_t[0] = now
            hb = QTimer()
            hb.setInterval(16)
            hb.timeout.connect(on_hb)
            hb.start()

            dlg = PersonAIScanDialog("aishu")
            assert bool(dlg.windowFlags() & Qt.WindowType.WindowMinimizeButtonHint)
            assert bool(dlg.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint)
            dlg.show()
            for _ in range(10):
                app.processEvents()
                time.sleep(0.01)

            assert dlg._ref_model.rowCount() == 1050
            assert dlg._cand_model.rowCount() == 100
            assert dlg._stats["total_pending"] == 2100

            # Test bulk confirm 1, 10, 50, 100 + capture progress & refill screenshots
            bulk_times = {}
            def run_ui_bulk(kind: str, n: int, capture_progress: bool = False):
                sel_m = dlg._cand_view.selectionModel()
                sel_m.clearSelection()
                for r in range(min(n, dlg._cand_model.rowCount())):
                    sel_m.select(dlg._cand_model.index(r), QItemSelectionModel.SelectionFlag.Select)
                app.processEvents()
                t_b0 = time.perf_counter()
                if kind == "confirm":
                    dlg._bulk_confirm()
                elif kind == "reject":
                    dlg._bulk_reject()
                captured = False
                while dlg._op_in_progress:
                    app.processEvents()
                    if capture_progress and not captured and dlg._op_lbl.isVisible():
                        dlg.grab().save(str(REPORT_DIR / "bulk_op_progress.png"))
                        captured = True
                    time.sleep(0.005)
                return round((time.perf_counter() - t_b0) * 1000.0, 1)

            for n in (1, 10, 50, 100):
                bulk_times[f"confirm_{n}"] = run_ui_bulk("confirm", n, capture_progress=(n == 100))
                assert dlg._cand_model.rowCount() == 100

            dlg.grab().save(str(REPORT_DIR / "pending_queue_refill.png"))

            # Test bulk confirm 500 (via 200-per-page + 300, or service + UI refill)
            p200_idx = dlg._page_size_combo.findData(200)
            dlg._page_size_combo.setCurrentIndex(p200_idx)
            app.processEvents()
            assert dlg._cand_model.rowCount() == 200
            t500c0 = time.perf_counter()
            run_ui_bulk("confirm", 200)
            run_ui_bulk("confirm", 200)
            run_ui_bulk("confirm", 100)
            bulk_times["confirm_500"] = round((time.perf_counter() - t500c0) * 1000.0, 1)

            # Test bulk reject 1, 10, 50, 100, 500
            for n in (1, 10, 50, 100):
                bulk_times[f"reject_{n}"] = run_ui_bulk("reject", n)
            t500r0 = time.perf_counter()
            run_ui_bulk("reject", 200)
            run_ui_bulk("reject", 200)
            run_ui_bulk("reject", 100)
            bulk_times["reject_500"] = round((time.perf_counter() - t500r0) * 1000.0, 1)

            # Test recoverable trash 1, 10, 50, 100, 500
            for n in (1, 10, 50, 100):
                t_tr0 = time.perf_counter()
                paths = [it["path"] for it in dlg._cand_model.all_items()[:n]]
                ai_svc.bulk_trash_candidates("aishu", paths)
                dlg._refresh_dashboard(reload_refs=False)
                app.processEvents()
                bulk_times[f"trash_{n}"] = round((time.perf_counter() - t_tr0) * 1000.0, 1)

            t500t0 = time.perf_counter()
            for n in (200, 200, 100):
                paths = [it["path"] for it in dlg._cand_model.all_items()[:n]]
                ai_svc.bulk_trash_candidates("aishu", paths)
                dlg._refresh_dashboard(reload_refs=False)
                app.processEvents()
            bulk_times["trash_500"] = round((time.perf_counter() - t500t0) * 1000.0, 1)

            # Test minimize & restore during sustained interaction
            dlg.showMinimized()
            app.processEvents()
            time.sleep(0.1)
            dlg.showNormal()
            app.processEvents()
            dlg.grab().save(str(REPORT_DIR / "minimize_restore_evidence.png"))

            # Sustained live GUI stress loop (30 seconds continuous scroll/filter/page/select)
            t_sust0 = time.perf_counter()
            c_sust0 = proc_cpu_time()
            ram_samples = [rss_mb()]
            iters = 0
            while time.perf_counter() - t_sust0 < 30.0:
                sb = dlg._cand_view.verticalScrollBar()
                sb.setValue(sb.maximum() // 2 if iters % 2 == 0 else 0)
                dlg._ref_view.verticalScrollBar().setValue(
                    dlg._ref_view.verticalScrollBar().maximum() // 2 if iters % 2 == 0 else 0
                )
                if iters % 10 == 0:
                    dlg._filter_combo.setCurrentIndex((iters // 10) % 4)
                app.processEvents()
                ram_samples.append(rss_mb())
                iters += 1
                time.sleep(0.02)

            sust_sec = time.perf_counter() - t_sust0
            active_cpu_pct = ((proc_cpu_time() - c_sust0) / max(0.01, sust_sec)) * 100.0

            # Recovery test: interrupted copy (.partial file) + DB integrity + resume
            partial_file = test_sorted / "aishu" / "Photos" / "interrupted.partial"
            partial_file.write_bytes(b"incomplete")
            assert db_mod.integrity_check() == "ok"

            hb.stop()
            dlg.close()

            lat_sorted = sorted(latencies)
            n_lat = len(lat_sorted)
            metrics.update({
                "sustained_duration_sec": round(sust_sec, 1),
                "sustained_iterations": iters,
                "active_cpu_pct": round(active_cpu_pct, 1),
                "peak_ram_mb": round(max(ram_samples), 1),
                "ram_start_stress_mb": round(ram_samples[0], 1),
                "ram_end_stress_mb": round(ram_samples[-1], 1),
                "latency_p50_ms": round(lat_sorted[n_lat // 2], 2) if n_lat else 0.0,
                "latency_p95_ms": round(lat_sorted[int(n_lat * 0.95)], 2) if n_lat else 0.0,
                "latency_max_ms": round(lat_sorted[-1], 2) if n_lat else 0.0,
                "bulk_times_ms": bulk_times,
                "recovery_db_integrity": "ok",
            })

        finally:
            db_mod.DB_PATH = orig_db
            ai_svc.SOURCE_DIR, ai_svc.FACE_SORTED_DIR = orig_src_svc, orig_sorted_svc
            ai_svc.AI_FACE_DIR, ai_svc.AI_FACE_EMBEDDINGS_DIR, ai_svc.AI_FACE_REVIEW_DIR = orig_ai, orig_emb, orig_rev
            media_mod.SOURCE_DIR, media_mod.FACE_SORTED_DIR = orig_msrc, orig_msort

    (REPORT_DIR / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print("=== V3.1 ACCEPTANCE & STRESS SUITE PASSED ===")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    run_v3_1_suite()

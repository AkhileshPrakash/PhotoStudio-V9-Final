"""AI Face processing service: scanning, crop extraction, assignments, and reporting."""
from __future__ import annotations

import csv
import datetime
import hashlib
import time
from pathlib import Path
from typing import Callable, Optional, List, Dict, Any

from PIL import Image, ImageOps

from ..core.config import (
    SOURCE_DIR, FACE_SORTED_DIR, AI_WORKSPACE_DIR,
    AI_FACE_CROPS_DIR, AI_FACE_REPORTS_DIR, is_drive_mounted,
)
from ..core.database import get_db
from ..core.media import copy_to_face_sorted, file_digest
from ..ai.face_detection import get_detector


def ensure_workspace():
    """Ensure AI Face workspace directories exist on external drive."""
    if is_drive_mounted():
        AI_WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
        AI_FACE_CROPS_DIR.mkdir(parents=True, exist_ok=True)
        AI_FACE_REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def extract_face_crop(src_path: Path, box: tuple, crop_id: int, pad: float = 0.25) -> Optional[Path]:
    """Extract a cropped face image and save to AI_Face_Workspace/crops/<crop_id>.jpg."""
    ensure_workspace()
    dest = AI_FACE_CROPS_DIR / f'face_{crop_id}.jpg'
    if dest.is_file():
        return dest

    try:
        x, y, w, h = box
        with Image.open(src_path) as im:
            im = ImageOps.exif_transpose(im)
            iw, ih = im.size

            # Add gentle padding around face
            pad_w = int(w * pad)
            pad_h = int(h * pad)
            x1 = max(0, x - pad_w)
            y1 = max(0, y - pad_h)
            x2 = min(iw, x + w + pad_w)
            y2 = min(ih, y + h + pad_h)

            crop = im.crop((x1, y1, x2, y2))
            crop.thumbnail((240, 240), Image.Resampling.LANCZOS)
            crop.convert('RGB').save(dest, 'JPEG', quality=88)
            return dest
    except Exception:
        return None


def get_ai_face_stats() -> Dict[str, int]:
    """Query live statistics for the AI Face dashboard."""
    with get_db(readonly=True) as conn:
        total_eligible = conn.execute("SELECT count(*) FROM media WHERE kind='photo' AND hidden=0").fetchone()[0]
        scanned = conn.execute("SELECT count(*) FROM media WHERE kind='photo' AND hidden=0 AND faces IS NOT NULL").fetchone()[0]
        unscanned = total_eligible - scanned

        total_faces = conn.execute("SELECT count(*) FROM face_regions").fetchone()[0]
        pending_review = conn.execute("SELECT count(*) FROM face_regions WHERE review_status='pending' AND quality_status='ok'").fetchone()[0]
        unclear_faces = conn.execute("SELECT count(*) FROM face_regions WHERE review_status='pending' AND quality_status='unclear'").fetchone()[0]
        confirmed_assignments = conn.execute("SELECT count(*) FROM face_regions WHERE review_status='confirmed'").fetchone()[0]

        # Completed photos: photos where all detected faces are resolved or confirmed
        completed_photos = conn.execute("""
            SELECT count(DISTINCT m.path) FROM media m
            JOIN face_regions f ON m.path = f.path
            WHERE f.review_status = 'confirmed'
              AND NOT EXISTS (
                  SELECT 1 FROM face_regions f2
                  WHERE f2.path = m.path AND f2.review_status = 'pending'
              )
        """).fetchone()[0]

        no_face_photos = conn.execute("SELECT count(*) FROM media WHERE kind='photo' AND hidden=0 AND faces=0").fetchone()[0]

    return {
        'total_eligible': total_eligible,
        'scanned': scanned,
        'unscanned': unscanned,
        'total_faces': total_faces,
        'pending_review': pending_review,
        'unclear_faces': unclear_faces,
        'confirmed_assignments': confirmed_assignments,
        'completed_photos': completed_photos,
        'no_face_photos': no_face_photos,
        'failed_files': 0,
    }


def scan_ai_face_batch(
    paths: List[str],
    progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    pause_check: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Execute offline AI face detection on a batch of photo paths."""
    ensure_workspace()
    detector = get_detector()

    t_start = time.time()
    scanned_count = 0
    faces_detected_count = 0
    no_face_count = 0
    failed_count = 0
    failed_reasons: List[str] = []

    for idx, rel_path in enumerate(paths):
        if cancel_check and cancel_check():
            break

        while pause_check and pause_check():
            time.sleep(0.2)
            if cancel_check and cancel_check():
                break
        if cancel_check and cancel_check():
            break

        full_path = SOURCE_DIR / rel_path
        if not full_path.is_file():
            failed_count += 1
            failed_reasons.append(f"Missing file: {rel_path}")
            continue

        try:
            faces = detector.detect_faces(full_path)
            num_faces = len(faces)
            faces_detected_count += num_faces
            if num_faces == 0:
                no_face_count += 1

            pending_crops = []
            with get_db() as conn:
                conn.execute("UPDATE media SET faces=? WHERE path=?", (num_faces, rel_path))
                conn.execute(
                    "DELETE FROM face_regions WHERE path=? AND review_status IN ('pending', 'skipped')",
                    (rel_path,),
                )
                # Insert regions
                for f in faces:
                    conf = f.get('confidence', 0.5)
                    # Filter out tiny/unclear faces
                    quality = 'unclear' if (f['w'] < 40 or f['h'] < 40 or conf < 0.60) else 'ok'
                    cursor = conn.execute("""
                        INSERT INTO face_regions(path, x, y, w, h, confidence, quality_status, review_status)
                        VALUES(?, ?, ?, ?, ?, ?, ?, 'pending')
                    """, (rel_path, f['x'], f['y'], f['w'], f['h'], conf, quality))
                    region_id = cursor.lastrowid
                    pending_crops.append(((f['x'], f['y'], f['w'], f['h']), region_id))

            # Generate face crops only after DB transaction commits
            for bbox, region_id in pending_crops:
                extract_face_crop(full_path, bbox, region_id)

            scanned_count += 1

        except Exception as e:
            failed_count += 1
            failed_reasons.append(f"{rel_path}: {e}")

        # Progress reporting
        elapsed = time.time() - t_start
        speed = (scanned_count / elapsed) if elapsed > 0 else 0
        rem_items = len(paths) - (idx + 1)
        eta_sec = (rem_items / speed) if speed > 0 else 0

        if progress_callback:
            progress_callback({
                'current': idx + 1,
                'total': len(paths),
                'scanned': scanned_count,
                'faces': faces_detected_count,
                'speed': speed,
                'eta_sec': eta_sec,
                'pct': int(((idx + 1) / len(paths)) * 100),
            })

    total_time = time.time() - t_start

    # Save summary report
    report_data = {
        'timestamp': datetime.datetime.now().isoformat(),
        'files_scanned': scanned_count,
        'faces_detected': faces_detected_count,
        'no_face_files': no_face_count,
        'failed_files': failed_count,
        'failed_reasons': failed_reasons[:20],
        'total_time_sec': round(total_time, 2),
    }
    _save_report(report_data)
    return report_data


def confirm_face_assignment(region_id: int, person_name: str) -> bool:
    """Confirm a detected face and assign photo to person album."""
    with get_db() as conn:
        row = conn.execute("SELECT path FROM face_regions WHERE id=?", (region_id,)).fetchone()
        if not row:
            return False
        rel_path = row[0]

        # 1. Copy to Face_Sorted/<Person>/Photos/ and update DB atomically with cleanup
        src_path = SOURCE_DIR / rel_path
        copied_dest = None
        try:
            copied_dest = copy_to_face_sorted(src_path, person_name)

            # 2. Add to person_media
            conn.execute("INSERT OR IGNORE INTO people(name) VALUES(?)", (person_name,))
            conn.execute("INSERT OR IGNORE INTO person_media(path, name) VALUES(?, ?)", (rel_path, person_name))

            # 3. Update region review status
            conn.execute("UPDATE face_regions SET review_status='confirmed', person_name=? WHERE id=?", (person_name, region_id))
        except Exception:
            if copied_dest and Path(copied_dest).is_file():
                try:
                    Path(copied_dest).unlink()
                except OSError:
                    pass
            raise

    return True


def reject_face_assignment(region_id: int):
    """Mark a face detection as rejected (false positive or ignored)."""
    with get_db() as conn:
        conn.execute("UPDATE face_regions SET review_status='rejected' WHERE id=?", (region_id,))


def skip_face_assignment(region_id: int):
    """Skip face detection for later review."""
    with get_db() as conn:
        conn.execute("UPDATE face_regions SET review_status='skipped' WHERE id=?", (region_id,))


def _save_report(report: Dict[str, Any]):
    """Persist scan completion report to AI_Face_Workspace/reports/."""
    ensure_workspace()
    ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    csv_file = AI_FACE_REPORTS_DIR / f'scan_report_{ts}.csv'
    try:
        with open(csv_file, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Metric', 'Value'])
            for k, v in report.items():
                if k != 'failed_reasons':
                    writer.writerow([k, v])
                else:
                    writer.writerow([k, '; '.join(v)])
    except Exception:
        pass

"""Storage overview and cleanup tools."""
import shutil
from pathlib import Path
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QProgressBar, QGroupBox, QMessageBox, QGridLayout
)

from ...core.config import (
    DRIVE_ROOT, APP_DIR, THUMB_DIR, CACHE_DIR,
    EDITED_DIR, is_drive_mounted,
)
from ...core.database import get_db


class StorageView(QWidget):
    """Visual storage consumption monitor and safe cache cleanup view."""

    status_message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # Drive Capacity Card
        drive_box = QGroupBox("External Drive Capacity")
        dl = QVBoxLayout(drive_box)
        self.drive_status = QLabel("Checking drive…")
        self.drive_status.setStyleSheet("font-size: 15px; font-weight: bold;")
        dl.addWidget(self.drive_status)

        self.drive_bar = QProgressBar()
        self.drive_bar.setFixedHeight(12)
        self.drive_bar.setStyleSheet("""
            QProgressBar { background: #1e2230; border-radius: 6px; }
            QProgressBar::chunk { background: #4a5aa8; border-radius: 6px; }
        """)
        dl.addWidget(self.drive_bar)
        layout.addWidget(drive_box)

        # Breakdown Statistics
        stats_box = QGroupBox("Library & Application Usage")
        sl = QGridLayout(stats_box)
        sl.setHorizontalSpacing(24)
        sl.setVerticalSpacing(12)

        self.lbl_photos = QLabel("Photos: --")
        self.lbl_videos = QLabel("Videos: --")
        self.lbl_orig_size = QLabel("Original Media: --")
        self.lbl_cache_size = QLabel("Thumbnail Cache: --")
        self.lbl_edited_size = QLabel("Edited Copies: --")
        self.lbl_trash_size = QLabel("Trash Items: --")

        for lbl in (self.lbl_photos, self.lbl_videos, self.lbl_orig_size,
                    self.lbl_cache_size, self.lbl_edited_size, self.lbl_trash_size):
            lbl.setStyleSheet("font-size: 13px; color: #b0b8d0;")

        sl.addWidget(self.lbl_photos, 0, 0)
        sl.addWidget(self.lbl_videos, 0, 1)
        sl.addWidget(self.lbl_orig_size, 1, 0)
        sl.addWidget(self.lbl_cache_size, 1, 1)
        sl.addWidget(self.lbl_edited_size, 2, 0)
        sl.addWidget(self.lbl_trash_size, 2, 1)
        layout.addWidget(stats_box)

        # Cleanup actions
        actions_box = QGroupBox("Safe Storage Optimization")
        al = QHBoxLayout(actions_box)

        clean_cache_btn = QPushButton("🧹 Clear Thumbnail Cache")
        clean_cache_btn.setToolTip("Deletes generated thumbnails. Original photos are NEVER deleted.")
        clean_cache_btn.clicked.connect(self._clear_cache)
        al.addWidget(clean_cache_btn)

        clean_temp_btn = QPushButton("🗑 Purge Temp Files")
        clean_temp_btn.clicked.connect(self._clear_temp)
        al.addWidget(clean_temp_btn)

        al.addStretch()
        layout.addWidget(actions_box)

        layout.addStretch()
        self.refresh()

    def refresh(self):
        """Recalculate storage metrics."""
        if not is_drive_mounted():
            self.drive_status.setText("External drive is disconnected.")
            self.drive_bar.setValue(0)
            return

        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                usage = shutil.disk_usage(DRIVE_ROOT)
                with get_db(readonly=True) as conn:
                    photos = conn.execute("SELECT COUNT(*) FROM media WHERE kind='photo' AND hidden=0").fetchone()[0]
                    videos = conn.execute("SELECT COUNT(*) FROM media WHERE kind='video' AND hidden=0").fetchone()[0]
                    total_size = conn.execute("SELECT COALESCE(SUM(size), 0) FROM media WHERE hidden=0").fetchone()[0]
                    trash_count = conn.execute("SELECT COUNT(*) FROM media WHERE hidden=1").fetchone()[0]
                QTimer.singleShot(0, lambda: self._apply_storage_stats(usage, photos, videos, total_size, trash_count))
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_storage_stats(self, usage, photos, videos, total_size, trash_count):
        try:
            free_gb = usage.free / (1 << 30)
            total_gb = usage.total / (1 << 30)
            used_gb = usage.used / (1 << 30)
            pct = int((usage.used / usage.total) * 100)

            self.drive_status.setText(
                f"{DRIVE_ROOT.name} — {used_gb:.1f} GB used of {total_gb:.1f} GB ({free_gb:.1f} GB available)"
            )
            self.drive_bar.setValue(pct)

            thumb_bytes = sum(f.stat().st_size for f in THUMB_DIR.iterdir() if f.is_file()) if THUMB_DIR.exists() else 0
            edited_bytes = sum(f.stat().st_size for f in EDITED_DIR.iterdir() if f.is_file()) if EDITED_DIR.exists() else 0

            self.lbl_photos.setText(f"Photos: {photos:,}")
            self.lbl_videos.setText(f"Videos: {videos:,}")
            self.lbl_orig_size.setText(f"Media Total: {total_size / (1 << 30):.2f} GB")
            self.lbl_cache_size.setText(f"Thumbnail Cache: {thumb_bytes / (1 << 20):.1f} MB")
            self.lbl_edited_size.setText(f"Edited Copies: {edited_bytes / (1 << 20):.1f} MB")
            self.lbl_trash_size.setText(f"Trash Items: {trash_count:,}")

        except Exception as e:
            self.drive_status.setText(f"Storage calculation error: {e}")

    def _clear_cache(self):
        reply = QMessageBox.question(
            self, "Clear Cache",
            "Are you sure you want to delete generated thumbnail cache?\n"
            "Thumbnails will be re-generated on demand. Original media is completely untouched.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            deleted = 0
            if THUMB_DIR.exists():
                for f in THUMB_DIR.iterdir():
                    if f.is_file():
                        try:
                            f.unlink()
                            deleted += 1
                        except OSError:
                            pass
            self.status_message.emit(f"Deleted {deleted} cached thumbnails.")
            self.refresh()

    def _clear_temp(self):
        deleted = 0
        if CACHE_DIR.exists():
            for f in CACHE_DIR.iterdir():
                if f.is_file() and (f.suffix in ('.partial', '.tmp') or f.name.endswith('.tmp.jpg')):
                    try:
                        f.unlink()
                        deleted += 1
                    except OSError:
                        pass
        self.status_message.emit(f"Removed {deleted} temporary partial files.")
        self.refresh()

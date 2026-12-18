"""Multi-select, responsive Reference Face Selection Dialog with full-resolution preview and crop zoom."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from PIL import Image, ImageOps
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)


class CropZoomDialog(QDialog):
    """Zoomed high-resolution preview of an individual face crop."""

    def __init__(self, crop_path: str, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(440, 460)
        self.setStyleSheet("background: #0e1118; color: #e2e8f0;")
        layout = QVBoxLayout(self)
        lbl = QLabel("Loading...")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(lbl, 1)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignRight)

        if crop_path:
            import threading
            from PySide6.QtCore import QTimer
            from PySide6.QtGui import QImage

            def _worker():
                qimg = QImage(crop_path)
                if not qimg.isNull():
                    qimg = qimg.scaled(
                        400, 400,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                QTimer.singleShot(0, lambda: self._on_crop_loaded(lbl, qimg))

            threading.Thread(target=_worker, daemon=True).start()
        else:
            lbl.setText("Crop unavailable")

    def _on_crop_loaded(self, lbl: QLabel, qimg):
        if not qimg.isNull():
            lbl.setPixmap(QPixmap.fromImage(qimg))
        else:
            lbl.setText("Crop unavailable")


class SelectableFaceCard(QFrame):
    """Toggleable face crop card (min 156px wide, aspect-ratio preserving, green border + checkmark)."""

    toggled = Signal(int, bool)  # face_idx, is_selected
    zoom_requested = Signal(str, str)  # crop_path, label

    CARD_WIDTH = 160
    CARD_HEIGHT = 205

    def __init__(self, face: Dict[str, Any], selected: bool = False, parent=None):
        super().__init__(parent)
        self.face = face
        self.face_idx = int(face["face_idx"])
        self._selected = selected
        self.setFixedSize(self.CARD_WIDTH, self.CARD_HEIGHT)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        top = QHBoxLayout()
        self._badge = QLabel("✓ Selected" if selected else f"Face #{self.face_idx + 1}")
        self._badge.setStyleSheet("font-size: 11px; font-weight: bold;")
        top.addWidget(self._badge)
        top.addStretch()

        zoom_btn = QPushButton("🔍")
        zoom_btn.setToolTip("Zoom into this face crop")
        zoom_btn.setFixedSize(24, 22)
        zoom_btn.setStyleSheet("padding: 0px; font-size: 11px;")
        zoom_btn.clicked.connect(self._on_zoom)
        top.addWidget(zoom_btn)
        layout.addLayout(top)

        self._img_lbl = QLabel()
        self._img_lbl.setFixedSize(146, 140)
        self._img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._img_lbl.setStyleSheet("background: #0d1017; border-radius: 6px;")
        cp = face.get("crop_path")
        if cp and Path(cp).is_file():
            pix = QPixmap(cp).scaled(
                144, 138,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._img_lbl.setPixmap(pix)
        else:
            self._img_lbl.setText("No preview")
        layout.addWidget(self._img_lbl)

        self._hint = QLabel("Click to select")
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint.setStyleSheet("font-size: 10px; color: #94a3b8;")
        layout.addWidget(self._hint)

        self._apply_style()

    def is_selected(self) -> bool:
        return self._selected

    def set_selected(self, val: bool, emit_signal: bool = False):
        if self._selected == val:
            return
        self._selected = val
        self._apply_style()
        if emit_signal:
            self.toggled.emit(self.face_idx, self._selected)

    def _apply_style(self):
        if self._selected:
            self.setStyleSheet(
                "SelectableFaceCard { background: #142a1e; border: 3px solid #22c55e; border-radius: 10px; }"
            )
            self._badge.setText(f"✓ Face #{self.face_idx + 1}")
            self._badge.setStyleSheet("font-size: 11px; font-weight: bold; color: #4ade80;")
            self._hint.setText("Selected")
            self._hint.setStyleSheet("font-size: 10px; font-weight: bold; color: #4ade80;")
        else:
            self.setStyleSheet(
                "SelectableFaceCard { background: #181c26; border: 1px solid #2b3348; border-radius: 10px; }"
                "SelectableFaceCard:hover { border: 2px solid #6c82ff; }"
            )
            self._badge.setText(f"Face #{self.face_idx + 1}")
            self._badge.setStyleSheet("font-size: 11px; font-weight: bold; color: #cbd5e1;")
            self._hint.setText("Click to select")
            self._hint.setStyleSheet("font-size: 10px; color: #94a3b8;")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setFocus()
            self.set_selected(not self._selected, emit_signal=True)
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.set_selected(not self._selected, emit_signal=True)
            event.accept()
            return
        super().keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):
        self._on_zoom()
        super().mouseDoubleClickEvent(event)

    def _on_zoom(self):
        cp = self.face.get("crop_path") or ""
        self.zoom_requested.emit(cp, f"Face #{self.face_idx + 1}")


class ZoomableOrigPreview(QScrollArea):
    """Scrollable, zoomable, pannable original photo preview."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet("background: #0d1017; border: none;")
        self._lbl = QLabel("Loading original photo…")
        self._lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWidget(self._lbl)
        self._pixmap: Optional[QPixmap] = None
        self._zoom = 1.0
        self._pan_start = None

    def set_pixmap(self, pix: QPixmap):
        self._pixmap = pix
        self._fit()

    def set_text(self, txt: str):
        self._lbl.setText(txt)

    def _fit(self):
        if not self._pixmap or self._pixmap.isNull():
            return
        vw = max(100, self.viewport().width() - 8)
        vh = max(100, self.viewport().height() - 8)
        self._zoom = min(vw / max(1, self._pixmap.width()), vh / max(1, self._pixmap.height()), 1.0)
        self._render()

    def _render(self):
        if not self._pixmap or self._pixmap.isNull():
            return
        tw = max(16, int(self._pixmap.width() * self._zoom))
        th = max(16, int(self._pixmap.height() * self._zoom))
        self._lbl.setPixmap(
            self._pixmap.scaled(tw, th, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        )

    def wheelEvent(self, event):
        if not self._pixmap:
            return
        factor = 1.15 if event.angleDelta().y() > 0 else (1 / 1.15)
        self._zoom = max(0.1, min(5.0, self._zoom * factor))
        self._render()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pan_start = event.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._pan_start is not None:
            delta = event.pos() - self._pan_start
            self._pan_start = event.pos()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._pan_start = None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseReleaseEvent(event)


class ReferenceFacePickerDialog(QDialog):
    """Responsive, multi-select face reference dialog with full-res zoom/pan preview."""

    def __init__(
        self,
        person_name: str,
        source_path: str,
        faces: List[Dict[str, Any]],
        preselected: Optional[Set[int]] = None,
        photo_num: int = 1,
        total_photos: int = 1,
        completed_photos: int = 0,
        skipped_photos: int = 0,
        parent=None,
    ):
        super().__init__(parent)
        self.person_name = person_name
        self.source_path = source_path
        self.faces = faces
        self.selected_faces: List[Dict[str, Any]] = []
        self._preselected = set(preselected or ())
        self._cards: List[SelectableFaceCard] = []

        self.setWindowTitle(
            f"Select Reference Faces for {person_name} — {Path(source_path).name}"
        )
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(1140, 760)
        self.setMinimumSize(760, 520)

        self._setup_ui(photo_num, total_photos, completed_photos, skipped_photos)
        self._load_original_preview()
        self._relayout_cards()
        self._update_selected_count()

    def _setup_ui(self, photo_num: int, total_photos: int, completed_photos: int, skipped_photos: int):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        remaining_photos = max(0, total_photos - photo_num)
        hdr = QHBoxLayout()
        title = QLabel(
            f"Reference Photo {photo_num} of {total_photos}:  {Path(self.source_path).name}  "
            f"(Completed: {completed_photos}, Remaining: {remaining_photos}, Skipped: {skipped_photos})"
        )
        title.setStyleSheet("font-size: 14px; font-weight: bold; color: #f1f5f9;")
        hdr.addWidget(title)
        hdr.addStretch()

        self._count_lbl = QLabel("Selected: 0")
        self._count_lbl.setStyleSheet(
            "font-size: 13px; font-weight: bold; color: #4ade80; "
            "background: #142a1e; border: 1px solid #22c55e; border-radius: 6px; padding: 4px 10px;"
        )
        hdr.addWidget(self._count_lbl)
        root.addLayout(hdr)

        sub = QLabel(
            f"Detected {len(self.faces)} faces. Click cards to toggle selection for {self.person_name} "
            "(multiple faces allowed). Scroll wheel to zoom original photo; click 🔍 to zoom face crop."
        )
        sub.setStyleSheet("color: #94a3b8; font-size: 12px;")
        root.addWidget(sub)

        # Main splitter: Original photo (left) | Scrollable face grid (right)
        splitter = QSplitter(Qt.Orientation.Horizontal)

        orig_frame = QFrame()
        orig_frame.setStyleSheet("background: #10131c; border: 1px solid #242b3d; border-radius: 8px;")
        ol = QVBoxLayout(orig_frame)
        ol.setContentsMargins(8, 8, 8, 8)
        ol_hdr = QLabel("Original Photo (Scroll to Zoom, Drag to Pan)")
        ol_hdr.setStyleSheet("font-size: 12px; font-weight: bold; color: #cbd5e1;")
        ol.addWidget(ol_hdr)

        self._orig_view = ZoomableOrigPreview()
        self._orig_view.setMinimumSize(280, 320)
        ol.addWidget(self._orig_view, 1)
        splitter.addWidget(orig_frame)

        # Scrollable responsive grid
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("QScrollArea { border: 1px solid #242b3d; border-radius: 8px; background: #10131c; }")
        self._grid_container = QWidget()
        self._grid = QGridLayout(self._grid_container)
        self._grid.setContentsMargins(10, 10, 10, 10)
        self._grid.setSpacing(10)
        self._grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._scroll.setWidget(self._grid_container)
        splitter.addWidget(self._scroll)

        splitter.setSizes([380, 740])
        root.addWidget(splitter, 1)

        for f in self.faces:
            is_sel = int(f["face_idx"]) in self._preselected
            card = SelectableFaceCard(f, selected=is_sel)
            card.toggled.connect(lambda _idx, _val: self._update_selected_count())
            card.zoom_requested.connect(self._open_zoom)
            self._cards.append(card)

        # Fixed bottom action bar
        bar = QHBoxLayout()
        sel_all_btn = QPushButton("Select All")
        sel_all_btn.clicked.connect(self._select_all)
        bar.addWidget(sel_all_btn)

        clr_btn = QPushButton("Clear Selection")
        clr_btn.clicked.connect(self._clear_selection)
        bar.addWidget(clr_btn)

        bar.addStretch()

        skip_btn = QPushButton("Skip Photo")
        skip_btn.clicked.connect(self._skip_photo)
        bar.addWidget(skip_btn)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        bar.addWidget(cancel_btn)

        self._confirm_btn = QPushButton("✓ Confirm Selected")
        self._confirm_btn.setObjectName("success")
        self._confirm_btn.clicked.connect(self._confirm_selected)
        bar.addWidget(self._confirm_btn)

        root.addLayout(bar)

    def _load_original_preview(self):
        p = Path(self.source_path)
        if not p.is_file():
            self._orig_view.set_text("Original file not found")
            return
        try:
            with Image.open(p) as im:
                im = ImageOps.exif_transpose(im).convert("RGB")
                im.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                data = im.tobytes()
                qimg = QImage(data, im.width, im.height, im.width * 3, QImage.Format.Format_RGB888)
                self._orig_view.set_pixmap(QPixmap.fromImage(qimg.copy()))
        except Exception:
            self._orig_view.set_text("Unable to preview original")

    def _relayout_cards(self):
        avail_w = max(320, self._scroll.viewport().width() - 24)
        step = SelectableFaceCard.CARD_WIDTH + 10
        cols = max(1, min(6, avail_w // step))
        for i, card in enumerate(self._cards):
            r, c = divmod(i, cols)
            self._grid.addWidget(card, r, c)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(0, self._relayout_cards)

    def _update_selected_count(self):
        cnt = sum(1 for c in self._cards if c.is_selected())
        self._count_lbl.setText(f"Selected: {cnt}")
        self._confirm_btn.setText(f"✓ Confirm Selected ({cnt})")
        self._confirm_btn.setEnabled(cnt > 0)

    def _select_all(self):
        for c in self._cards:
            c.set_selected(True, emit_signal=False)
        self._update_selected_count()

    def _clear_selection(self):
        for c in self._cards:
            c.set_selected(False, emit_signal=False)
        self._update_selected_count()

    def _open_zoom(self, crop_path: str, label: str):
        dlg = CropZoomDialog(crop_path, f"{self.person_name} — {label}", self)
        dlg.exec()

    def _skip_photo(self):
        self.selected_faces = []
        self.done(2)  # custom code 2 = Skip

    def _confirm_selected(self):
        self.selected_faces = [c.face for c in self._cards if c.is_selected()]
        self.accept()

"""Full-screen media viewer with photo zoom/pan, video playback, auto-hiding controls, filmstrip, and rotation."""
import os
import subprocess
from pathlib import Path
from typing import Optional, List

from PySide6.QtCore import Qt, QSize, QUrl, QTimer, Signal, QPoint
from PySide6.QtGui import (
    QPixmap, QImage, QKeySequence, QShortcut, QWheelEvent,
    QPainter, QTransform, QAction, QIcon, QColor, QFont
)
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QWidget, QScrollArea, QSlider, QSizePolicy, QSplitter,
    QApplication, QToolBar, QStackedWidget, QFrame, QMessageBox,
)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget

from PIL import Image, ImageOps

from ...core.config import SOURCE_DIR


class ZoomableImageLabel(QLabel):
    """Image label supporting zoom via scroll wheel, pan via drag, and rotation."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._pixmap: Optional[QPixmap] = None
        self._zoom = 1.0
        self._rotation = 0
        self._pan_start = None
        self._offset_x = 0
        self._offset_y = 0
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def set_image(self, pixmap: QPixmap):
        self._pixmap = pixmap
        self._zoom = 1.0
        self._rotation = 0
        self._offset_x = 0
        self._offset_y = 0
        self._fit_to_view()

    def _fit_to_view(self):
        if not self._pixmap or self._pixmap.isNull():
            return
        avail = self.size()
        pw, ph = self._pixmap.width(), self._pixmap.height()
        if self._rotation in (90, 270):
            pw, ph = ph, pw
        if pw <= 0 or ph <= 0:
            return
        scale_w = avail.width() / pw
        scale_h = avail.height() / ph
        self._zoom = min(scale_w, scale_h, 1.0)
        self._offset_x = 0
        self._offset_y = 0
        self._render()

    def _render(self):
        if not self._pixmap or self._pixmap.isNull():
            return

        transform = QTransform()
        if self._rotation:
            transform.rotate(self._rotation)

        rotated = self._pixmap.transformed(transform, Qt.TransformationMode.SmoothTransformation)
        max_dim = 4096
        if self.parent():
            vp = self.parent().size()
            max_dim = max(4096, min(8192, max(vp.width(), vp.height()) * 4))
        target_w = min(int(rotated.width() * self._zoom), max_dim)
        target_h = min(int(rotated.height() * self._zoom), max_dim)
        target_size = QSize(target_w, target_h)

        if target_size.width() > 0 and target_size.height() > 0:
            scaled = rotated.scaled(
                target_size,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation
            )
            self.setPixmap(scaled)

    def rotate_cw(self):
        self._rotation = (self._rotation + 90) % 360
        self._fit_to_view()

    def wheelEvent(self, event: QWheelEvent):
        if not self._pixmap:
            return
        delta = event.angleDelta().y()
        factor = 1.15 if delta > 0 else 1 / 1.15
        new_zoom = self._zoom * factor
        self._zoom = max(0.05, min(10.0, new_zoom))
        self._render()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._pan_start = event.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseReleaseEvent(self, event):
        self._pan_start = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mouseMoveEvent(self, event):
        if self._pan_start:
            delta = self._pan_start - event.pos()
            parent = self.parent()
            while parent is not None and not hasattr(parent, 'horizontalScrollBar'):
                parent = parent.parent()
            if parent is not None:
                parent.horizontalScrollBar().setValue(parent.horizontalScrollBar().value() + delta.x())
                parent.verticalScrollBar().setValue(parent.verticalScrollBar().value() + delta.y())
            self._pan_start = event.pos()
        super().mouseMoveEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._pixmap:
            self._fit_to_view()

    def zoom_in(self):
        self._zoom = min(10.0, self._zoom * 1.25)
        self._render()

    def zoom_out(self):
        self._zoom = max(0.05, self._zoom / 1.25)
        self._render()

    def zoom_fit(self):
        self._fit_to_view()

    def zoom_actual(self):
        self._zoom = 1.0
        self._offset_x = 0
        self._offset_y = 0
        self._render()


class MediaViewer(QDialog):
    """Full-screen photo and video viewer with auto-hiding controls and filmstrip."""

    edit_requested = Signal(tuple)
    photocraft_requested = Signal(tuple)
    favourite_toggled = Signal(tuple)

    def __init__(self, parent, rows: List[tuple], current_index: int = 0):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.resize(1200, 800)
        self.setMinimumSize(600, 400)
        self.setStyleSheet("background: #0a0c10; color: #e0e3ec;")

        self._rows = rows
        self._current_idx = max(0, min(len(rows) - 1, current_index)) if rows else 0
        self._player: Optional[QMediaPlayer] = None
        self._audio: Optional[QAudioOutput] = None
        self._slideshow_timer: Optional[QTimer] = None
        self._controls_visible = True

        self._setup_ui()
        self._setup_shortcuts()
        self._show_current()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # ── Top Toolbar ──
        self._toolbar = QWidget()
        self._toolbar.setFixedHeight(50)
        self._toolbar.setStyleSheet('background: rgba(16, 19, 26, 0.96); border-bottom: 1px solid #1e2230;')
        tl = QHBoxLayout(self._toolbar)
        tl.setContentsMargins(14, 4, 14, 4)

        self._title_label = QLabel()
        self._title_label.setStyleSheet('font-size: 14px; font-weight: 600; color: #f0f3fa;')
        tl.addWidget(self._title_label)
        tl.addStretch()

        # Action Buttons
        btn_data = [
            ('◀', self._prev, 'Previous (Left Arrow)'),
            ('▶', self._next, 'Next (Right Arrow)'),
            ('↻', self._rotate_image, 'Rotate 90° (R)'),
            ('⊕', lambda: self._image_label.zoom_in(), 'Zoom in (+)'),
            ('⊖', lambda: self._image_label.zoom_out(), 'Zoom out (-)'),
            ('⊡', lambda: self._image_label.zoom_fit(), 'Fit to window (0)'),
            ('1:1', lambda: self._image_label.zoom_actual(), 'Actual size (1)'),
            ('♥', self._toggle_fav, 'Toggle favourite (F)'),
            ('▶⏐', self._toggle_slideshow, 'Slideshow (S)'),
            ('📂', self._open_folder, 'Open original folder'),
            ('✏', self._edit, 'Quick edit'),
            ('🎨', self._photocraft, 'Edit in PhotoCraft'),
            ('✕', self.close, 'Close (Esc)'),
        ]

        for text, fn, tooltip in btn_data:
            btn = QPushButton(text)
            btn.setToolTip(tooltip)
            btn.setFixedSize(36, 36)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                'QPushButton { font-size: 14px; border-radius: 18px; '
                'background: rgba(40, 46, 64, 0.85); color: #e0e4f2; }'
                'QPushButton:hover { background: rgba(65, 75, 110, 0.95); color: #ffffff; }'
            )
            btn.clicked.connect(fn)
            tl.addWidget(btn)

        layout.addWidget(self._toolbar)

        # ── Central Display Stack (Photo / Video) ──
        self._stack = QStackedWidget()
        layout.addWidget(self._stack, 1)

        # Photo view
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setStyleSheet('background: #0a0c10; border: none;')
        self._image_label = ZoomableImageLabel()
        self._image_label.setStyleSheet('background: #0a0c10;')
        self._scroll.setWidget(self._image_label)
        self._stack.addWidget(self._scroll)

        # Video view
        self._video_container = QWidget()
        vl = QVBoxLayout(self._video_container)
        vl.setContentsMargins(0, 0, 0, 0)
        self._video_widget = QVideoWidget()
        self._video_widget.setStyleSheet('background: #000000;')
        vl.addWidget(self._video_widget, 1)

        # Video controls
        self._video_controls = QWidget()
        self._video_controls.setFixedHeight(50)
        self._video_controls.setStyleSheet('background: rgba(16, 19, 26, 0.96); border-top: 1px solid #1e2230;')
        vcl = QHBoxLayout(self._video_controls)
        vcl.setContentsMargins(14, 4, 14, 4)

        self._play_btn = QPushButton('▶')
        self._play_btn.setFixedSize(36, 36)
        self._play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._play_btn.clicked.connect(self._toggle_play)
        vcl.addWidget(self._play_btn)

        self._seek_slider = QSlider(Qt.Orientation.Horizontal)
        self._seek_slider.sliderMoved.connect(self._seek)
        vcl.addWidget(self._seek_slider, 1)

        self._time_label = QLabel('0:00 / 0:00')
        self._time_label.setStyleSheet('font-size: 12px; color: #9ba3c0;')
        vcl.addWidget(self._time_label)

        self._vol_slider = QSlider(Qt.Orientation.Horizontal)
        self._vol_slider.setRange(0, 100)
        self._vol_slider.setValue(70)
        self._vol_slider.setFixedWidth(80)
        self._vol_slider.valueChanged.connect(self._set_volume)
        vcl.addWidget(QLabel('🔊'))
        vcl.addWidget(self._vol_slider)

        vl.addWidget(self._video_controls)
        self._stack.addWidget(self._video_container)

        # ── Bottom Thumbnail Filmstrip ──
        self._filmstrip_container = QWidget()
        self._filmstrip_container.setFixedHeight(72)
        self._filmstrip_container.setStyleSheet('background: rgba(16, 19, 26, 0.96); border-top: 1px solid #1e2230;')
        f_layout = QHBoxLayout(self._filmstrip_container)
        f_layout.setContentsMargins(12, 6, 12, 6)
        f_layout.setSpacing(8)

        self._filmstrip_scroll = QScrollArea()
        self._filmstrip_scroll.setWidgetResizable(True)
        self._filmstrip_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._filmstrip_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self._filmstrip_scroll.setStyleSheet('border: none; background: transparent;')

        self._filmstrip_items_widget = QWidget()
        self._filmstrip_items_layout = QHBoxLayout(self._filmstrip_items_widget)
        self._filmstrip_items_layout.setContentsMargins(0, 0, 0, 0)
        self._filmstrip_items_layout.setSpacing(6)
        self._filmstrip_scroll.setWidget(self._filmstrip_items_widget)
        f_layout.addWidget(self._filmstrip_scroll)
        layout.addWidget(self._filmstrip_container)

        # ── Bottom Metadata Bar ──
        self._info_bar = QLabel()
        self._info_bar.setFixedHeight(26)
        self._info_bar.setStyleSheet(
            'background: #0f121a; color: #7a82a0; font-size: 11px; padding: 0 14px;'
        )
        layout.addWidget(self._info_bar)

    def _setup_shortcuts(self):
        for key, fn in [
            (Qt.Key.Key_Left, self._prev),
            (Qt.Key.Key_Right, self._next),
            (Qt.Key.Key_Escape, self.close),
            (Qt.Key.Key_F, self._toggle_fav),
            (Qt.Key.Key_S, self._toggle_slideshow),
            (Qt.Key.Key_R, self._rotate_image),
            (Qt.Key.Key_Plus, lambda: self._image_label.zoom_in()),
            (Qt.Key.Key_Minus, lambda: self._image_label.zoom_out()),
            (Qt.Key.Key_0, lambda: self._image_label.zoom_fit()),
            (Qt.Key.Key_1, lambda: self._image_label.zoom_actual()),
            (Qt.Key.Key_Space, self._toggle_play),
            (Qt.Key.Key_H, self._toggle_controls),
        ]:
            sc = QShortcut(QKeySequence(key), self)
            sc.activated.connect(fn)

    def _toggle_controls(self):
        """Toggle toolbar and filmstrip visibility for immersive view."""
        self._controls_visible = not self._controls_visible
        self._toolbar.setVisible(self._controls_visible)
        self._filmstrip_container.setVisible(self._controls_visible)
        self._info_bar.setVisible(self._controls_visible)

    def _rotate_image(self):
        if self._stack.currentIndex() == 0:
            self._image_label.rotate_cw()

    def _show_current(self):
        if not self._rows or self._current_idx >= len(self._rows):
            return

        row = self._rows[self._current_idx]
        path = row[0]
        kind = row[1]
        full_path = SOURCE_DIR / path

        self._title_label.setText(
            f'{Path(path).name}  ({self._current_idx + 1} / {len(self._rows)})'
        )
        self.setWindowTitle(f'PhotoStudio — {Path(path).name}')

        # Update info bar
        date_str = row[2] or 'No Date'
        size_mb = (row[4] or 0) / (1024 * 1024)
        info_parts = [path, date_str, f'{size_mb:.2f} MB']
        if row[5]:
            info_parts.append('♥ Favourite')
        self._info_bar.setText('  ·  '.join(info_parts))

        # Stop playing video before switching
        if self._player:
            self._player.stop()

        if kind == 'video':
            self._show_video(full_path)
        else:
            self._show_photo(full_path)

        self._update_filmstrip()

    def _show_photo(self, path: Path):
        if self._player:
            self._player.stop()
        self._stack.setCurrentIndex(0)
        self._image_label._pixmap = None
        self._image_label.setText('Loading...')
        gen = getattr(self, '_photo_load_gen', 0) + 1
        self._photo_load_gen = gen
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                with Image.open(path) as im:
                    im = ImageOps.exif_transpose(im).convert('RGB')
                    data = im.tobytes()
                    w, h = im.width, im.height
                QTimer.singleShot(0, lambda: self._on_photo_loaded(gen, data, w, h, None))
            except Exception as e:
                QTimer.singleShot(0, lambda err=str(e): self._on_photo_loaded(gen, None, 0, 0, err))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_photo_loaded(self, gen: int, data, w: int, h: int, err):
        if gen != getattr(self, '_photo_load_gen', 0):
            return
        if err or data is None:
            self._image_label._pixmap = None
            self._image_label.setText(f'Cannot display image:\n{err}')
            return
        qimg = QImage(data, w, h, w * 3, QImage.Format.Format_RGB888)
        pixmap = QPixmap.fromImage(qimg.copy())
        self._image_label.set_image(pixmap)

    def _show_video(self, path: Path):
        self._stack.setCurrentIndex(1)
        if not self._player:
            self._player = QMediaPlayer(self)
            self._audio = QAudioOutput(self)
            self._player.setAudioOutput(self._audio)
            self._player.setVideoOutput(self._video_widget)
            self._player.durationChanged.connect(
                lambda d: self._seek_slider.setRange(0, d)
            )
            self._player.positionChanged.connect(self._on_position)
            self._audio.setVolume(self._vol_slider.value() / 100)

        self._player.setSource(QUrl.fromLocalFile(str(path)))
        self._player.play()
        self._play_btn.setText('⏸')

    def _on_position(self, pos):
        if not self._seek_slider.isSliderDown():
            self._seek_slider.setValue(pos)
        dur = self._player.duration() if self._player else 0
        self._time_label.setText(f'{self._fmt_time(pos)} / {self._fmt_time(dur)}')

    @staticmethod
    def _fmt_time(ms):
        s = ms // 1000
        if s < 3600:
            return f'{s // 60}:{s % 60:02d}'
        return f'{s // 3600}:{(s % 3600) // 60:02d}:{s % 60:02d}'

    def _toggle_play(self):
        if not self._player or self._stack.currentIndex() != 1:
            return
        if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
            self._play_btn.setText('▶')
        else:
            self._player.play()
            self._play_btn.setText('⏸')

    def _seek(self, pos):
        if self._player:
            self._player.setPosition(pos)

    def _set_volume(self, val):
        if self._audio:
            self._audio.setVolume(val / 100)

    def _prev(self):
        if self._current_idx > 0:
            self._current_idx -= 1
            self._show_current()

    def _next(self):
        if self._current_idx < len(self._rows) - 1:
            self._current_idx += 1
            self._show_current()

    def _toggle_fav(self):
        if self._rows and self._current_idx < len(self._rows):
            self.favourite_toggled.emit(self._rows[self._current_idx])

    def _toggle_slideshow(self):
        if self._slideshow_timer and self._slideshow_timer.isActive():
            self._slideshow_timer.stop()
            return
        self._slideshow_timer = QTimer(self)
        self._slideshow_timer.timeout.connect(self._slideshow_next)
        self._slideshow_timer.start(3000)

    def _slideshow_next(self):
        if self._current_idx < len(self._rows) - 1:
            self._current_idx += 1
            self._show_current()
        else:
            self._slideshow_timer.stop()

    def _edit(self):
        if self._rows and self._current_idx < len(self._rows):
            self.edit_requested.emit(self._rows[self._current_idx])

    def _photocraft(self):
        if self._rows and self._current_idx < len(self._rows):
            self.photocraft_requested.emit(self._rows[self._current_idx])

    def _open_folder(self):
        if self._rows and self._current_idx < len(self._rows):
            path = SOURCE_DIR / self._rows[self._current_idx][0]
            from PySide6.QtGui import QDesktopServices
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))

    def _update_filmstrip(self):
        """Populate thumbnail filmstrip centered around current item."""
        from ...core.thumbnail_service import ThumbnailService
        while self._filmstrip_items_layout.count():
            item = self._filmstrip_items_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        window_range = range(max(0, self._current_idx - 8), min(len(self._rows), self._current_idx + 9))
        for i in window_range:
            row = self._rows[i]
            btn = QPushButton()
            btn.setFixedSize(56, 48)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            is_active = (i == self._current_idx)
            btn.setStyleSheet(f"""
                QPushButton {{
                    border: 2px solid {'#6c82ff' if is_active else 'transparent'};
                    border-radius: 6px;
                    background: #141720;
                }}
                QPushButton:hover {{
                    border-color: #a8bbff;
                }}
            """)
            btn.clicked.connect(lambda checked, idx=i: self._jump_to(idx))

            stamp = int(row[3] or 0)
            fsize = int(row[4] or 0)
            mid = int(row[9]) if len(row) > 9 and row[9] is not None else abs(hash(row[0]))
            thumb = ThumbnailService.get_or_create_disk_thumbnail(
                mid, row[0], row[1], stamp, fsize, target_res=256
            )
            if thumb and Path(thumb).is_file():
                pix = QPixmap(thumb).scaled(52, 44, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
                btn.setIcon(QIcon(pix))
                btn.setIconSize(QSize(52, 44))
            else:
                btn.setText('▶' if row[1] == 'video' else '🖼')

            self._filmstrip_items_layout.addWidget(btn)

    def _jump_to(self, idx: int):
        if 0 <= idx < len(self._rows):
            self._current_idx = idx
            self._show_current()

    def done(self, result):
        if self._player:
            self._player.stop()
        if self._slideshow_timer:
            self._slideshow_timer.stop()
        super().done(result)

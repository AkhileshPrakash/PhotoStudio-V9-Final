"""Quick photo editor with basic adjustments."""
import uuid
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap, QImage
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSlider, QComboBox, QWidget, QScrollArea, QGroupBox,
    QMessageBox, QSizePolicy,
)

from PIL import Image, ImageOps, ImageEnhance, ImageFilter

from ...core.config import EDITED_DIR, SOURCE_DIR
from ...ai.smart_features import smart_crop_suggestion, auto_enhance, assess_image_quality


class EditorSlider(QWidget):
    """Labeled slider with value display."""

    value_changed = Signal()

    def __init__(self, label: str, min_val: int, max_val: int,
                 default: int, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._label = QLabel(label)
        self._label.setFixedWidth(80)
        self._label.setStyleSheet('font-size: 12px;')
        layout.addWidget(self._label)

        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(min_val, max_val)
        self._slider.setValue(default)
        self._slider.valueChanged.connect(self._on_change)
        layout.addWidget(self._slider, 1)

        self._value = QLabel(str(default))
        self._value.setFixedWidth(35)
        self._value.setAlignment(Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self._value)

        self._default = default

    def _on_change(self, val):
        self._value.setText(str(val))
        self.value_changed.emit()

    def value(self) -> int:
        return self._slider.value()

    def reset(self):
        self._slider.setValue(self._default)


class QuickEditor(QDialog):
    """Lightweight quick editor for basic photo adjustments."""

    def __init__(self, rel_path: str, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinMaxButtonsHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setWindowTitle('Quick Editor')
        self.resize(1000, 700)
        self.setMinimumSize(600, 400)

        self._rel_path = rel_path
        self._src_path = SOURCE_DIR / rel_path
        self._original: Optional[Image.Image] = None
        self._preview_base: Optional[Image.Image] = None
        self._state = {
            'angle': 0,
            'flip_h': False,
            'flip_v': False,
            'crop_ratio': None,
        }

        self._setup_ui()
        self._preview_label.setText('Loading image...')
        self._start_load_original()

    def _start_load_original(self):
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                with Image.open(self._src_path) as im:
                    orig = ImageOps.exif_transpose(im).convert('RGB')
                preview = orig.copy()
                preview.thumbnail((1200, 900), Image.Resampling.LANCZOS)
                QTimer.singleShot(0, lambda: self._on_original_loaded(orig, preview, None))
            except Exception as e:
                QTimer.singleShot(0, lambda err=str(e): self._on_original_loaded(None, None, err))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_original_loaded(self, orig, preview, err):
        if err or orig is None:
            self._preview_label.setText(f'Cannot open image: {err}')
            return
        self._original = orig
        self._preview_base = preview
        self._update_preview()

    def _setup_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Preview area
        self._preview_scroll = QScrollArea()
        self._preview_scroll.setWidgetResizable(True)
        self._preview_scroll.setStyleSheet('background: #0a0c10; border: none;')
        self._preview_label = QLabel()
        self._preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview_scroll.setWidget(self._preview_label)
        layout.addWidget(self._preview_scroll, 1)

        # Controls panel
        panel = QWidget()
        panel.setFixedWidth(280)
        panel.setStyleSheet('background: #191d26;')
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(12, 12, 12, 12)
        pl.setSpacing(8)

        # Transform buttons
        transform_group = QGroupBox('Transform')
        tl = QHBoxLayout(transform_group)
        for text, fn in [
            ('↻ Rotate', self._rotate),
            ('↔ Flip H', self._flip_h),
            ('↕ Flip V', self._flip_v),
        ]:
            btn = QPushButton(text)
            btn.clicked.connect(fn)
            tl.addWidget(btn)
        pl.addWidget(transform_group)

        # Crop presets
        crop_group = QGroupBox('Crop')
        cl = QVBoxLayout(crop_group)
        self._crop_combo = QComboBox()
        self._crop_combo.addItems([
            'No crop', '1:1', '4:3', '3:4', '16:9', '9:16', '3:2', '2:3'
        ])
        self._crop_combo.currentTextChanged.connect(self._on_crop_changed)
        cl.addWidget(self._crop_combo)

        smart_crop_btn = QPushButton('🧠 Smart Crop (Face-Aware)')
        smart_crop_btn.clicked.connect(self._apply_smart_crop)
        cl.addWidget(smart_crop_btn)
        pl.addWidget(crop_group)

        # AI Tools Group
        ai_group = QGroupBox('AI Enhancement')
        ail = QVBoxLayout(ai_group)
        auto_btn = QPushButton('✨ Auto Enhance')
        auto_btn.clicked.connect(self._apply_auto_enhance)
        ail.addWidget(auto_btn)

        compare_btn = QPushButton('👁 Split Before/After')
        compare_btn.setCheckable(True)
        compare_btn.toggled.connect(self._toggle_compare)
        ail.addWidget(compare_btn)

        self._quality_lbl = QLabel()
        self._quality_lbl.setStyleSheet('font-size: 11px; color: #7a82a0;')
        ail.addWidget(self._quality_lbl)
        pl.addWidget(ai_group)

        # Adjustment sliders
        adjust_group = QGroupBox('Adjustments')
        al = QVBoxLayout(adjust_group)

        self._brightness = EditorSlider('Brightness', 20, 200, 100)
        self._brightness.value_changed.connect(self._update_preview)
        al.addWidget(self._brightness)

        self._contrast = EditorSlider('Contrast', 20, 200, 100)
        self._contrast.value_changed.connect(self._update_preview)
        al.addWidget(self._contrast)

        self._saturation = EditorSlider('Saturation', 0, 200, 100)
        self._saturation.value_changed.connect(self._update_preview)
        al.addWidget(self._saturation)

        self._sharpness = EditorSlider('Sharpness', 0, 200, 100)
        self._sharpness.value_changed.connect(self._update_preview)
        al.addWidget(self._sharpness)

        self._warmth = EditorSlider('Warmth', -50, 50, 0)
        self._warmth.value_changed.connect(self._update_preview)
        al.addWidget(self._warmth)

        pl.addWidget(adjust_group)

        # Action buttons
        pl.addStretch()

        reset_btn = QPushButton('Reset all')
        reset_btn.clicked.connect(self._reset)
        pl.addWidget(reset_btn)

        export_btn = QPushButton('💾 Export copy')
        export_btn.setObjectName('success')
        export_btn.clicked.connect(self._export)
        pl.addWidget(export_btn)

        close_btn = QPushButton('Close')
        close_btn.clicked.connect(self.reject)
        pl.addWidget(close_btn)

        layout.addWidget(panel)

    def _process_image(self, base_im: Optional[Image.Image] = None) -> Image.Image:
        """Apply all current adjustments to a copy of base_im (or original)."""
        src = base_im if base_im is not None else self._original
        if src is None:
            raise RuntimeError('Image not loaded yet')
        im = src.copy()

        # Rotation
        if self._state['angle']:
            im = im.rotate(self._state['angle'], expand=True)

        # Flips
        if self._state['flip_h']:
            im = ImageOps.mirror(im)
        if self._state['flip_v']:
            im = ImageOps.flip(im)

        # Crop
        ratio = self._state.get('crop_ratio')
        if ratio:
            w, h = im.size
            target_ratio = ratio
            current_ratio = w / h
            if current_ratio > target_ratio:
                new_w = int(h * target_ratio)
                left = (w - new_w) // 2
                im = im.crop((left, 0, left + new_w, h))
            else:
                new_h = int(w / target_ratio)
                top = (h - new_h) // 2
                im = im.crop((0, top, w, top + new_h))

        # Adjustments
        if self._brightness.value() != 100:
            im = ImageEnhance.Brightness(im).enhance(self._brightness.value() / 100)
        if self._contrast.value() != 100:
            im = ImageEnhance.Contrast(im).enhance(self._contrast.value() / 100)
        if self._saturation.value() != 100:
            im = ImageEnhance.Color(im).enhance(self._saturation.value() / 100)
        if self._sharpness.value() != 100:
            im = ImageEnhance.Sharpness(im).enhance(self._sharpness.value() / 100)

        # Warmth (adjust red/blue channels)
        warmth = self._warmth.value()
        if warmth != 0:
            import numpy as np
            arr = np.array(im, dtype=np.float32)
            arr[:, :, 0] = np.clip(arr[:, :, 0] + warmth * 0.8, 0, 255)  # Red
            arr[:, :, 2] = np.clip(arr[:, :, 2] - warmth * 0.5, 0, 255)  # Blue
            im = Image.fromarray(arr.astype(np.uint8))

        return im

    def _toggle_compare(self, checked: bool):
        self._compare_mode = checked
        self._update_preview()

    def _update_preview(self):
        """Update the preview image."""
        if self._preview_base is None:
            return
        try:
            im = self._process_image(self._preview_base)
            if getattr(self, '_compare_mode', False) and self._preview_base:
                # Create split comparison side-by-side: left original, right processed
                orig = self._preview_base.copy()
                orig.thumbnail((800, 600), Image.Resampling.LANCZOS)
                proc = im.copy()
                proc.thumbnail((800, 600), Image.Resampling.LANCZOS)

                # Match height
                h = min(orig.height, proc.height)
                w_half = min(orig.width, proc.width) // 2
                split_im = Image.new('RGB', (w_half * 2, h))
                split_im.paste(orig.crop((0, 0, w_half, h)), (0, 0))
                split_im.paste(proc.crop((w_half, 0, w_half * 2, h)), (w_half, 0))
                im = split_im

            im.thumbnail((800, 600), Image.Resampling.LANCZOS)
            data = im.tobytes()
            qimg = QImage(data, im.width, im.height,
                          im.width * 3, QImage.Format.Format_RGB888)
            self._preview_label.setPixmap(QPixmap.fromImage(qimg.copy()))
        except Exception as e:
            self._preview_label.setText(f'Preview error: {e}')

    def _apply_smart_crop(self):
        ratio = self._state.get('crop_ratio') or 1.0
        try:
            box = smart_crop_suggestion(self._src_path, ratio, prefer_faces=True)
            self._original = self._original.crop(box)
            self._update_preview()
        except Exception as e:
            QMessageBox.warning(self, 'Smart Crop', f'Could not determine crop: {e}')

    def _apply_auto_enhance(self):
        try:
            self._original = auto_enhance(self._original)
            q = assess_image_quality(self._src_path)
            self._quality_lbl.setText(f"Sharpness: {q['blur_score']:.1f} | Bright: {q['brightness']:.0f}")
            self._update_preview()
        except Exception as e:
            QMessageBox.warning(self, 'Auto Enhance', str(e))

    def _rotate(self):
        self._state['angle'] = (self._state['angle'] + 90) % 360
        self._update_preview()

    def _flip_h(self):
        self._state['flip_h'] = not self._state['flip_h']
        self._update_preview()

    def _flip_v(self):
        self._state['flip_v'] = not self._state['flip_v']
        self._update_preview()

    def _on_crop_changed(self, text: str):
        ratios = {
            'No crop': None, '1:1': 1.0, '4:3': 4/3, '3:4': 3/4,
            '16:9': 16/9, '9:16': 9/16, '3:2': 3/2, '2:3': 2/3,
        }
        self._state['crop_ratio'] = ratios.get(text)
        self._update_preview()

    def _reset(self):
        self._state = {'angle': 0, 'flip_h': False, 'flip_v': False, 'crop_ratio': None}
        self._compare_mode = False
        if hasattr(self, '_compare_btn'):
            self._compare_btn.setChecked(False)
        self._brightness.reset()
        self._contrast.reset()
        self._saturation.reset()
        self._sharpness.reset()
        self._warmth.reset()
        self._crop_combo.setCurrentIndex(0)
        if self._original is not None:
            preview = self._original.copy()
            preview.thumbnail((1200, 900), Image.Resampling.LANCZOS)
            self._preview_base = preview
        self._update_preview()

    def _export(self):
        """Export edited copy off the GUI thread."""
        if self._original is None:
            return
        import threading
        from PySide6.QtCore import QTimer

        def _worker():
            try:
                im = self._process_image(self._original)
                EDITED_DIR.mkdir(parents=True, exist_ok=True)
                stem = Path(self._rel_path).stem
                unique = uuid.uuid4().hex[:8]
                dest = EDITED_DIR / f'{stem}_edited_{unique}.jpg'
                im.save(dest, 'JPEG', quality=95, optimize=True)
                QTimer.singleShot(0, lambda name=dest.name: (
                    QMessageBox.information(
                        self, 'Exported',
                        f'Saved to:\n{name}\n\nRescan library to see it in gallery.'
                    ),
                    self.accept()
                ))
            except Exception as e:
                QTimer.singleShot(0, lambda err=str(e): QMessageBox.critical(self, 'Export error', err))

        threading.Thread(target=_worker, daemon=True).start()

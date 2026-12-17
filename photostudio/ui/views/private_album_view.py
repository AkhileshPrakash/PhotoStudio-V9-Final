"""Private Album UI workspace for PhotoStudio."""
from pathlib import Path
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap, QImage
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QMessageBox, QListWidget, QListWidgetItem,
    QStackedWidget, QFileDialog, QSplitter, QScrollArea,
)
from PIL import Image
import io

from ...services.vault import PrivateVault
from ...core.config import is_drive_mounted


class PrivateAlbumView(QWidget):
    """View for viewing and managing password-protected private albums."""

    status_message = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.vault = PrivateVault()
        self._setup_ui()

    def _setup_ui(self):
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(20, 20, 20, 20)

        self.stack = QStackedWidget(self)
        self.layout.addWidget(self.stack)

        # ── Page 0: Locked / Setup State ──
        self.lock_page = QWidget()
        lp_layout = QVBoxLayout(self.lock_page)
        lp_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lock_icon = QLabel("🔒")
        self.lock_icon.setStyleSheet("font-size: 48px; margin-bottom: 12px;")
        self.lock_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lp_layout.addWidget(self.lock_icon)

        self.lock_title = QLabel("Encrypted Private Vault")
        self.lock_title.setStyleSheet("font-size: 20px; font-weight: bold; margin-bottom: 8px;")
        self.lock_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lp_layout.addWidget(self.lock_title)

        self.lock_desc = QLabel("Enter password to unlock AES-256-GCM encrypted media.")
        self.lock_desc.setStyleSheet("color: #7a82a0; margin-bottom: 16px;")
        self.lock_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lp_layout.addWidget(self.lock_desc)

        self.pwd_input = QLineEdit()
        self.pwd_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.pwd_input.setPlaceholderText("Vault Password")
        self.pwd_input.setFixedWidth(280)
        self.pwd_input.returnPressed.connect(self._handle_unlock_or_setup)
        lp_layout.addWidget(self.pwd_input, alignment=Qt.AlignmentFlag.AlignCenter)

        self.unlock_btn = QPushButton("Unlock Vault")
        self.unlock_btn.setFixedWidth(280)
        self.unlock_btn.setObjectName("primary")
        self.unlock_btn.clicked.connect(self._handle_unlock_or_setup)
        lp_layout.addWidget(self.unlock_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        self.stack.addWidget(self.lock_page)

        # ── Page 1: Unlocked Vault State ──
        self.unlocked_page = QWidget()
        up_layout = QVBoxLayout(self.unlocked_page)
        up_layout.setContentsMargins(0, 0, 0, 0)

        # Actions toolbar
        toolbar = QHBoxLayout()
        self.import_btn = QPushButton("➕ Import to Vault")
        self.import_btn.clicked.connect(self._import_media)
        toolbar.addWidget(self.import_btn)

        self.lock_btn = QPushButton("🔒 Lock Vault")
        self.lock_btn.setObjectName("danger")
        self.lock_btn.clicked.connect(self._lock_vault)
        toolbar.addWidget(self.lock_btn)

        toolbar.addStretch()
        up_layout.addLayout(toolbar)

        # Splitter: Left list, Right preview
        splitter = QSplitter(Qt.Orientation.Horizontal)

        self.items_list = QListWidget()
        self.items_list.itemClicked.connect(self._preview_selected_item)
        splitter.addWidget(self.items_list)

        # Preview area
        preview_scroll = QScrollArea()
        preview_scroll.setWidgetResizable(True)
        preview_scroll.setStyleSheet("background: #0d0f14;")
        self.preview_label = QLabel("Select an item to view")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setStyleSheet("color: #7a82a0;")
        preview_scroll.setWidget(self.preview_label)
        splitter.addWidget(preview_scroll)

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        up_layout.addWidget(splitter, 1)

        self.stack.addWidget(self.unlocked_page)

        self.refresh()

    def refresh(self):
        """Update view state according to vault status."""
        if not is_drive_mounted():
            self.lock_title.setText("Drive Disconnected")
            self.lock_desc.setText("Connect external drive to access the private album.")
            self.pwd_input.setEnabled(False)
            self.unlock_btn.setEnabled(False)
            self.stack.setCurrentIndex(0)
            return

        self.pwd_input.setEnabled(True)
        self.unlock_btn.setEnabled(True)

        if self.vault.is_unlocked():
            self.stack.setCurrentIndex(1)
            self._reload_items()
        else:
            self.stack.setCurrentIndex(0)
            if self.vault.is_initialized():
                self.lock_title.setText("Unlock Private Album")
                self.unlock_btn.setText("Unlock Vault")
                self.lock_desc.setText("Media is decrypted directly in-memory and never cached.")
            else:
                self.lock_title.setText("Create Private Album")
                self.unlock_btn.setText("Initialize Vault")
                self.lock_desc.setText("Choose a secure password. Cannot be recovered if lost.")

    def _handle_unlock_or_setup(self):
        pwd = self.pwd_input.text().strip()
        if not pwd:
            return

        import threading
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QInputDialog

        if not self.vault.is_initialized():
            confirm, ok = QInputDialog.getText(
                self, "Confirm Vault Password", "Re-enter password to confirm:",
                QLineEdit.EchoMode.Password,
            )
            if not ok or confirm.strip() != pwd:
                QMessageBox.warning(self, "Password Mismatch", "Passwords do not match. Please try again.")
                return
            self.unlock_btn.setEnabled(False)

            def _init_worker():
                try:
                    self.vault.initialize_vault(pwd)
                    QTimer.singleShot(0, lambda: self._on_vault_init_done(None))
                except Exception as e:
                    QTimer.singleShot(0, lambda err=str(e): self._on_vault_init_done(err))

            threading.Thread(target=_init_worker, daemon=True).start()
        else:
            self.unlock_btn.setEnabled(False)

            def _unlock_worker():
                try:
                    ok_unlock = self.vault.unlock(pwd)
                    QTimer.singleShot(0, lambda: self._on_vault_unlock_done(ok_unlock, None))
                except Exception as e:
                    QTimer.singleShot(0, lambda err=str(e): self._on_vault_unlock_done(False, err))

            threading.Thread(target=_unlock_worker, daemon=True).start()

    def _on_vault_init_done(self, err):
        self.unlock_btn.setEnabled(True)
        if err:
            QMessageBox.critical(self, "Setup Error", err)
            return
        self.pwd_input.clear()
        self.status_message.emit("Private Vault created successfully.")
        self.refresh()

    def _on_vault_unlock_done(self, ok_unlock: bool, err):
        self.unlock_btn.setEnabled(True)
        if err:
            QMessageBox.critical(self, "Authentication Error", err)
            return
        if ok_unlock:
            self.pwd_input.clear()
            self.status_message.emit("Private Vault unlocked.")
            self.refresh()
        else:
            QMessageBox.warning(self, "Authentication Failed", "Incorrect password.")

    def _lock_vault(self):
        self.vault.lock()
        self.preview_label.clear()
        self.preview_label.setText("Select an item to view")
        self.status_message.emit("Vault locked.")
        self.refresh()

    def _reload_items(self):
        self.items_list.clear()
        for item in self.vault.list_items():
            kb = item['size'] / 1024
            list_item = QListWidgetItem(f"🔒 {item['name']} ({kb:.1f} KB)")
            list_item.setData(Qt.ItemDataRole.UserRole, item['id'])
            self.items_list.addItem(list_item)

    def _import_media(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "Import Files to Vault", "", "Images (*.jpg *.jpeg *.png *.webp *.bmp)"
        )
        if not files:
            return

        imported = 0
        for f in files:
            try:
                self.vault.import_file(Path(f))
                imported += 1
            except Exception as e:
                QMessageBox.warning(self, "Import Error", f"Failed to import {f}: {e}")

        self.status_message.emit(f"Imported {imported} file(s) into encrypted vault.")
        self._reload_items()

    def _preview_selected_item(self, list_item):
        item_id = list_item.data(Qt.ItemDataRole.UserRole)
        if not item_id:
            return
        try:
            raw_bytes = self.vault.decrypt_item_bytes(item_id)
            pil_im = Image.open(io.BytesIO(raw_bytes))
            pil_im.thumbnail((1200, 900), Image.Resampling.LANCZOS)
            pil_im = pil_im.convert("RGB")
            data = pil_im.tobytes()
            qimg = QImage(data, pil_im.width, pil_im.height, pil_im.width * 3, QImage.Format.Format_RGB888)
            pix = QPixmap.fromImage(qimg)
            self.preview_label.setPixmap(pix)
        except Exception as e:
            self.preview_label.setText(f"Error previewing: {e}")

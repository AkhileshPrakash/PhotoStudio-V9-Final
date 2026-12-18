"""Golden Taupe Qt Stylesheet generator for PhotoStudio V5.3."""
from __future__ import annotations

from .design_system import TOKENS, get_palette


def get_theme_tokens(theme_name: str = "golden_dark") -> dict:
    """Compatibility wrapper returning Golden Taupe palette with 'text' alias."""
    p = get_palette(theme_name)
    p.setdefault("text", p["text_primary"])
    return p


def get_theme(theme_name: str = "golden_dark") -> str:
    p = get_palette(theme_name)
    t = TOKENS
    return f"""
    QWidget {{
        background-color: {p['bg_main']};
        color: {p['text_primary']};
        font-family: {t['font_family']};
        font-size: {t['body_px']}px;
    }}
    QMainWindow, QDialog {{
        background-color: {p['bg_main']};
        color: {p['text_primary']};
    }}
    QFrame#card, QGroupBox {{
        background-color: {p['bg_surface']};
        border: 1px solid {p['border']};
        border-radius: {t['radius_md']}px;
    }}
    QGroupBox {{
        margin-top: 12px;
        padding-top: 14px;
        font-weight: 600;
        color: {p['secondary']};
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 6px;
    }}
    QLabel {{
        background: transparent;
        border: none;
    }}
    QPushButton {{
        background-color: {p['bg_elevated']};
        color: {p['text_primary']};
        border: 1px solid {p['border']};
        border-radius: {t['radius_sm']}px;
        padding: 6px 14px;
        min-height: 24px;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {p['bg_hover']};
        border-color: {p['secondary']};
    }}
    QPushButton:pressed {{
        background-color: {p['bg_selected']};
    }}
    QPushButton:disabled {{
        color: {p['text_muted']};
        background-color: {p['bg_surface']};
        border-color: {p['border']};
    }}
    QPushButton#primary {{
        background-color: {p['accent']};
        color: {p['accent_text']};
        border: 1px solid {p['accent']};
        font-weight: 700;
    }}
    QPushButton#primary:hover {{
        background-color: {p['accent_hover']};
        border-color: {p['accent_hover']};
    }}
    QPushButton#primary:pressed {{
        background-color: {p['accent_pressed']};
    }}
    QPushButton#primary:disabled {{
        color: {p['text_muted']};
        background-color: {p['bg_surface']};
        border-color: {p['border']};
    }}
    QPushButton#danger {{
        background-color: {p['error']};
        color: #FFFFFF;
        border: 1px solid {p['error']};
        font-weight: 600;
    }}
    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QComboBox {{
        background-color: {p['bg_input']};
        color: {p['text_primary']};
        border: 1px solid {p['border']};
        border-radius: {t['radius_sm']}px;
        padding: 6px 10px;
        selection-background-color: {p['accent']};
        selection-color: {p['accent_text']};
    }}
    QLineEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border: 1px solid {p['accent']};
    }}
    QComboBox QAbstractItemView {{
        background-color: {p['bg_surface']};
        color: {p['text_primary']};
        border: 1px solid {p['border_strong']};
        selection-background-color: {p['bg_selected']};
        selection-color: {p['text_primary']};
    }}
    QMenu {{
        background-color: {p['bg_surface']};
        color: {p['text_primary']};
        border: 1px solid {p['border']};
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 16px;
        border-radius: 4px;
    }}
    QMenu::item:selected {{
        background-color: {p['bg_selected']};
        color: {p['accent']};
    }}
    QToolTip {{
        background-color: {p['bg_elevated']};
        color: {p['text_primary']};
        border: 1px solid {p['secondary']};
        padding: 5px 8px;
        border-radius: 4px;
    }}
    QProgressBar {{
        background-color: {p['bg_input']};
        border: 1px solid {p['border']};
        border-radius: 5px;
        text-align: center;
        color: {p['text_primary']};
        font-size: 11px;
        font-weight: 600;
    }}
    QProgressBar::chunk {{
        background-color: {p['accent']};
        border-radius: 4px;
    }}
    QTabWidget::pane {{
        border: 1px solid {p['border']};
        background-color: {p['bg_main']};
        border-radius: {t['radius_sm']}px;
    }}
    QTabBar::tab {{
        background-color: {p['bg_surface']};
        color: {p['text_secondary']};
        border: 1px solid {p['border']};
        padding: 7px 14px;
        margin-right: 4px;
        border-top-left-radius: 6px;
        border-top-right-radius: 6px;
    }}
    QTabBar::tab:selected {{
        background-color: {p['bg_selected']};
        color: {p['accent']};
        border-bottom: 2px solid {p['accent']};
        font-weight: 600;
    }}
    QTableWidget, QTreeWidget, QListWidget {{
        background-color: {p['bg_surface']};
        alternate-background-color: {p['bg_elevated']};
        color: {p['text_primary']};
        border: 1px solid {p['border']};
        gridline-color: {p['border']};
        selection-background-color: {p['bg_selected']};
        selection-color: {p['text_primary']};
    }}
    QHeaderView::section {{
        background-color: {p['bg_elevated']};
        color: {p['secondary']};
        border: none;
        border-bottom: 1px solid {p['border']};
        border-right: 1px solid {p['border']};
        padding: 6px 8px;
        font-weight: 600;
    }}
    QScrollBar:vertical {{
        background: {p['bg_main']};
        width: 10px;
        margin: 0;
    }}
    QScrollBar::handle:vertical {{
        background: {p['border']};
        border-radius: 5px;
        min-height: 24px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p['secondary']};
    }}
    QScrollBar:horizontal {{
        background: {p['bg_main']};
        height: 10px;
        margin: 0;
    }}
    QScrollBar::handle:horizontal {{
        background: {p['border']};
        border-radius: 5px;
        min-width: 24px;
    }}
    QStatusBar {{
        background-color: {p['bg_sidebar']};
        color: {p['text_secondary']};
        border-top: 1px solid {p['border']};
    }}
    """

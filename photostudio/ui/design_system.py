"""Centralized Golden Taupe Design System tokens for PhotoStudio V5.3."""
from __future__ import annotations

from typing import Dict
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication

# Brand Palette
GOLDEN = "#D4AF37"
GOLDEN_HOVER = "#E0BE4C"
GOLDEN_PRESSED = "#B89528"
TAUPE = "#BDB76B"
IVORY = "#FDFBD4"

# Semantic Status Colours (reserved strictly for status/feedback)
SEMANTIC = {
    "success": "#2E9E5B",
    "warning": "#D98A1C",
    "error": "#C94A4A",
    "info": TAUPE,
}

# Typography & Layout Tokens (4px / 8px grid)
TOKENS = {
    "font_family": "Inter, 'Segoe UI', 'Ubuntu', 'Noto Sans', sans-serif",
    "h1_px": 22,
    "h2_px": 16,
    "body_px": 13,
    "meta_px": 12,
    "btn_height": 36,
    "icon_sm": 16,
    "icon_md": 18,
    "radius_sm": 6,
    "radius_md": 10,
    "radius_lg": 12,
    "space_xs": 4,
    "space_sm": 8,
    "space_md": 12,
    "space_lg": 16,
    "space_xl": 24,
}


def resolve_theme_mode(theme_name: str) -> str:
    """Map user setting ('dark'|'golden_dark'|'light'|'golden_light'|'system'|'midnight'|'slate') to 'golden_dark' or 'golden_light'."""
    t = str(theme_name or "golden_dark").strip().lower()
    if t in ("light", "golden_light"):
        return "golden_light"
    if t == "system":
        try:
            hints = QGuiApplication.styleHints()
            if hints is not None and hints.colorScheme() == Qt.ColorScheme.Light:
                return "golden_light"
        except Exception:
            pass
        return "golden_dark"
    return "golden_dark"


def get_palette(theme_name: str = "golden_dark") -> Dict[str, str]:
    """Return the active Golden Taupe colour dictionary."""
    mode = resolve_theme_mode(theme_name)
    if mode == "golden_light":
        return {
            "mode": "golden_light",
            "bg_main": IVORY,
            "bg_surface": "#FFFFFF",
            "bg_elevated": "#F5F2DC",
            "bg_sidebar": "#F3F0D4",
            "bg_input": "#FFFFFF",
            "bg_hover": "#ECE8C8",
            "bg_selected": "#E6DFAF",
            "border": "#D8D3B0",
            "border_strong": TAUPE,
            "text_primary": "#1E201A",
            "text_secondary": "#555649",
            "text_muted": "#747566",
            "accent": GOLDEN,
            "accent_hover": GOLDEN_HOVER,
            "accent_pressed": GOLDEN_PRESSED,
            "accent_text": "#171815",
            "secondary": TAUPE,
            "success": SEMANTIC["success"],
            "warning": SEMANTIC["warning"],
            "error": SEMANTIC["error"],
        }
    return {
        "mode": "golden_dark",
        "bg_main": "#171815",
        "bg_surface": "#25271F",
        "bg_elevated": "#2E3127",
        "bg_sidebar": "#1D1F19",
        "bg_input": "#1E201A",
        "bg_hover": "#313429",
        "bg_selected": "#3A3928",
        "border": "#3A3C31",
        "border_strong": TAUPE,
        "text_primary": IVORY,
        "text_secondary": "#C9C6A8",
        "text_muted": "#96947C",
        "accent": GOLDEN,
        "accent_hover": GOLDEN_HOVER,
        "accent_pressed": GOLDEN_PRESSED,
        "accent_text": "#171815",
        "secondary": TAUPE,
        "success": SEMANTIC["success"],
        "warning": SEMANTIC["warning"],
        "error": SEMANTIC["error"],
    }

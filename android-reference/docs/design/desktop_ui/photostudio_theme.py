"""PhotoStudio Ubuntu Desktop — Shared Glassmorphism & Bento Theme Engine.

Reads shared cross-platform tokens from ../design-tokens.json so PySide6
desktop screens match Android's Midnight Blue-Grey & Lime-Green Glassmorphism
and Bento UI specification while preserving all optional presets.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication


class VisualEffectsMode(str, Enum):
    AUTOMATIC = "automatic"
    PREMIUM_GLASS = "premium_glass"
    BALANCED_GLASS = "balanced_glass"
    PERFORMANCE = "performance"


@dataclass(frozen=True)
class ResolvedEffectsConfig:
    mode: VisualEffectsMode
    surface_primary_alpha: float
    surface_secondary_alpha: float
    border_alpha: float
    blur_radius_dp: int
    shadow_elevation_dp: int
    enable_ambient_glow: bool
    motion_scale: float


@dataclass(frozen=True)
class DesktopThemePreset:
    key: str
    display_name: str
    is_dark: bool
    bg: str
    surface: str
    surface_variant: str
    text_primary: str
    text_secondary: str
    primary: str
    on_primary: str


def _relative_luminance(hex_color: str) -> float:
    color = QColor(hex_color)
    if not color.isValid():
        return 0.0

    def _channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r = _channel(color.redF())
    g = _channel(color.greenF())
    b = _channel(color.blueF())
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_foreground(background_hex: str) -> str:
    """Selects WCAG-legible dark (#0B1304) or light (#FFFFFF) foreground."""
    lum = _relative_luminance(background_hex)
    white_contrast = 1.05 / (lum + 0.05)
    dark_lum = _relative_luminance("#0B1304")
    dark_contrast = (lum + 0.05) / (dark_lum + 0.05)
    return "#0B1304" if dark_contrast >= white_contrast else "#FFFFFF"


def hex_to_rgba(hex_color: str, alpha: float) -> str:
    color = QColor(hex_color)
    clamped = max(0.0, min(1.0, alpha))
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {clamped:.2f})"


def resolve_visual_effects_mode(
    requested: VisualEffectsMode,
    low_memory_device: bool = False,
    enable_compositor_effects: bool = True,
) -> VisualEffectsMode:
    if requested != VisualEffectsMode.AUTOMATIC:
        return requested
    if low_memory_device or not enable_compositor_effects:
        return VisualEffectsMode.PERFORMANCE
    return VisualEffectsMode.PREMIUM_GLASS


class ThemeEngine:
    """Loads shared design-tokens.json and builds QSS + Qt Palette for PySide6."""

    def __init__(self, tokens_path: Path | None = None) -> None:
        default_path = Path(__file__).resolve().parent.parent / "design-tokens.json"
        self.tokens_path = tokens_path or default_path
        self.raw: dict[str, Any] = json.loads(self.tokens_path.read_text(encoding="utf-8"))
        self.tokens = self.raw["tokens"]
        self.presets = {
            k: DesktopThemePreset(
                key=k,
                display_name=v["displayName"],
                is_dark=bool(v["isDark"]),
                bg=v["bg"],
                surface=v["surface"],
                surface_variant=v["surfaceVariant"],
                text_primary=v["textPrimary"],
                text_secondary=v["textSecondary"],
                primary=v["primary"],
                on_primary=v["onPrimary"],
            )
            for k, v in self.tokens["presets"].items()
        }
        self.accents: dict[str, str] = dict(self.tokens["accents"])

    def register_fonts(self, font_dir: Path | None = None) -> None:
        if font_dir and font_dir.exists():
            for ttf in sorted(font_dir.glob("*.ttf")):
                QFontDatabase.addApplicationFont(str(ttf))

    def effects_for(
        self,
        requested: VisualEffectsMode = VisualEffectsMode.AUTOMATIC,
        low_memory_device: bool = False,
    ) -> ResolvedEffectsConfig:
        resolved = resolve_visual_effects_mode(requested, low_memory_device=low_memory_device)
        cfg = self.tokens["visualEffectsModes"][resolved.value]
        return ResolvedEffectsConfig(
            mode=resolved,
            surface_primary_alpha=float(cfg["surfacePrimaryAlpha"]),
            surface_secondary_alpha=float(cfg["surfaceSecondaryAlpha"]),
            border_alpha=float(cfg["borderAlpha"]),
            blur_radius_dp=int(cfg["blurRadiusDp"]),
            shadow_elevation_dp=int(cfg["shadowElevationDp"]),
            enable_ambient_glow=bool(cfg["enableAmbientGlow"]),
            motion_scale=float(cfg["motionScale"]),
        )

    def build_stylesheet(
        self,
        preset_key: str = "midnight_glass",
        accent_key: str = "lime_green",
        visual_effects: VisualEffectsMode = VisualEffectsMode.AUTOMATIC,
        corner_radius_px: int = 20,
        low_memory_device: bool = False,
    ) -> str:
        preset = self.presets.get(preset_key, self.presets["midnight_glass"])
        accent = self.accents.get(accent_key, preset.primary)
        on_accent = contrast_foreground(accent)
        effects = self.effects_for(visual_effects, low_memory_device=low_memory_device)
        colors = self.tokens["colors"]

        card_bg = (
            preset.surface
            if effects.mode == VisualEffectsMode.PERFORMANCE
            else hex_to_rgba(preset.surface, effects.surface_primary_alpha)
        )
        panel_bg = (
            preset.surface_variant
            if effects.mode == VisualEffectsMode.PERFORMANCE
            else hex_to_rgba(preset.surface_variant, effects.surface_secondary_alpha)
        )
        border_tint = "#8FB4E8" if preset.is_dark else "#475569"
        glass_border = hex_to_rgba(border_tint, effects.border_alpha)
        hover_bg = hex_to_rgba(accent, 0.14)
        pressed_bg = hex_to_rgba(accent, 0.24)
        card_radius = max(6, corner_radius_px)
        pill_radius = min(999, max(12, card_radius))

        return f"""
        QWidget {{
            color: {preset.text_primary};
            font-family: "Inter", "Plus Jakarta Sans", "Ubuntu Sans", sans-serif;
            font-size: 13px;
            selection-background-color: {accent};
            selection-color: {on_accent};
        }}
        QMainWindow, QDialog {{
            background-color: {preset.bg};
        }}
        QFrame#GlassCard, QFrame#GlassPanel, QFrame#MetricCard,
        QFrame#TaskCard, QFrame#WorkerCard, QFrame#ConnectionCard {{
            background-color: {card_bg};
            border: 1px solid {glass_border};
            border-radius: {card_radius}px;
        }}
        QFrame#GlassSubtlePanel {{
            background-color: {panel_bg};
            border: 1px solid {glass_border};
            border-radius: {max(8, card_radius - 4)}px;
        }}
        QFrame#ExpandableSidebar {{
            background-color: {hex_to_rgba(preset.surface, min(0.94, effects.surface_primary_alpha + 0.08))};
            border: 1px solid {glass_border};
            border-radius: 24px;
        }}
        QLineEdit#SearchField {{
            background-color: {panel_bg};
            border: 1px solid {glass_border};
            border-radius: {pill_radius}px;
            padding: 8px 14px;
            color: {preset.text_primary};
        }}
        QLineEdit#SearchField:focus {{
            border: 1.5px solid {accent};
        }}
        QPushButton#SelectionPill {{
            background-color: transparent;
            color: {preset.text_secondary};
            border: 1px solid transparent;
            border-radius: 999px;
            padding: 7px 14px;
            font-weight: 500;
        }}
        QPushButton#SelectionPill:hover {{
            background-color: {hover_bg};
            color: {preset.text_primary};
        }}
        QPushButton#SelectionPill[selected="true"] {{
            background-color: {accent};
            color: {on_accent};
            font-weight: 700;
        }}
        QPushButton#PrimaryAction {{
            background-color: {accent};
            color: {on_accent};
            border: none;
            border-radius: 999px;
            padding: 9px 18px;
            font-weight: 700;
        }}
        QPushButton#PrimaryAction:pressed {{
            background-color: {pressed_bg};
        }}
        QLabel#MonoLabel {{
            font-family: "JetBrains Mono", "Ubuntu Mono", monospace;
            font-size: 12px;
            color: {preset.text_secondary};
        }}
        QLabel#SuccessBadge {{
            color: {colors["success"]};
        }}
        QLabel#WarningBadge {{
            color: {colors["warning"]};
        }}
        QLabel#ErrorBadge {{
            color: {colors["error"]};
        }}
        QLabel#CoolingBadge {{
            color: {colors["cooling"]};
        }}
        """

    def apply(
        self,
        app: QApplication,
        preset_key: str = "midnight_glass",
        accent_key: str = "lime_green",
        visual_effects: VisualEffectsMode = VisualEffectsMode.AUTOMATIC,
        corner_radius_px: int = 20,
    ) -> None:
        preset = self.presets.get(preset_key, self.presets["midnight_glass"])
        palette = app.palette()
        palette.setColor(QPalette.ColorRole.Window, QColor(preset.bg))
        palette.setColor(QPalette.ColorRole.Base, QColor(preset.surface))
        palette.setColor(QPalette.ColorRole.Text, QColor(preset.text_primary))
        palette.setColor(QPalette.ColorRole.ButtonText, QColor(preset.text_primary))
        app.setPalette(palette)
        app.setFont(QFont("Inter", 10))
        app.setStyleSheet(
            self.build_stylesheet(
                preset_key=preset_key,
                accent_key=accent_key,
                visual_effects=visual_effects,
                corner_radius_px=corner_radius_px,
            )
        )

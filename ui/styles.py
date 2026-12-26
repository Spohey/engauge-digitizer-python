"""Dark and Light theme palettes, Qt Style Sheet (QSS), and QSettings persistence."""

from __future__ import annotations

import tempfile
from enum import Enum
from pathlib import Path
from string import Template

from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QColor, QFont, QPalette
from PyQt6.QtWidgets import QApplication


class ThemeMode(str, Enum):
    """Supported application color themes."""

    DARK = "dark"
    LIGHT = "light"


_DARK_TOKENS: dict[str, str] = {
    "WINDOW_BG": "#0F1114",
    "PANEL_BG": "#16191D",
    "SURFACE_BG": "#1C2025",
    "HOVER_BG": "#252A31",
    "PRESSED_BG": "#2C323A",
    "BORDER": "#2A2F36",
    "BORDER_STRONG": "#3A414B",
    "TEXT": "#D6DAE0",
    "TEXT_MUTED": "#8A929C",
    "TEXT_DISABLED": "#555C66",
    "ACCENT": "#3B82F6",
    "ACCENT_HOVER": "#5B96F7",
    "ACCENT_SOFT": "#1B2F4D",
    "ACCENT_TEXT": "#FFFFFF",
    "SLIDER_HANDLE_BORDER": "#9CC0FA",
    "SUCCESS": "#34D399",
    "SUCCESS_BG": "#0F2E22",
    "SUCCESS_BORDER": "#1E6B4B",
    "WARNING": "#FBBF24",
    "WARNING_BG": "#33270B",
    "WARNING_BORDER": "#7A5A12",
    "CANVAS_BG": "#111317",
}

_LIGHT_TOKENS: dict[str, str] = {
    "WINDOW_BG": "#F3F4F6",
    "PANEL_BG": "#FFFFFF",
    "SURFACE_BG": "#F8FAFC",
    "HOVER_BG": "#EEF2F7",
    "PRESSED_BG": "#E2E8F0",
    "BORDER": "#D5DBE3",
    "BORDER_STRONG": "#B8C2CE",
    "TEXT": "#1E293B",
    "TEXT_MUTED": "#64748B",
    "TEXT_DISABLED": "#94A3B8",
    "ACCENT": "#3B82F6",
    "ACCENT_HOVER": "#2563EB",
    "ACCENT_SOFT": "#DBEAFE",
    "ACCENT_TEXT": "#1D4ED8",
    "SLIDER_HANDLE_BORDER": "#1D4ED8",
    "SUCCESS": "#047857",
    "SUCCESS_BG": "#ECFDF5",
    "SUCCESS_BORDER": "#6EE7B7",
    "WARNING": "#B45309",
    "WARNING_BG": "#FFFBEB",
    "WARNING_BORDER": "#FCD34D",
    "CANVAS_BG": "#E5E7EB",
}

_PALETTES: dict[ThemeMode, dict[str, str]] = {
    ThemeMode.DARK: _DARK_TOKENS,
    ThemeMode.LIGHT: _LIGHT_TOKENS,
}

_SETTINGS_ORG = "EngaugeDigitizer"
_SETTINGS_APP = "EngaugeDigitizerClone"
_SETTINGS_THEME_KEY = "ui/theme"


class Theme:
    """Active color and font tokens updated dynamically when the theme switches."""

    WINDOW_BG = _DARK_TOKENS["WINDOW_BG"]
    PANEL_BG = _DARK_TOKENS["PANEL_BG"]
    SURFACE_BG = _DARK_TOKENS["SURFACE_BG"]
    HOVER_BG = _DARK_TOKENS["HOVER_BG"]
    PRESSED_BG = _DARK_TOKENS["PRESSED_BG"]
    BORDER = _DARK_TOKENS["BORDER"]
    BORDER_STRONG = _DARK_TOKENS["BORDER_STRONG"]

    TEXT = _DARK_TOKENS["TEXT"]
    TEXT_MUTED = _DARK_TOKENS["TEXT_MUTED"]
    TEXT_DISABLED = _DARK_TOKENS["TEXT_DISABLED"]

    ACCENT = _DARK_TOKENS["ACCENT"]
    ACCENT_HOVER = _DARK_TOKENS["ACCENT_HOVER"]
    ACCENT_SOFT = _DARK_TOKENS["ACCENT_SOFT"]
    ACCENT_TEXT = _DARK_TOKENS["ACCENT_TEXT"]
    SLIDER_HANDLE_BORDER = _DARK_TOKENS["SLIDER_HANDLE_BORDER"]

    SUCCESS = _DARK_TOKENS["SUCCESS"]
    SUCCESS_BG = _DARK_TOKENS["SUCCESS_BG"]
    SUCCESS_BORDER = _DARK_TOKENS["SUCCESS_BORDER"]
    WARNING = _DARK_TOKENS["WARNING"]
    WARNING_BG = _DARK_TOKENS["WARNING_BG"]
    WARNING_BORDER = _DARK_TOKENS["WARNING_BORDER"]

    CANVAS_BG = _DARK_TOKENS["CANVAS_BG"]

    UI_FONT_FAMILY = "Segoe UI"
    MONO_FONT_FAMILY = "Consolas"


_active_mode: ThemeMode = ThemeMode.DARK


def current_theme_mode() -> ThemeMode:
    """Return the currently active ThemeMode."""
    return _active_mode


def load_saved_theme(settings: QSettings | None = None) -> ThemeMode:
    """Read the persisted theme preference from QSettings (defaults to DARK)."""
    store = settings if settings is not None else QSettings(_SETTINGS_ORG, _SETTINGS_APP)
    raw = str(store.value(_SETTINGS_THEME_KEY, ThemeMode.DARK.value)).lower()
    try:
        return ThemeMode(raw)
    except ValueError:
        return ThemeMode.DARK


def save_theme(mode: ThemeMode, settings: QSettings | None = None) -> None:
    """Persist the chosen theme preference in QSettings."""
    store = settings if settings is not None else QSettings(_SETTINGS_ORG, _SETTINGS_APP)
    store.setValue(_SETTINGS_THEME_KEY, mode.value)
    store.sync()


def _set_theme_tokens(mode: ThemeMode) -> None:
    """Update Theme class attributes to match ``mode``."""
    global _active_mode
    _active_mode = mode
    for key, value in _PALETTES[mode].items():
        setattr(Theme, key, value)


_QSS_TEMPLATE = Template(
    """
QMainWindow, QDialog { background: $window_bg; }
QWidget { color: $text; font-family: "$ui_font_family"; font-size: 9pt; }
QToolTip { background: $surface_bg; color: $text; border: 1px solid $border_strong; padding: 4px 6px; }

/* ---- Menu bar & menus ---- */
QMenuBar { background: $window_bg; border-bottom: 1px solid $border; padding: 2px 4px; }
QMenuBar::item { background: transparent; padding: 4px 10px; border-radius: 3px; }
QMenuBar::item:selected { background: $hover_bg; }
QMenu { background: $panel_bg; border: 1px solid $border_strong; padding: 4px; }
QMenu::item { padding: 5px 28px 5px 26px; border-radius: 3px; }
QMenu::item:selected { background: $accent_soft; color: $accent_text; }
QMenu::item:disabled { color: $text_disabled; }
QMenu::separator { height: 1px; background: $border; margin: 4px 6px; }
QLabel#menuCornerLabel { color: $text_muted; font-family: "$mono_font_family"; padding-right: 10px; }

/* ---- Toolbar ---- */
QToolBar { background: $panel_bg; border: none; border-bottom: 1px solid $border; padding: 4px 6px; spacing: 4px; }
QToolBar::separator { width: 1px; background: $border; margin: 3px 5px; }
QToolBar QToolButton { color: $text; background: $surface_bg; border: 1px solid $border; border-radius: 3px; padding: 3px 7px; }
QToolBar QToolButton:hover { background: $hover_bg; border-color: $border_strong; }
QToolBar QToolButton:pressed { background: $pressed_bg; }
QToolBar QToolButton:checked { background: $accent_soft; border-color: $accent; color: $accent_text; }
QToolBar QToolButton:disabled { color: $text_disabled; }
QToolButton#exportButton { background: $accent; border-color: $accent; color: #FFFFFF; font-weight: 600; padding-right: 20px; }
QToolButton#exportButton:hover { background: $accent_hover; border-color: $accent_hover; }
QToolButton#exportButton::menu-indicator {
    image: url("$chevron_white"); subcontrol-origin: padding; subcontrol-position: center right;
    right: 6px; width: 9px; height: 9px;
}

/* ---- Side panel & collapsible sections ---- */
QDockWidget { border: none; }
QScrollArea#sideScroll { border: none; border-left: 1px solid $border; background: $panel_bg; }
QWidget#sidePanel { background: $panel_bg; }
QWidget#sectionHeader { background: $panel_bg; border-bottom: 1px solid $border; }
QLabel#sectionTitle { font-weight: 600; color: $text; }
QWidget#sectionBody { background: $panel_bg; border-bottom: 1px solid $border; }
QLabel#mutedLabel { color: $text_muted; }
QLabel#monoLabel { font-family: "$mono_font_family"; color: $text; }
QToolButton#chevronButton, QToolButton#eyeButton { background: transparent; border: none; padding: 2px; }
QToolButton#chevronButton:hover, QToolButton#eyeButton:hover { background: $hover_bg; border-radius: 3px; }

/* ---- Buttons ---- */
QPushButton { background: $surface_bg; border: 1px solid $border; border-radius: 3px; padding: 5px 10px; color: $text; }
QPushButton:hover { background: $hover_bg; border-color: $border_strong; }
QPushButton:pressed { background: $pressed_bg; }
QPushButton:checked { background: $accent_soft; border-color: $accent; color: $accent_text; }
QPushButton:disabled { color: $text_disabled; background: $panel_bg; border-color: $border; }
QPushButton#primaryButton { background: $accent; border-color: $accent; color: #FFFFFF; font-weight: 600; padding: 6px 10px; }
QPushButton#primaryButton:hover { background: $accent_hover; border-color: $accent_hover; }
QPushButton#primaryButton:disabled { background: $accent_soft; border-color: $accent_soft; color: $text_muted; }

/* ---- Curve list ---- */
QListWidget#curveList { background: transparent; border: none; outline: none; }
QListWidget#curveList::item { background: $surface_bg; border: 1px solid $border; border-radius: 3px; }
QListWidget#curveList::item:hover { border-color: $border_strong; }
QListWidget#curveList::item:selected { background: $accent_soft; border: 1px solid $accent; }

/* ---- Points table ---- */
QTableWidget#pointsTable {
    background: $surface_bg; alternate-background-color: $panel_bg;
    border: 1px solid $border; border-radius: 3px; outline: none;
    selection-background-color: $accent_soft; selection-color: $accent_text;
}
QTableWidget#pointsTable::item { padding: 1px 6px; border: none; }
QHeaderView::section {
    background: $panel_bg; color: $text_muted; font-weight: 600;
    border: none; border-bottom: 1px solid $border; border-right: 1px solid $border;
    padding: 3px 6px;
}
QHeaderView::section:last { border-right: none; }

/* ---- Inputs ---- */
QLineEdit, QSpinBox, QComboBox {
    background: $surface_bg; border: 1px solid $border; border-radius: 3px; padding: 3px 6px;
    selection-background-color: $accent; selection-color: #FFFFFF;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: $accent; }
QComboBox:hover { border-color: $border_strong; }
QComboBox::drop-down { subcontrol-origin: padding; subcontrol-position: center right; width: 20px; border: none; }
QComboBox::down-arrow { image: url("$chevron_muted"); width: 10px; height: 10px; }
QComboBox QAbstractItemView {
    background: $panel_bg; border: 1px solid $border_strong; outline: none;
    selection-background-color: $accent_soft; selection-color: $accent_text;
}
QFrame#colorPreview { background: $surface_bg; border: 1px solid $border; border-radius: 3px; }
QCheckBox { spacing: 6px; }

/* ---- Sliders ---- */
QSlider::groove:horizontal { height: 4px; background: $border_strong; border-radius: 2px; }
QSlider::sub-page:horizontal { background: $accent; border-radius: 2px; }
QSlider::handle:horizontal { background: $accent; border: 2px solid $slider_handle_border; width: 10px; height: 10px; margin: -5px 0; border-radius: 7px; }
QSlider::handle:horizontal:hover { background: $accent_hover; }

/* ---- Calibration badge ---- */
QLabel#axesBadge { border-radius: 3px; padding: 2px 8px; font-weight: 600; }
QLabel#axesBadge[calibrated="true"] { color: $success; background: $success_bg; border: 1px solid $success_border; }
QLabel#axesBadge[calibrated="false"] { color: $warning; background: $warning_bg; border: 1px solid $warning_border; }

/* ---- Canvas ---- */
QGraphicsView#canvas { border: none; background: $canvas_bg; }

/* ---- Status bar ---- */
QStatusBar { background: $panel_bg; border-top: 1px solid $border; }
QStatusBar::item { border: none; }
QLabel#statusFieldLeft { font-family: "$mono_font_family"; color: $text_muted; padding: 2px 10px; border-right: 1px solid $border; }
QLabel#statusFieldRight { font-family: "$mono_font_family"; color: $text_muted; padding: 2px 10px; border-left: 1px solid $border; }
QLabel#statusMessage { color: $text_muted; padding: 2px 10px; }

/* ---- Scroll bars ---- */
QScrollBar:vertical { background: $panel_bg; width: 10px; margin: 0; }
QScrollBar:horizontal { background: $panel_bg; height: 10px; margin: 0; }
QScrollBar::handle:vertical { background: $border_strong; border-radius: 3px; min-height: 24px; margin: 2px; }
QScrollBar::handle:horizontal { background: $border_strong; border-radius: 3px; min-width: 24px; margin: 2px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
"""
)


def _theme_tokens() -> dict[str, str]:
    """Return lowercase theme token names mapped to their active values."""
    return {
        name.lower(): value
        for name, value in vars(Theme).items()
        if name.isupper() and isinstance(value, str)
    }


def _write_qss_assets(mode: ThemeMode) -> dict[str, str]:
    """Render small arrow images used by QSS sub-controls into a temp directory."""
    from ui.icons import render_pixmap  # Local import avoids a circular dependency.

    asset_dir = Path(tempfile.gettempdir()) / "engauge_digitizer_qss"
    asset_dir.mkdir(parents=True, exist_ok=True)

    assets = {
        "chevron_muted": ("chevron_down", Theme.TEXT_MUTED, f"chevron_muted_{mode.value}.png"),
        "chevron_white": ("chevron_down", "#FFFFFF", "chevron_white.png"),
    }
    paths: dict[str, str] = {}
    for token, (icon_name, color, filename) in assets.items():
        target = asset_dir / filename
        render_pixmap(icon_name, color, 32).save(str(target), "PNG")
        paths[token] = target.as_posix()
    return paths


def build_stylesheet(mode: ThemeMode = ThemeMode.DARK) -> str:
    """Build the full application QSS string for ``mode``."""
    _set_theme_tokens(mode)
    tokens = _theme_tokens()
    tokens.update(_write_qss_assets(mode))
    return _QSS_TEMPLATE.substitute(tokens)


def _build_palette() -> QPalette:
    """Build a QPalette matching the currently active Theme tokens."""
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: Theme.WINDOW_BG,
        QPalette.ColorRole.WindowText: Theme.TEXT,
        QPalette.ColorRole.Base: Theme.SURFACE_BG,
        QPalette.ColorRole.AlternateBase: Theme.PANEL_BG,
        QPalette.ColorRole.Text: Theme.TEXT,
        QPalette.ColorRole.Button: Theme.SURFACE_BG,
        QPalette.ColorRole.ButtonText: Theme.TEXT,
        QPalette.ColorRole.Highlight: Theme.ACCENT,
        QPalette.ColorRole.HighlightedText: "#FFFFFF",
        QPalette.ColorRole.ToolTipBase: Theme.SURFACE_BG,
        QPalette.ColorRole.ToolTipText: Theme.TEXT,
        QPalette.ColorRole.PlaceholderText: Theme.TEXT_MUTED,
        QPalette.ColorRole.Mid: Theme.BORDER,
        QPalette.ColorRole.Dark: Theme.WINDOW_BG,
        QPalette.ColorRole.Light: Theme.BORDER_STRONG,
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))

    for role in (
        QPalette.ColorRole.Text,
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(Theme.TEXT_DISABLED))
    return palette


def apply_theme(app: QApplication, mode: ThemeMode = ThemeMode.DARK) -> None:
    """Apply Fusion style, palette, default font, and QSS for ``mode``."""
    stylesheet = build_stylesheet(mode)
    app.setStyle("Fusion")
    app.setPalette(_build_palette())
    app.setFont(QFont(Theme.UI_FONT_FAMILY, 9))
    app.setStyleSheet(stylesheet)

"""Application-wide constants, default settings, color palettes, and shortcuts."""

from __future__ import annotations

import logging

# Application metadata
APP_NAME: str = "Engauge Digitizer Clone"
APP_VERSION: str = "1.0.0"
WINDOW_TITLE: str = "Engauge Digitizer v1.0"
PROJECT_SCHEMA_VERSION: str = "1.0"
LOGGER_ROOT_NAME: str = "digitizer"

# High-contrast color palette assigned sequentially to newly created curves
CURVE_COLOR_PALETTE: tuple[str, ...] = (
    "#FF3B30",  # Red
    "#007AFF",  # Blue
    "#34C759",  # Green
    "#FF9500",  # Orange
    "#AF52DE",  # Purple
    "#00C7BE",  # Teal
    "#FF2D55",  # Pink
    "#FFCC00",  # Yellow
    "#5856D6",  # Indigo
    "#A2845E",  # Brown
)

DEFAULT_CURVE_NAME_PREFIX: str = "Curve"

# Calibration configuration
CALIBRATION_POINT_IDS: tuple[str, str, str] = ("P1", "P2", "P3")
CALIBRATION_MARKER_COLOR: str = "#F5A623"
CALIBRATION_MARKER_BORDER_COLOR: str = "#1C1C1E"

# Canvas interaction & rendering defaults
CANVAS_MIN_ZOOM: float = 0.05
CANVAS_MAX_ZOOM: float = 40.0
CANVAS_ZOOM_FACTOR: float = 1.15
POINT_MARKER_RADIUS_PX: float = 5.0
CALIBRATION_MARKER_RADIUS_PX: float = 7.0
SELECTED_MARKER_BORDER_COLOR: str = "#FFFFFF"
CROSSHAIR_COLOR: str = "#8FA3BF"
LOUPE_SIZE_PX: int = 120
LOUPE_MAGNIFICATION: float = 4.0

# Undo/Redo command history limit
MAX_HISTORY_SIZE: int = 200

# Default OpenCV HSV auto-trace parameters
DEFAULT_HUE_TOLERANCE: int = 12
DEFAULT_SAT_TOLERANCE: int = 50
DEFAULT_VAL_TOLERANCE: int = 50
DEFAULT_SAMPLE_STEP_PX: int = 10
DEFAULT_MIN_CONTOUR_AREA: int = 20

# Keyboard shortcuts (Qt key sequence strings)
SHORTCUTS: dict[str, str] = {
    "open_image": "Ctrl+O",
    "open_project": "Ctrl+Shift+O",
    "new_project": "Ctrl+N",
    "save_project": "Ctrl+S",
    "save_project_as": "Ctrl+Shift+S",
    "exit": "Ctrl+Q",
    "export_data": "Ctrl+E",
    "undo": "Ctrl+Z",
    "redo": "Ctrl+Y",
    "mode_select_pan": "1",
    "mode_calibrate": "2",
    "mode_add_point": "3",
    "mode_auto_trace": "4",
    "zoom_in": "Ctrl++",
    "zoom_out": "Ctrl+-",
    "zoom_fit": "Ctrl+0",
    "delete_selected": "Delete",
}

# File dialog filters and supported extensions
SUPPORTED_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
)
IMAGE_FILE_FILTER: str = (
    "Image Files (*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp);;All Files (*)"
)
PROJECT_FILE_FILTER: str = "Digitizer Project (*.digproj.json *.json);;All Files (*)"
EXPORT_FILE_FILTERS: dict[str, str] = {
    "csv": "CSV Files (*.csv)",
    "xlsx": "Excel Workbooks (*.xlsx)",
    "json": "JSON Files (*.json)",
}

# Logging defaults
DEFAULT_LOG_LEVEL: int = logging.INFO
LOG_FORMAT: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
LOG_DATE_FORMAT: str = "%Y-%m-%d %H:%M:%S"
LOG_DIR_NAME: str = "logs"
LOG_FILE_NAME: str = "digitizer.log"
LOG_MAX_BYTES: int = 5 * 1024 * 1024  # 5 MB
LOG_BACKUP_COUNT: int = 3

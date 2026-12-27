"""Application controller: the single bridge between business logic and the UI.

UI components never call ``core`` or ``services`` directly. They invoke the
controller's slots, and the controller notifies the UI through Qt signals.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QObject, pyqtSignal

import config
from core.commands import (
    AddCalibrationPointCommand,
    AddCurveCommand,
    AddPointCommand,
    BulkAddPointsCommand,
    Command,
    CommandManager,
    DeleteCurveCommand,
    DeletePointCommand,
    MovePointCommand,
    RenameCurveCommand,
    SortPointsByXCommand,
    UpdateCalibrationCommand,
)
from core.exceptions import CalibrationError, DigitizerError
from core.image_processing import ImageProcessor, sample_hsv_at_pixel
from core.math_engine import MathEngine
from core.models import (
    AppMode,
    AutoTraceSettings,
    AxisCalibration,
    CalibrationPoint,
    Curve,
    DataPoint,
    ProjectState,
    ScaleType,
)
from services.export_service import ExportService
from services.logger import get_logger
from services.project_service import ProjectService

logger = get_logger(__name__)

# Exceptions that represent recoverable user-facing failures.
_RECOVERABLE_ERRORS = (DigitizerError, KeyError, ValueError)


class AppController(QObject):
    """Owns the project state and coordinates engine, history, and services."""

    image_loaded = pyqtSignal(str)  # Image path, or "" when the canvas is cleared.
    mode_changed = pyqtSignal(object)  # AppMode
    calibration_updated = pyqtSignal(object)  # AxisCalibration
    curves_updated = pyqtSignal(list, object)  # curves, active_curve_id (str | None)
    history_changed = pyqtSignal(bool, bool)  # can_undo, can_redo
    cursor_coords_updated = pyqtSignal(float, float, object, object)  # px, py, dx, dy
    trace_color_picked = pyqtSignal(object)  # (h, s, v) OpenCV HSV tuple or None
    deskew_points_updated = pyqtSignal(list)  # list[tuple[float, float]]
    image_transform_changed = pyqtSignal(bool)  # can_reset_transform
    dirty_changed = pyqtSignal(bool)
    error_occurred = pyqtSignal(str)
    status_message = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._state = ProjectState()
        self._engine = MathEngine()
        self._history = CommandManager()
        self._image_processor = ImageProcessor()
        self._project_service = ProjectService()
        self._export_service = ExportService()

        self._image: np.ndarray | None = None
        self._original_image: np.ndarray | None = None
        self._image_transformed: bool = False
        self._deskew_points: list[tuple[float, float]] = []
        self._mode: AppMode = AppMode.SELECT_PAN
        self._trace_seed: tuple[int, int] | None = None
        self._trace_hsv: tuple[int, int, int] | None = None
        self._project_path: Path | None = None
        self._dirty = False

    # ------------------------------------------------------------------
    # Read-only properties for the UI
    # ------------------------------------------------------------------

    @property
    def mode(self) -> AppMode:
        return self._mode

    @property
    def image(self) -> np.ndarray | None:
        return self._image

    @property
    def image_path(self) -> str | None:
        return self._state.image_path if self._image is not None else None

    @property
    def project_path(self) -> Path | None:
        return self._project_path

    @property
    def is_dirty(self) -> bool:
        return self._dirty

    @property
    def can_reset_image_transform(self) -> bool:
        return self._image_transformed and self._original_image is not None

    @property
    def has_annotations(self) -> bool:
        """Return True if any calibration point or digitized curve point exists."""
        if self._state.calibration.points:
            return True
        return any(bool(curve.points) for curve in self._state.curves)

    @property
    def calibration(self) -> AxisCalibration:
        return self._state.calibration

    @property
    def curves(self) -> list[Curve]:
        return self._state.curves

    @property
    def active_curve(self) -> Curve | None:
        return self._state.get_active_curve()

    @property
    def undo_description(self) -> str | None:
        return self._history.undo_description

    @property
    def redo_description(self) -> str | None:
        return self._history.redo_description

    def initialize(self) -> None:
        """Emit the initial state so freshly connected views can render."""
        self.mode_changed.emit(self._mode)
        self.trace_color_picked.emit(self._trace_hsv)
        self.deskew_points_updated.emit([])
        self.image_transform_changed.emit(self.can_reset_image_transform)
        self._emit_state()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _emit_state(self) -> None:
        self.calibration_updated.emit(self._state.calibration)
        self.curves_updated.emit(self._state.curves, self._state.active_curve_id)
        self.history_changed.emit(self._history.can_undo, self._history.can_redo)

    def _set_dirty(self, dirty: bool) -> None:
        if self._dirty != dirty:
            self._dirty = dirty
            self.dirty_changed.emit(dirty)

    def _report_error(self, message: str) -> None:
        logger.warning(message)
        self.error_occurred.emit(message)

    def _execute(self, factory: Callable[[], Command]) -> bool:
        """Build and execute a command, reporting failures to the UI."""
        try:
            command = factory()
            self._history.execute(command)
        except _RECOVERABLE_ERRORS as exc:
            self._report_error(str(exc))
            self._emit_state()  # Re-sync widgets that may show optimistic values.
            return False
        self._set_dirty(True)
        self._emit_state()
        self.status_message.emit(command.description)
        return True

    def _make_point(self, pixel_x: float, pixel_y: float) -> DataPoint:
        """Create a DataPoint with data coordinates when calibration is available."""
        point = DataPoint(pixel_x=float(pixel_x), pixel_y=float(pixel_y))
        if self._engine.is_calibrated:
            try:
                point.data_x, point.data_y = self._engine.pixel_to_data(pixel_x, pixel_y)
            except CalibrationError:
                point.data_x = point.data_y = None
        return point

    def _next_curve_name(self) -> str:
        existing = {curve.name for curve in self._state.curves}
        index = 1
        while f"{config.DEFAULT_CURVE_NAME_PREFIX} {index}" in existing:
            index += 1
        return f"{config.DEFAULT_CURVE_NAME_PREFIX} {index}"

    def _next_curve_color(self) -> str:
        used = {curve.color.upper() for curve in self._state.curves}
        for color in config.CURVE_COLOR_PALETTE:
            if color.upper() not in used:
                return color
        return config.CURVE_COLOR_PALETTE[len(self._state.curves) % len(config.CURVE_COLOR_PALETTE)]

    def _ensure_active_curve(self) -> Curve | None:
        """Return the active curve, selecting or creating one if needed."""
        curve = self._state.get_active_curve()
        if curve is not None:
            return curve
        if self._state.curves:
            self._state.active_curve_id = self._state.curves[0].id
            return self._state.curves[0]
        if self.create_curve():
            return self._state.get_active_curve()
        return None

    def _reset_session(self, state: ProjectState, image: np.ndarray | None) -> None:
        """Replace the whole project session (state, image, engine, history)."""
        self._state = state
        self._image = image
        self._original_image = None if image is None else image.copy()
        self._image_transformed = False
        self._deskew_points.clear()
        self._history.clear()
        self._trace_seed = None
        self._trace_hsv = None
        self._engine.reset()
        if state.calibration.is_complete:
            try:
                self._engine.calibrate(state.calibration)
            except DigitizerError as exc:
                self._report_error(f"Stored calibration is invalid: {exc}")
        self._engine.recalculate_curves(state.curves)
        self.trace_color_picked.emit(None)
        self.deskew_points_updated.emit([])
        self.image_transform_changed.emit(False)

    # ------------------------------------------------------------------
    # Session / file slots
    # ------------------------------------------------------------------

    def new_project(self) -> None:
        """Discard the current session and start an empty project."""
        self._reset_session(ProjectState(), None)
        self._project_path = None
        self._set_dirty(False)
        self.image_loaded.emit("")
        self._emit_state()
        self.set_mode(AppMode.SELECT_PAN)
        self.status_message.emit("New project created.")

    def _start_image_session(self, image: np.ndarray, image_path: str | None) -> None:
        """Initialize a fresh digitization project session for a loaded BGR image."""
        state = ProjectState(image_path=image_path)
        default_curve = Curve(
            name=f"{config.DEFAULT_CURVE_NAME_PREFIX} 1",
            color=config.CURVE_COLOR_PALETTE[0],
        )
        state.curves.append(default_curve)
        state.active_curve_id = default_curve.id

        self._reset_session(state, image)
        self._project_path = None
        self._set_dirty(False)
        self.image_loaded.emit(image_path or "")
        self._emit_state()
        self.set_mode(AppMode.CALIBRATE_AXES)

    def load_image(self, path: str) -> bool:
        """Load a plot image from disk and start a new digitization project for it."""
        try:
            image = self._image_processor.load_image(path)
        except DigitizerError as exc:
            self._report_error(str(exc))
            return False

        resolved = str(Path(path).resolve())
        self._start_image_session(image, resolved)
        self.status_message.emit(
            "Image loaded. Click three reference points (P1, P2, P3) to calibrate the axes."
        )
        return True

    def load_image_array(self, image_bgr: np.ndarray) -> bool:
        """Load an in-memory BGR uint8 image (e.g., pasted from clipboard)."""
        if (
            not isinstance(image_bgr, np.ndarray)
            or image_bgr.size == 0
            or image_bgr.ndim != 3
            or image_bgr.shape[2] != 3
            or image_bgr.dtype != np.uint8
        ):
            self._report_error("Clipboard data is not a valid 3-channel image.")
            return False

        self._start_image_session(np.ascontiguousarray(image_bgr), None)
        self.status_message.emit(
            "Image pasted from clipboard. Click three reference points (P1, P2, P3) to calibrate the axes."
        )
        return True

    def save_project(self, path: str | None = None) -> bool:
        """Save the project to ``path`` (or the current project path)."""
        target = Path(path) if path else self._project_path
        if target is None:
            self._report_error("No project file path specified.")
            return False
        try:
            written = self._project_service.save_project(self._state, target)
        except DigitizerError as exc:
            self._report_error(str(exc))
            return False
        self._project_path = written
        self._set_dirty(False)
        self.status_message.emit(f"Project saved to '{written.name}'.")
        return True

    def load_project(self, path: str) -> bool:
        """Load a project file and its referenced image."""
        try:
            state = self._project_service.load_project(path)
        except (DigitizerError, OSError, ValueError) as exc:
            self._report_error(str(exc))
            return False

        project_file = Path(path)
        image: np.ndarray | None = None
        image_missing = False

        if state.image_path:
            try:
                image_path = Path(state.image_path)
                if not image_path.is_absolute():
                    image_path = project_file.resolve().parent / image_path
                elif not image_path.is_file():
                    # Fallback: check next to the project file if the folder was moved.
                    sibling = project_file.resolve().parent / image_path.name
                    if sibling.is_file():
                        image_path = sibling
                image = self._image_processor.load_image(image_path)
                state.image_path = str(image_path.resolve())
            except (DigitizerError, OSError, ValueError) as exc:
                image_missing = True
                self._report_error(
                    f"Project loaded, but its referenced image could not be opened:\n{exc}"
                )

        self._reset_session(state, image)
        self._project_path = project_file
        self._set_dirty(False)
        self.image_loaded.emit(state.image_path if image is not None else "")
        self._emit_state()
        self.set_mode(AppMode.SELECT_PAN)
        if image_missing:
            self.status_message.emit(
                f"Project '{project_file.name}' loaded (referenced image not found)."
            )
        else:
            self.status_message.emit(f"Project '{project_file.name}' loaded.")
        return True

    def export_data(self, path: str, fmt: str) -> bool:
        """Export all curves to ``path`` in ``fmt`` ("csv", "xlsx", or "json")."""
        try:
            written = self._export_service.export_data(self._state.curves, path, fmt)
        except DigitizerError as exc:
            self._report_error(str(exc))
            return False
        note = "" if self._engine.is_calibrated else " (axes not calibrated: data columns are empty)"
        self.status_message.emit(f"Exported data to '{written.name}'{note}.")
        return True

    # ------------------------------------------------------------------
    # Mode & cursor slots
    # ------------------------------------------------------------------

    def set_mode(self, mode: AppMode) -> None:
        """Switch the interactive canvas mode."""
        if self._mode is AppMode.PERSPECTIVE_DESKEW and mode is not AppMode.PERSPECTIVE_DESKEW:
            self.clear_deskew_points()
        self._mode = mode
        self.mode_changed.emit(mode)
        if self._image is None and mode is not AppMode.SELECT_PAN:
            self.status_message.emit("Open an image first (File \u2192 Open Image).")

    # ------------------------------------------------------------------
    # Image geometry transforms (rotate 90 / 4-point perspective deskew)
    # ------------------------------------------------------------------

    def _apply_image_transform(
        self, new_image: np.ndarray, *, transformed: bool, message: str
    ) -> None:
        """Replace active image after rotation/deskew/reset and clear stale coordinates."""
        self._image = new_image
        self._image_transformed = transformed
        self._deskew_points.clear()
        self._trace_seed = None
        self._trace_hsv = None
        self._history.clear()
        self._engine.reset()

        self._state.calibration = AxisCalibration(
            points=[],
            x_scale=self._state.calibration.x_scale,
            y_scale=self._state.calibration.y_scale,
        )
        for curve in self._state.curves:
            curve.points.clear()

        self.trace_color_picked.emit(None)
        self.deskew_points_updated.emit([])
        self.image_transform_changed.emit(self.can_reset_image_transform)
        self.image_loaded.emit(self._state.image_path or "")
        self._emit_state()
        self._set_dirty(transformed)
        self.set_mode(AppMode.CALIBRATE_AXES if transformed else AppMode.SELECT_PAN)
        self.status_message.emit(message)

    def rotate_image(self, clockwise: bool = True) -> bool:
        """Rotate the active image by 90 degrees clockwise or counter-clockwise."""
        if self._image is None:
            self._report_error("Open an image before rotating.")
            return False
        try:
            rotated = self._image_processor.rotate_90(self._image, clockwise=clockwise)
        except DigitizerError as exc:
            self._report_error(str(exc))
            return False
        direction = "clockwise" if clockwise else "counter-clockwise"
        self._apply_image_transform(
            rotated, transformed=True, message=f"Image rotated 90\u00b0 {direction}."
        )
        return True

    def clear_deskew_points(self) -> None:
        """Clear any in-progress 4-point perspective deskew corner selections."""
        if self._deskew_points:
            self._deskew_points.clear()
            self.deskew_points_updated.emit([])

    def add_deskew_corner(self, pixel_x: float, pixel_y: float) -> bool:
        """Record a perspective deskew corner; apply deskew automatically on the 4th click."""
        if self._image is None:
            self._report_error("Open an image before running perspective deskew.")
            return False

        self._deskew_points.append((float(pixel_x), float(pixel_y)))
        count = len(self._deskew_points)
        if count < 4:
            self.deskew_points_updated.emit(list(self._deskew_points))
            self.status_message.emit(f"Perspective deskew corner {count}/4 selected.")
            return True

        corners = list(self._deskew_points)
        try:
            warped = self._image_processor.perspective_deskew(self._image, corners)
        except DigitizerError as exc:
            self._deskew_points.clear()
            self.deskew_points_updated.emit([])
            self._report_error(str(exc))
            return False

        self._apply_image_transform(
            warped, transformed=True, message="4-point perspective deskew applied."
        )
        return True

    def reset_image_transform(self) -> bool:
        """Restore the original unmodified image before any rotation or deskew."""
        if self._original_image is None or not self._image_transformed:
            return False
        self._apply_image_transform(
            self._original_image.copy(),
            transformed=False,
            message="Image restored to original.",
        )
        return True

    def update_cursor(self, pixel_x: float, pixel_y: float) -> None:
        """Convert the cursor position to data coordinates for the status bar."""
        data_x: float | None = None
        data_y: float | None = None
        if self._engine.is_calibrated:
            try:
                data_x, data_y = self._engine.pixel_to_data(pixel_x, pixel_y)
            except CalibrationError:
                data_x = data_y = None
        self.cursor_coords_updated.emit(pixel_x, pixel_y, data_x, data_y)

    # ------------------------------------------------------------------
    # Calibration slots
    # ------------------------------------------------------------------

    def next_calibration_point_id(self) -> str | None:
        """Return the first unused calibration point id, or None if all are set."""
        used = {point.id for point in self._state.calibration.points}
        for point_id in config.CALIBRATION_POINT_IDS:
            if point_id not in used:
                return point_id
        return None

    def add_calibration_point(
        self,
        pixel_x: float,
        pixel_y: float,
        data_x: float,
        data_y: float,
        point_id: str | None = None,
    ) -> bool:
        """Add or replace a calibration reference point."""
        target_id = point_id or self.next_calibration_point_id()
        if target_id is None:
            self._report_error("All three calibration points are set; choose a point to replace.")
            return False

        was_complete = self._state.calibration.is_complete
        point = CalibrationPoint(target_id, float(pixel_x), float(pixel_y), float(data_x), float(data_y))
        ok = self._execute(lambda: AddCalibrationPointCommand(self._state, point, self._engine))
        if ok and self._state.calibration.is_complete:
            self.status_message.emit("Axes calibrated. Data coordinates are now available.")
            if not was_complete:
                self.set_mode(AppMode.ADD_POINT)
        return ok

    def set_axis_scales(self, x_scale: ScaleType, y_scale: ScaleType) -> bool:
        """Change the X/Y axis scale types (undoable)."""
        current = self._state.calibration
        if current.x_scale is x_scale and current.y_scale is y_scale:
            return True
        updated = copy.deepcopy(current)
        updated.x_scale = x_scale
        updated.y_scale = y_scale
        return self._execute(
            lambda: UpdateCalibrationCommand(
                self._state, updated, self._engine, action_label="Change Axis Scales"
            )
        )

    def clear_calibration(self) -> bool:
        """Remove all calibration points (undoable)."""
        current = self._state.calibration
        if not current.points:
            return True
        cleared = AxisCalibration(points=[], x_scale=current.x_scale, y_scale=current.y_scale)
        return self._execute(
            lambda: UpdateCalibrationCommand(
                self._state, cleared, self._engine, action_label="Clear Calibration"
            )
        )

    def move_calibration_point(
        self, point_id: str, new_px: float, new_py: float
    ) -> bool:
        """Move an existing calibration point (P1/P2/P3) to new pixel coordinates (undoable)."""
        updated = copy.deepcopy(self._state.calibration)
        target = next((pt for pt in updated.points if pt.id == point_id), None)
        if target is None:
            return False
        target.pixel_x = float(new_px)
        target.pixel_y = float(new_py)
        return self._execute(
            lambda: UpdateCalibrationCommand(
                self._state,
                updated,
                self._engine,
                action_label=f"Move Calibration Point {point_id}",
            )
        )

    # ------------------------------------------------------------------
    # Point slots
    # ------------------------------------------------------------------

    def add_point(self, pixel_x: float, pixel_y: float) -> bool:
        """Add a point to the active curve (creating a curve if none exists)."""
        if self._image is None:
            self._report_error("Open an image before adding points.")
            return False
        curve = self._ensure_active_curve()
        if curve is None:
            return False
        curve.visible = True
        point = self._make_point(pixel_x, pixel_y)
        return self._execute(lambda: AddPointCommand(self._state, curve.id, point))

    def move_point(self, curve_id: str, point_id: str, new_px: float, new_py: float) -> bool:
        return self._execute(
            lambda: MovePointCommand(self._state, curve_id, point_id, new_px, new_py, self._engine)
        )

    def delete_point(self, curve_id: str, point_id: str) -> bool:
        return self._execute(lambda: DeletePointCommand(self._state, curve_id, point_id))

    def sort_curve_points_by_x(self, curve_id: str | None = None) -> bool:
        """Sort points in the specified (or active) curve by ascending X (undoable)."""
        curve = (
            self._state.get_curve(curve_id)
            if curve_id is not None
            else self._state.get_active_curve()
        )
        if curve is None or len(curve.points) < 2:
            self.status_message.emit("At least 2 points are required to sort.")
            return False

        use_data_x = self._engine.is_calibrated and all(
            pt.data_x is not None for pt in curve.points
        )
        key_fn = (
            (lambda pt: (float(pt.data_x), pt.pixel_x))  # type: ignore[arg-type]
            if use_data_x
            else (lambda pt: pt.pixel_x)
        )
        sorted_ids = [pt.id for pt in sorted(curve.points, key=key_fn)]
        if sorted_ids == [pt.id for pt in curve.points]:
            self.status_message.emit("Points are already sorted by X.")
            return True

        return self._execute(
            lambda: SortPointsByXCommand(self._state, curve.id, use_data_x=use_data_x)
        )

    # ------------------------------------------------------------------
    # Curve slots
    # ------------------------------------------------------------------

    def create_curve(self, name: str | None = None, color: str | None = None) -> bool:
        """Create a new curve and make it active."""
        curve = Curve(
            name=(name or "").strip() or self._next_curve_name(),
            color=color or self._next_curve_color(),
        )
        return self._execute(lambda: AddCurveCommand(self._state, curve))

    def rename_curve(self, curve_id: str, new_name: str) -> bool:
        return self._execute(lambda: RenameCurveCommand(self._state, curve_id, new_name))

    def delete_curve(self, curve_id: str) -> bool:
        return self._execute(lambda: DeleteCurveCommand(self._state, curve_id))

    def select_curve(self, curve_id: str) -> None:
        """Make the given curve the target for new points."""
        if self._state.get_curve(curve_id) is None or self._state.active_curve_id == curve_id:
            return
        self._state.active_curve_id = curve_id
        self._set_dirty(True)
        self.curves_updated.emit(self._state.curves, self._state.active_curve_id)

    def toggle_curve_visibility(self, curve_id: str, visible: bool) -> None:
        curve = self._state.get_curve(curve_id)
        if curve is None or curve.visible == visible:
            return
        curve.visible = visible
        self._set_dirty(True)
        self.curves_updated.emit(self._state.curves, self._state.active_curve_id)

    # ------------------------------------------------------------------
    # Auto-trace slots
    # ------------------------------------------------------------------

    def pick_trace_color(self, pixel_x: int, pixel_y: int) -> bool:
        """Sample the curve color at a pixel and store it as the auto-trace seed."""
        if self._image is None:
            self._report_error("Open an image before picking a color.")
            return False
        try:
            hsv = sample_hsv_at_pixel(self._image, int(pixel_x), int(pixel_y))
        except DigitizerError as exc:
            self._report_error(str(exc))
            return False
        self._trace_seed = (int(pixel_x), int(pixel_y))
        self._trace_hsv = hsv
        self.trace_color_picked.emit(hsv)
        self.status_message.emit("Curve color picked. Adjust tolerances and click 'Run Auto-Trace'.")
        return True

    def run_auto_trace(self, settings: AutoTraceSettings, remove_grid_lines: bool = True) -> bool:
        """Trace the picked curve color and add the points to the active curve."""
        if self._image is None:
            self._report_error("Open an image before running auto-trace.")
            return False
        if self._trace_seed is None:
            self._report_error("Pick the curve color on the canvas first (Auto-Trace mode).")
            return False

        seed_x, seed_y = self._trace_seed
        try:
            pixels = self._image_processor.auto_trace(
                self._image, seed_x, seed_y, settings, remove_grid_lines=remove_grid_lines
            )
        except DigitizerError as exc:
            self._report_error(str(exc))
            return False

        curve = self._ensure_active_curve()
        if curve is None:
            return False
        curve.visible = True
        points = [self._make_point(x, y) for x, y in pixels]
        ok = self._execute(lambda: BulkAddPointsCommand(self._state, curve.id, points))
        if ok:
            self.status_message.emit(f"Auto-trace added {len(points)} points to '{curve.name}'.")
        return ok

    # ------------------------------------------------------------------
    # History slots
    # ------------------------------------------------------------------

    def undo(self) -> None:
        self._step_history(self._history.undo, "Undo")

    def redo(self) -> None:
        self._step_history(self._history.redo, "Redo")

    def _step_history(self, step: Callable[[], Command | None], label: str) -> None:
        try:
            command = step()
        except _RECOVERABLE_ERRORS as exc:
            self._report_error(f"{label} failed: {exc}")
            command = None
        if command is not None:
            self._set_dirty(True)
            self.status_message.emit(f"{label}: {command.description}")
        self._emit_state()

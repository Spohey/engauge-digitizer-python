"""Undo/Redo Command Pattern implementation for project state mutations."""

from __future__ import annotations

import copy
from abc import ABC, abstractmethod
from collections.abc import Sequence

from config import MAX_HISTORY_SIZE
from core.math_engine import MathEngine
from core.models import AxisCalibration, CalibrationPoint, Curve, DataPoint, ProjectState
from services.logger import get_logger

logger = get_logger(__name__)


class Command(ABC):
    """Abstract base class for reversible state-modifying commands."""

    @property
    @abstractmethod
    def description(self) -> str:
        """Short human-readable label describing the action (for UI/logs)."""

    @abstractmethod
    def execute(self) -> None:
        """Apply the command to the target state."""

    @abstractmethod
    def undo(self) -> None:
        """Revert the command and restore the previous state."""


class CommandManager:
    """Manages bounded Undo and Redo stacks for executed commands."""

    def __init__(self, max_history: int = MAX_HISTORY_SIZE) -> None:
        if max_history < 1:
            raise ValueError("max_history must be at least 1.")
        self._max_history: int = max_history
        self._undo_stack: list[Command] = []
        self._redo_stack: list[Command] = []

    @property
    def can_undo(self) -> bool:
        """Return True if at least one command can be undone."""
        return bool(self._undo_stack)

    @property
    def can_redo(self) -> bool:
        """Return True if at least one command can be redone."""
        return bool(self._redo_stack)

    @property
    def undo_description(self) -> str | None:
        """Return the description of the next command to undo, or None."""
        return self._undo_stack[-1].description if self._undo_stack else None

    @property
    def redo_description(self) -> str | None:
        """Return the description of the next command to redo, or None."""
        return self._redo_stack[-1].description if self._redo_stack else None

    def execute(self, command: Command) -> None:
        """Execute a command and push it onto the undo stack.

        If ``command.execute()`` raises an exception, the history stacks remain
        unchanged. Successful execution clears the redo stack.
        """
        command.execute()
        self._undo_stack.append(command)
        if len(self._undo_stack) > self._max_history:
            self._undo_stack.pop(0)
        self._redo_stack.clear()
        logger.debug("Executed command: %s", command.description)

    def undo(self) -> Command | None:
        """Undo the most recently executed command and move it to the redo stack."""
        if not self._undo_stack:
            return None
        command = self._undo_stack.pop()
        command.undo()
        self._redo_stack.append(command)
        logger.debug("Undid command: %s", command.description)
        return command

    def redo(self) -> Command | None:
        """Re-execute the most recently undone command and move it to the undo stack."""
        if not self._redo_stack:
            return None
        command = self._redo_stack.pop()
        command.execute()
        self._undo_stack.append(command)
        logger.debug("Redid command: %s", command.description)
        return command

    def clear(self) -> None:
        """Discard all undo and redo history."""
        self._undo_stack.clear()
        self._redo_stack.clear()


# Alias kept for compatibility with architecture references to CommandHistory.
CommandHistory = CommandManager


def _require_curve(project_state: ProjectState, curve_id: str) -> Curve:
    """Return the curve matching curve_id or raise KeyError."""
    curve = project_state.get_curve(curve_id)
    if curve is None:
        raise KeyError(f"Curve with id '{curve_id}' not found.")
    return curve


def _sync_calibration_with_engine(
    project_state: ProjectState,
    math_engine: MathEngine | None,
) -> None:
    """Apply project_state.calibration to math_engine and recalculate all curves."""
    if math_engine is None:
        return
    if project_state.calibration.is_complete:
        math_engine.calibrate(project_state.calibration)
    else:
        math_engine.reset()
    math_engine.recalculate_curves(project_state.curves)


class AddPointCommand(Command):
    """Append a single digitized DataPoint to a curve."""

    def __init__(
        self,
        project_state: ProjectState,
        curve_id: str,
        point: DataPoint,
    ) -> None:
        self._state = project_state
        self._curve_id = curve_id
        self._point = point

    @property
    def description(self) -> str:
        return "Add Point"

    def execute(self) -> None:
        curve = _require_curve(self._state, self._curve_id)
        curve.points.append(self._point)

    def undo(self) -> None:
        curve = _require_curve(self._state, self._curve_id)
        curve.points = [pt for pt in curve.points if pt.id != self._point.id]


class BulkAddPointsCommand(Command):
    """Append multiple DataPoints to a curve as a single undoable operation (e.g., auto-trace)."""

    def __init__(
        self,
        project_state: ProjectState,
        curve_id: str,
        points: Sequence[DataPoint],
    ) -> None:
        self._state = project_state
        self._curve_id = curve_id
        self._points: list[DataPoint] = list(points)
        self._point_ids: set[str] = {pt.id for pt in self._points}

    @property
    def description(self) -> str:
        return f"Add {len(self._points)} Points"

    def execute(self) -> None:
        curve = _require_curve(self._state, self._curve_id)
        curve.points.extend(self._points)

    def undo(self) -> None:
        curve = _require_curve(self._state, self._curve_id)
        curve.points = [pt for pt in curve.points if pt.id not in self._point_ids]


class MovePointCommand(Command):
    """Move an existing DataPoint to new pixel coordinates and update its data coordinates."""

    def __init__(
        self,
        project_state: ProjectState,
        curve_id: str,
        point_id: str,
        new_pixel_x: float,
        new_pixel_y: float,
        math_engine: MathEngine | None = None,
    ) -> None:
        self._state = project_state
        self._curve_id = curve_id
        self._point_id = point_id
        self._new_pixel_x = float(new_pixel_x)
        self._new_pixel_y = float(new_pixel_y)
        self._math_engine = math_engine

        self._old_pixel_x: float | None = None
        self._old_pixel_y: float | None = None
        self._old_data_x: float | None = None
        self._old_data_y: float | None = None

    @property
    def description(self) -> str:
        return "Move Point"

    def _find_point(self) -> DataPoint:
        curve = _require_curve(self._state, self._curve_id)
        for point in curve.points:
            if point.id == self._point_id:
                return point
        raise KeyError(
            f"Point with id '{self._point_id}' not found in curve '{self._curve_id}'."
        )

    def execute(self) -> None:
        point = self._find_point()
        if self._old_pixel_x is None:
            self._old_pixel_x = point.pixel_x
            self._old_pixel_y = point.pixel_y
            self._old_data_x = point.data_x
            self._old_data_y = point.data_y

        point.pixel_x = self._new_pixel_x
        point.pixel_y = self._new_pixel_y

        if self._math_engine is not None:
            self._math_engine.recalculate_point(point)
        else:
            point.data_x = None
            point.data_y = None

    def undo(self) -> None:
        if self._old_pixel_x is None or self._old_pixel_y is None:
            return
        point = self._find_point()
        point.pixel_x = self._old_pixel_x
        point.pixel_y = self._old_pixel_y
        if self._math_engine is not None and self._math_engine.is_calibrated:
            self._math_engine.recalculate_point(point)
        else:
            point.data_x = self._old_data_x
            point.data_y = self._old_data_y


class DeletePointCommand(Command):
    """Remove a DataPoint from a curve and restore it at its original index on undo."""

    def __init__(
        self,
        project_state: ProjectState,
        curve_id: str,
        point_id: str,
    ) -> None:
        self._state = project_state
        self._curve_id = curve_id
        self._point_id = point_id
        self._removed_point: DataPoint | None = None
        self._removed_index: int | None = None

    @property
    def description(self) -> str:
        return "Delete Point"

    def execute(self) -> None:
        curve = _require_curve(self._state, self._curve_id)
        for index, point in enumerate(curve.points):
            if point.id == self._point_id:
                self._removed_point = curve.points.pop(index)
                self._removed_index = index
                return
        raise KeyError(
            f"Point with id '{self._point_id}' not found in curve '{self._curve_id}'."
        )

    def undo(self) -> None:
        if self._removed_point is None or self._removed_index is None:
            return
        curve = _require_curve(self._state, self._curve_id)
        insert_at = min(self._removed_index, len(curve.points))
        curve.points.insert(insert_at, self._removed_point)


class SortPointsByXCommand(Command):
    """Sort a curve's points in ascending order by data X (or pixel X if uncalibrated)."""

    def __init__(
        self,
        project_state: ProjectState,
        curve_id: str,
        use_data_x: bool = True,
    ) -> None:
        self._state = project_state
        self._curve_id = curve_id
        self._use_data_x = use_data_x
        self._previous_order: list[DataPoint] | None = None

    @property
    def description(self) -> str:
        return "Sort Points by X"

    def execute(self) -> None:
        curve = _require_curve(self._state, self._curve_id)
        if self._previous_order is None:
            self._previous_order = list(curve.points)

        use_data = self._use_data_x and all(
            pt.data_x is not None for pt in curve.points
        )
        if use_data:
            curve.points.sort(key=lambda pt: (float(pt.data_x), pt.pixel_x))  # type: ignore[arg-type]
        else:
            curve.points.sort(key=lambda pt: pt.pixel_x)

    def undo(self) -> None:
        if self._previous_order is None:
            return
        curve = _require_curve(self._state, self._curve_id)
        curve.points = list(self._previous_order)


class AddCurveCommand(Command):
    """Add a new Curve to the project and optionally make it the active curve."""

    def __init__(
        self,
        project_state: ProjectState,
        curve: Curve,
        set_active: bool = True,
    ) -> None:
        self._state = project_state
        self._curve = curve
        self._set_active = set_active
        self._previous_active_id: str | None = None

    @property
    def description(self) -> str:
        return f"Add Curve '{self._curve.name}'"

    def execute(self) -> None:
        self._previous_active_id = self._state.active_curve_id
        self._state.curves.append(self._curve)
        if self._set_active:
            self._state.active_curve_id = self._curve.id

    def undo(self) -> None:
        self._state.curves = [
            c for c in self._state.curves if c.id != self._curve.id
        ]
        self._state.active_curve_id = self._previous_active_id


class DeleteCurveCommand(Command):
    """Delete a Curve from the project and restore its position and selection on undo."""

    def __init__(self, project_state: ProjectState, curve_id: str) -> None:
        self._state = project_state
        self._curve_id = curve_id
        self._removed_curve: Curve | None = None
        self._removed_index: int | None = None
        self._previous_active_id: str | None = None

    @property
    def description(self) -> str:
        name = self._removed_curve.name if self._removed_curve else self._curve_id
        return f"Delete Curve '{name}'"

    def execute(self) -> None:
        self._previous_active_id = self._state.active_curve_id
        for index, curve in enumerate(self._state.curves):
            if curve.id == self._curve_id:
                self._removed_curve = self._state.curves.pop(index)
                self._removed_index = index
                break
        else:
            raise KeyError(f"Curve with id '{self._curve_id}' not found.")

        if self._state.active_curve_id == self._curve_id:
            if self._state.curves:
                fallback_index = min(self._removed_index, len(self._state.curves) - 1)
                self._state.active_curve_id = self._state.curves[fallback_index].id
            else:
                self._state.active_curve_id = None

    def undo(self) -> None:
        if self._removed_curve is None or self._removed_index is None:
            return
        insert_at = min(self._removed_index, len(self._state.curves))
        self._state.curves.insert(insert_at, self._removed_curve)
        self._state.active_curve_id = self._previous_active_id


class RenameCurveCommand(Command):
    """Rename an existing Curve."""

    def __init__(
        self,
        project_state: ProjectState,
        curve_id: str,
        new_name: str,
    ) -> None:
        cleaned = new_name.strip()
        if not cleaned:
            raise ValueError("Curve name cannot be empty.")
        self._state = project_state
        self._curve_id = curve_id
        self._new_name = cleaned
        self._old_name: str | None = None

    @property
    def description(self) -> str:
        return f"Rename Curve to '{self._new_name}'"

    def execute(self) -> None:
        curve = _require_curve(self._state, self._curve_id)
        if self._old_name is None:
            self._old_name = curve.name
        curve.name = self._new_name

    def undo(self) -> None:
        if self._old_name is None:
            return
        curve = _require_curve(self._state, self._curve_id)
        curve.name = self._old_name


class UpdateCalibrationCommand(Command):
    """Replace the project's AxisCalibration and resynchronize MathEngine and curves.

    If ``math_engine.calibrate(...)`` fails (for example due to collinear points or
    non-positive log10 values), the previous calibration state is restored before
    propagating the exception.
    """

    def __init__(
        self,
        project_state: ProjectState,
        new_calibration: AxisCalibration,
        math_engine: MathEngine | None = None,
        action_label: str = "Update Calibration",
    ) -> None:
        self._state = project_state
        self._new_calibration = copy.deepcopy(new_calibration)
        self._old_calibration: AxisCalibration | None = None
        self._math_engine = math_engine
        self._action_label = action_label

    @property
    def description(self) -> str:
        return self._action_label

    def execute(self) -> None:
        if self._old_calibration is None:
            self._old_calibration = copy.deepcopy(self._state.calibration)

        previous = self._state.calibration
        self._state.calibration = copy.deepcopy(self._new_calibration)
        try:
            _sync_calibration_with_engine(self._state, self._math_engine)
        except Exception:
            # Roll back to previous calibration so failed updates never leave corrupt state.
            self._state.calibration = previous
            raise

    def undo(self) -> None:
        if self._old_calibration is None:
            return
        self._state.calibration = copy.deepcopy(self._old_calibration)
        _sync_calibration_with_engine(self._state, self._math_engine)


class AddCalibrationPointCommand(UpdateCalibrationCommand):
    """Add or replace a single CalibrationPoint (P1, P2, or P3) in AxisCalibration."""

    def __init__(
        self,
        project_state: ProjectState,
        point: CalibrationPoint,
        math_engine: MathEngine | None = None,
    ) -> None:
        updated = copy.deepcopy(project_state.calibration)
        replaced = False
        for index, existing in enumerate(updated.points):
            if existing.id == point.id:
                updated.points[index] = copy.deepcopy(point)
                replaced = True
                break

        if not replaced:
            if len(updated.points) >= 3:
                raise ValueError(
                    "Axis calibration already has 3 points; specify an existing point "
                    "ID (P1, P2, or P3) to replace it."
                )
            updated.points.append(copy.deepcopy(point))

        super().__init__(
            project_state=project_state,
            new_calibration=updated,
            math_engine=math_engine,
            action_label=f"Set Calibration Point {point.id}",
        )

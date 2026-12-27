"""UI-independent domain models and serialization logic."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import uuid4

from config import (
    DEFAULT_HUE_TOLERANCE,
    DEFAULT_MIN_CONTOUR_AREA,
    DEFAULT_SAMPLE_STEP_PX,
    DEFAULT_SAT_TOLERANCE,
    DEFAULT_VAL_TOLERANCE,
    PROJECT_SCHEMA_VERSION,
)


class ScaleType(str, Enum):
    """Supported coordinate axis scale types."""

    LINEAR = "linear"
    LOG10 = "log10"


class AppMode(str, Enum):
    """Interactive canvas operating modes."""

    SELECT_PAN = "select_pan"
    CALIBRATE_AXES = "calibrate_axes"
    ADD_POINT = "add_point"
    AUTO_TRACE = "auto_trace"
    PERSPECTIVE_DESKEW = "perspective_deskew"


@dataclass
class CalibrationPoint:
    """Mapping between a pixel coordinate on the image and a known axis data value."""

    id: str
    pixel_x: float
    pixel_y: float
    data_x: float
    data_y: float

    def to_dict(self) -> dict[str, Any]:
        """Serialize the calibration point to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "pixel_x": float(self.pixel_x),
            "pixel_y": float(self.pixel_y),
            "data_x": float(self.data_x),
            "data_y": float(self.data_y),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CalibrationPoint:
        """Deserialize a calibration point from a dictionary."""
        return cls(
            id=str(data["id"]),
            pixel_x=float(data["pixel_x"]),
            pixel_y=float(data["pixel_y"]),
            data_x=float(data["data_x"]),
            data_y=float(data["data_y"]),
        )


@dataclass
class AxisCalibration:
    """Three-point axis calibration state and axis scale configuration."""

    points: list[CalibrationPoint] = field(default_factory=list)
    x_scale: ScaleType = ScaleType.LINEAR
    y_scale: ScaleType = ScaleType.LINEAR

    @property
    def is_complete(self) -> bool:
        """Return True when all three calibration points have been defined."""
        return len(self.points) == 3

    def to_dict(self) -> dict[str, Any]:
        """Serialize axis calibration to a JSON-compatible dictionary."""
        return {
            "points": [point.to_dict() for point in self.points],
            "x_scale": self.x_scale.value,
            "y_scale": self.y_scale.value,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AxisCalibration:
        """Deserialize axis calibration from a dictionary."""
        raw_points = data.get("points", [])
        if not isinstance(raw_points, list):
            raise ValueError("'points' must be a list of calibration points.")
        if len(raw_points) > 3:
            raise ValueError("Axis calibration accepts at most 3 calibration points.")

        return cls(
            points=[CalibrationPoint.from_dict(item) for item in raw_points],
            x_scale=ScaleType(data.get("x_scale", ScaleType.LINEAR.value)),
            y_scale=ScaleType(data.get("y_scale", ScaleType.LINEAR.value)),
        )


@dataclass
class DataPoint:
    """A digitized point on a curve in pixel and optionally transformed data coordinates."""

    pixel_x: float
    pixel_y: float
    data_x: float | None = None
    data_y: float | None = None
    id: str = field(default_factory=lambda: str(uuid4()))

    def to_dict(self) -> dict[str, Any]:
        """Serialize the data point to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "pixel_x": float(self.pixel_x),
            "pixel_y": float(self.pixel_y),
            "data_x": None if self.data_x is None else float(self.data_x),
            "data_y": None if self.data_y is None else float(self.data_y),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DataPoint:
        """Deserialize a data point from a dictionary."""
        raw_dx = data.get("data_x")
        raw_dy = data.get("data_y")
        return cls(
            id=str(data.get("id") or uuid4()),
            pixel_x=float(data["pixel_x"]),
            pixel_y=float(data["pixel_y"]),
            data_x=None if raw_dx is None else float(raw_dx),
            data_y=None if raw_dy is None else float(raw_dy),
        )


@dataclass
class Curve:
    """A named collection of digitized data points rendered in a distinct color."""

    name: str
    color: str
    visible: bool = True
    points: list[DataPoint] = field(default_factory=list)
    id: str = field(default_factory=lambda: str(uuid4()))

    def to_dict(self) -> dict[str, Any]:
        """Serialize the curve and all of its points to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "name": self.name,
            "color": self.color,
            "visible": bool(self.visible),
            "points": [point.to_dict() for point in self.points],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Curve:
        """Deserialize a curve from a dictionary."""
        raw_points = data.get("points", [])
        if not isinstance(raw_points, list):
            raise ValueError("'points' must be a list of data points.")

        return cls(
            id=str(data.get("id") or uuid4()),
            name=str(data["name"]),
            color=str(data["color"]),
            visible=bool(data.get("visible", True)),
            points=[DataPoint.from_dict(item) for item in raw_points],
        )


@dataclass
class AutoTraceSettings:
    """Parameters controlling HSV color segmentation and curve centerline sampling."""

    hue_tolerance: int = DEFAULT_HUE_TOLERANCE
    sat_tolerance: int = DEFAULT_SAT_TOLERANCE
    val_tolerance: int = DEFAULT_VAL_TOLERANCE
    sample_step_px: int = DEFAULT_SAMPLE_STEP_PX
    min_contour_area: int = DEFAULT_MIN_CONTOUR_AREA

    def to_dict(self) -> dict[str, Any]:
        """Serialize auto-trace settings to a JSON-compatible dictionary."""
        return {
            "hue_tolerance": int(self.hue_tolerance),
            "sat_tolerance": int(self.sat_tolerance),
            "val_tolerance": int(self.val_tolerance),
            "sample_step_px": int(self.sample_step_px),
            "min_contour_area": int(self.min_contour_area),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AutoTraceSettings:
        """Deserialize auto-trace settings from a dictionary."""
        return cls(
            hue_tolerance=int(data.get("hue_tolerance", DEFAULT_HUE_TOLERANCE)),
            sat_tolerance=int(data.get("sat_tolerance", DEFAULT_SAT_TOLERANCE)),
            val_tolerance=int(data.get("val_tolerance", DEFAULT_VAL_TOLERANCE)),
            sample_step_px=int(data.get("sample_step_px", DEFAULT_SAMPLE_STEP_PX)),
            min_contour_area=int(data.get("min_contour_area", DEFAULT_MIN_CONTOUR_AREA)),
        )


@dataclass
class ProjectState:
    """Top-level serializable state of a digitization project."""

    image_path: str | None = None
    calibration: AxisCalibration = field(default_factory=AxisCalibration)
    curves: list[Curve] = field(default_factory=list)
    active_curve_id: str | None = None
    version: str = PROJECT_SCHEMA_VERSION

    def get_curve(self, curve_id: str) -> Curve | None:
        """Return the curve matching curve_id, or None if not found."""
        for curve in self.curves:
            if curve.id == curve_id:
                return curve
        return None

    def get_active_curve(self) -> Curve | None:
        """Return the currently selected curve, or None if no valid curve is active."""
        if self.active_curve_id is None:
            return None
        return self.get_curve(self.active_curve_id)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the entire project state to a JSON-compatible dictionary."""
        return {
            "version": self.version,
            "image_path": self.image_path,
            "calibration": self.calibration.to_dict(),
            "curves": [curve.to_dict() for curve in self.curves],
            "active_curve_id": self.active_curve_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProjectState:
        """Deserialize a project state from a dictionary."""
        raw_calibration = data.get("calibration")
        calibration = (
            AxisCalibration.from_dict(raw_calibration)
            if isinstance(raw_calibration, dict)
            else AxisCalibration()
        )

        raw_curves = data.get("curves", [])
        if not isinstance(raw_curves, list):
            raise ValueError("'curves' must be a list of curve objects.")

        raw_image_path = data.get("image_path")
        raw_active_curve_id = data.get("active_curve_id")

        return cls(
            image_path=None if raw_image_path is None else str(raw_image_path),
            calibration=calibration,
            curves=[Curve.from_dict(item) for item in raw_curves],
            active_curve_id=(
                None if raw_active_curve_id is None else str(raw_active_curve_id)
            ),
            version=str(data.get("version", PROJECT_SCHEMA_VERSION)),
        )

"""Affine coordinate transformation and axis scale engine for plot digitization.

This module implements 3-point affine calibration supporting linear and base-10
logarithmic axes, bidirectional coordinate conversion (pixel <-> data), and
batch recalculation of digitized curve points.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

import numpy as np

from core.exceptions import CalibrationError, SingularMatrixError
from core.models import AxisCalibration, Curve, DataPoint, ScaleType
from services.logger import get_logger

logger = get_logger(__name__)

# Minimum |sin(theta)| between the two edge vectors of the 3-point triangle.
# Using a scale-invariant angle threshold avoids false positives on very small
# or very large physical axis units (e.g., nanometers or gigapascals).
COLLINEARITY_SIN_TOLERANCE: float = 1e-9

# Upper bound on the 2-norm condition number of the homogeneous point matrix.
MAX_CONDITION_NUMBER: float = 1e12


def _validate_finite(value: float, label: str) -> None:
    """Ensure a numeric coordinate is neither NaN nor infinite."""
    if not math.isfinite(value):
        raise CalibrationError(f"{label} must be a finite number, got {value!r}.")


def _to_scale_space(value: float, scale: ScaleType, axis_name: str) -> float:
    """Map a real-world data coordinate into linear transformation space.

    For ``ScaleType.LINEAR`` this is the identity function.
    For ``ScaleType.LOG10`` this computes ``log10(value)`` after enforcing ``value > 0``.
    """
    _validate_finite(value, f"{axis_name}-axis value")

    if scale is ScaleType.LINEAR:
        return float(value)

    if scale is ScaleType.LOG10:
        if value <= 0.0:
            raise CalibrationError(
                f"{axis_name}-axis uses a log10 scale and requires strictly positive "
                f"values (> 0), got {value}."
            )
        return math.log10(value)

    raise CalibrationError(f"Unsupported scale type for {axis_name}-axis: {scale!r}.")


def _from_scale_space(value: float, scale: ScaleType, axis_name: str) -> float:
    """Map a coordinate from linear transformation space back to real-world data space."""
    _validate_finite(value, f"Transformed {axis_name}-axis value")

    if scale is ScaleType.LINEAR:
        return float(value)

    if scale is ScaleType.LOG10:
        try:
            result = math.pow(10.0, value)
        except OverflowError as exc:
            raise CalibrationError(
                f"Transformed {axis_name}-axis value {value} overflows log10 inverse."
            ) from exc
        _validate_finite(result, f"Inverse-log10 {axis_name}-axis value")
        return result

    raise CalibrationError(f"Unsupported scale type for {axis_name}-axis: {scale!r}.")


def _check_non_collinear(
    coords: Sequence[tuple[float, float]],
    space_label: str,
) -> None:
    """Verify that three 2D points are distinct and non-collinear.

    Uses the normalized 2D cross product ``|a x b| / (||a|| * ||b||) = |sin(theta)|``
    so collinearity detection is invariant to the magnitude of the coordinates.
    """
    (x1, y1), (x2, y2), (x3, y3) = coords

    ax, ay = x2 - x1, y2 - y1
    bx, by = x3 - x1, y3 - y1
    cx, cy = x3 - x2, y3 - y2

    norm_a = math.hypot(ax, ay)
    norm_b = math.hypot(bx, by)
    norm_c = math.hypot(cx, cy)

    if norm_a == 0.0 or norm_b == 0.0 or norm_c == 0.0:
        raise SingularMatrixError(
            f"Calibration {space_label} points must all be distinct."
        )

    # Magnitude of the 2D cross product equals 2 * triangle area.
    cross_mag = abs(ax * by - ay * bx)
    sin_theta = cross_mag / (norm_a * norm_b)

    if sin_theta < COLLINEARITY_SIN_TOLERANCE:
        raise SingularMatrixError(
            f"Calibration {space_label} points are collinear "
            f"(|sin(theta)| = {sin_theta:.3e}); cannot compute affine transform."
        )


def _build_homogeneous_matrix(coords: Sequence[tuple[float, float]]) -> np.ndarray:
    """Build a 3x3 column-major homogeneous coordinate matrix for three 2D points.

    Each column corresponds to a point ``[x_i, y_i, 1.0]^T``.
    """
    (x1, y1), (x2, y2), (x3, y3) = coords
    return np.array(
        [
            [x1, x2, x3],
            [y1, y2, y3],
            [1.0, 1.0, 1.0],
        ],
        dtype=np.float64,
    )


def _solve_affine_matrix(
    source_matrix: np.ndarray,
    target_matrix: np.ndarray,
    direction_label: str,
) -> np.ndarray:
    """Solve ``M @ source_matrix = target_matrix`` for the 3x3 affine matrix ``M``.

    Transposing yields ``source_matrix.T @ M.T = target_matrix.T``, which is solved
    directly via ``np.linalg.solve`` without explicitly forming a matrix inverse.
    """
    cond = float(np.linalg.cond(source_matrix))
    if not math.isfinite(cond) or cond > MAX_CONDITION_NUMBER:
        raise SingularMatrixError(
            f"Ill-conditioned {direction_label} calibration matrix "
            f"(condition number = {cond:.3e})."
        )

    try:
        affine = np.linalg.solve(source_matrix.T, target_matrix.T).T
    except np.linalg.LinAlgError as exc:
        raise SingularMatrixError(
            f"Singular {direction_label} calibration matrix: {exc}"
        ) from exc

    # Enforce the exact affine bottom row [0, 0, 1] to eliminate floating-point drift.
    affine[2, :] = (0.0, 0.0, 1.0)
    return affine


class MathEngine:
    """Computes and applies 3-point affine pixel <-> data transformations.

    A 3-point affine transform handles translation, anisotropic scaling, rotation,
    and shear (e.g., slightly skewed scanned plots) while remaining exact for all
    three reference points.
    """

    def __init__(self, calibration: AxisCalibration | None = None) -> None:
        self._calibration: AxisCalibration | None = None
        self._pixel_to_scale_matrix: np.ndarray | None = None
        self._scale_to_pixel_matrix: np.ndarray | None = None

        if calibration is not None and calibration.is_complete:
            self.calibrate(calibration)

    @property
    def is_calibrated(self) -> bool:
        """Return True when valid forward and inverse affine matrices are ready."""
        return (
            self._calibration is not None
            and self._pixel_to_scale_matrix is not None
            and self._scale_to_pixel_matrix is not None
        )

    @property
    def calibration(self) -> AxisCalibration | None:
        """Return the active calibration model, or None if not calibrated."""
        return self._calibration

    @property
    def forward_matrix(self) -> np.ndarray | None:
        """Return a copy of the 3x3 pixel-to-scale-space affine matrix."""
        if self._pixel_to_scale_matrix is None:
            return None
        return self._pixel_to_scale_matrix.copy()

    @property
    def inverse_matrix(self) -> np.ndarray | None:
        """Return a copy of the 3x3 scale-space-to-pixel affine matrix."""
        if self._scale_to_pixel_matrix is None:
            return None
        return self._scale_to_pixel_matrix.copy()

    def reset(self) -> None:
        """Clear the active calibration state and transformation matrices."""
        self._calibration = None
        self._pixel_to_scale_matrix = None
        self._scale_to_pixel_matrix = None

    def calibrate(self, calibration: AxisCalibration) -> None:
        """Validate 3 calibration points and compute forward/inverse affine matrices.

        If validation or matrix computation fails, the previous calibration state
        is left untouched.

        Args:
            calibration: AxisCalibration containing exactly 3 non-collinear points.

        Raises:
            CalibrationError: If fewer or more than 3 points are provided, or if
                a log10 axis contains non-positive values.
            SingularMatrixError: If pixel or transformed data points are collinear
                or produce an ill-conditioned/singular matrix.
        """
        if not calibration.is_complete:
            raise CalibrationError(
                f"Axis calibration requires exactly 3 points, got {len(calibration.points)}."
            )

        pixel_coords: list[tuple[float, float]] = []
        scale_coords: list[tuple[float, float]] = []

        for point in calibration.points:
            _validate_finite(point.pixel_x, f"Calibration point {point.id} pixel_x")
            _validate_finite(point.pixel_y, f"Calibration point {point.id} pixel_y")
            pixel_coords.append((float(point.pixel_x), float(point.pixel_y)))

            sx = _to_scale_space(point.data_x, calibration.x_scale, "X")
            sy = _to_scale_space(point.data_y, calibration.y_scale, "Y")
            scale_coords.append((sx, sy))

        _check_non_collinear(pixel_coords, "pixel")
        _check_non_collinear(scale_coords, "data")

        pixel_matrix = _build_homogeneous_matrix(pixel_coords)
        scale_matrix = _build_homogeneous_matrix(scale_coords)

        # Solve M_fwd * P = D and M_inv * D = P independently for numerical symmetry.
        forward = _solve_affine_matrix(pixel_matrix, scale_matrix, "forward")
        inverse = _solve_affine_matrix(scale_matrix, pixel_matrix, "inverse")

        self._calibration = calibration
        self._pixel_to_scale_matrix = forward
        self._scale_to_pixel_matrix = inverse
        logger.info(
            "Calibration succeeded (x_scale=%s, y_scale=%s).",
            calibration.x_scale.value,
            calibration.y_scale.value,
        )

    def pixel_to_data(self, pixel_x: float, pixel_y: float) -> tuple[float, float]:
        """Transform a pixel coordinate ``(pixel_x, pixel_y)`` into ``(data_x, data_y)``.

        Raises:
            CalibrationError: If the engine is not calibrated or input is non-finite.
        """
        if not self.is_calibrated:
            raise CalibrationError("Cannot convert coordinates before axis calibration.")

        _validate_finite(pixel_x, "pixel_x")
        _validate_finite(pixel_y, "pixel_y")

        assert self._pixel_to_scale_matrix is not None
        assert self._calibration is not None

        vec = np.array([float(pixel_x), float(pixel_y), 1.0], dtype=np.float64)
        transformed = self._pixel_to_scale_matrix @ vec

        data_x = _from_scale_space(float(transformed[0]), self._calibration.x_scale, "X")
        data_y = _from_scale_space(float(transformed[1]), self._calibration.y_scale, "Y")
        return data_x, data_y

    def data_to_pixel(self, data_x: float, data_y: float) -> tuple[float, float]:
        """Transform a real-world data coordinate ``(data_x, data_y)`` into ``(pixel_x, pixel_y)``.

        Raises:
            CalibrationError: If the engine is not calibrated, input is non-finite,
                or a log10 axis receives a non-positive value.
        """
        if not self.is_calibrated:
            raise CalibrationError("Cannot convert coordinates before axis calibration.")

        assert self._scale_to_pixel_matrix is not None
        assert self._calibration is not None

        sx = _to_scale_space(data_x, self._calibration.x_scale, "X")
        sy = _to_scale_space(data_y, self._calibration.y_scale, "Y")

        vec = np.array([sx, sy, 1.0], dtype=np.float64)
        pixel = self._scale_to_pixel_matrix @ vec
        return float(pixel[0]), float(pixel[1])

    def recalculate_point(self, point: DataPoint) -> DataPoint:
        """Recompute ``data_x`` and ``data_y`` for a single point from its pixel coordinates.

        When the engine is uncalibrated, ``data_x`` and ``data_y`` are cleared to ``None``.
        """
        if not self.is_calibrated:
            point.data_x = None
            point.data_y = None
            return point

        point.data_x, point.data_y = self.pixel_to_data(point.pixel_x, point.pixel_y)
        return point

    def recalculate_curve(self, curve: Curve) -> None:
        """Recompute data coordinates for every point in a single curve."""
        for point in curve.points:
            self.recalculate_point(point)

    def recalculate_curves(self, curves: Iterable[Curve]) -> None:
        """Recompute data coordinates for every point across all given curves."""
        for curve in curves:
            self.recalculate_curve(curve)

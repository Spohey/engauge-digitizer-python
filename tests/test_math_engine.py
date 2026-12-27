"""Unit tests for core.math_engine (3-point affine linear and log10 transforms)."""

from __future__ import annotations

import math

import pytest

from core.exceptions import CalibrationError, SingularMatrixError
from core.math_engine import MathEngine
from core.models import AxisCalibration, CalibrationPoint, Curve, DataPoint, ScaleType
from ui.formatting import parse_number


@pytest.fixture
def linear_calibration() -> AxisCalibration:
    """Standard orthogonal linear calibration with inverted screen Y axis."""
    return AxisCalibration(
        points=[
            CalibrationPoint("P1", pixel_x=100.0, pixel_y=500.0, data_x=0.0, data_y=0.0),
            CalibrationPoint("P2", pixel_x=600.0, pixel_y=500.0, data_x=10.0, data_y=0.0),
            CalibrationPoint("P3", pixel_x=100.0, pixel_y=100.0, data_x=0.0, data_y=100.0),
        ],
        x_scale=ScaleType.LINEAR,
        y_scale=ScaleType.LINEAR,
    )


def test_linear_calibration_reference_and_midpoint(
    linear_calibration: AxisCalibration,
) -> None:
    engine = MathEngine(linear_calibration)
    assert engine.is_calibrated
    assert engine.forward_matrix is not None
    assert engine.inverse_matrix is not None

    # Exact match on all three calibration reference points.
    for pt in linear_calibration.points:
        dx, dy = engine.pixel_to_data(pt.pixel_x, pt.pixel_y)
        assert math.isclose(dx, pt.data_x, abs_tol=1e-9)
        assert math.isclose(dy, pt.data_y, abs_tol=1e-9)

        px, py = engine.data_to_pixel(pt.data_x, pt.data_y)
        assert math.isclose(px, pt.pixel_x, abs_tol=1e-9)
        assert math.isclose(py, pt.pixel_y, abs_tol=1e-9)

    # Midpoint check.
    dx, dy = engine.pixel_to_data(350.0, 300.0)
    assert math.isclose(dx, 5.0, rel_tol=1e-9)
    assert math.isclose(dy, 50.0, rel_tol=1e-9)


def test_rotated_and_skewed_affine_round_trip() -> None:
    """Affine calibration should handle rotated and slightly sheared scanned plots."""
    calibration = AxisCalibration(
        points=[
            CalibrationPoint("P1", pixel_x=20.0, pixel_y=30.0, data_x=0.0, data_y=0.0),
            CalibrationPoint("P2", pixel_x=120.0, pixel_y=55.0, data_x=10.0, data_y=0.0),
            CalibrationPoint("P3", pixel_x=-10.0, pixel_y=140.0, data_x=0.0, data_y=20.0),
        ]
    )
    engine = MathEngine(calibration)

    for px, py in [(65.0, 90.0), (150.0, 10.0), (-5.0, 200.0)]:
        dx, dy = engine.pixel_to_data(px, py)
        back_px, back_py = engine.data_to_pixel(dx, dy)
        assert math.isclose(back_px, px, abs_tol=1e-9)
        assert math.isclose(back_py, py, abs_tol=1e-9)


def test_semilog_y_calibration() -> None:
    """Linear X with log10 Y should map decades linearly in pixel space."""
    calibration = AxisCalibration(
        points=[
            CalibrationPoint("P1", pixel_x=0.0, pixel_y=300.0, data_x=0.0, data_y=1.0),
            CalibrationPoint("P2", pixel_x=200.0, pixel_y=300.0, data_x=100.0, data_y=1.0),
            CalibrationPoint("P3", pixel_x=0.0, pixel_y=0.0, data_x=0.0, data_y=1000.0),
        ],
        x_scale=ScaleType.LINEAR,
        y_scale=ScaleType.LOG10,
    )
    engine = MathEngine(calibration)

    # One-third up from y=300 to y=0 is pixel_y=200 -> 10^1 = 10.
    dx, dy = engine.pixel_to_data(100.0, 200.0)
    assert math.isclose(dx, 50.0, rel_tol=1e-9)
    assert math.isclose(dy, 10.0, rel_tol=1e-9)

    px, py = engine.data_to_pixel(50.0, 100.0)
    assert math.isclose(px, 100.0, rel_tol=1e-9)
    assert math.isclose(py, 100.0, rel_tol=1e-9)


def test_log_log_calibration() -> None:
    """Log-log calibration should invert accurately across multiple decades."""
    calibration = AxisCalibration(
        points=[
            CalibrationPoint("P1", pixel_x=0.0, pixel_y=400.0, data_x=0.1, data_y=1.0),
            CalibrationPoint("P2", pixel_x=400.0, pixel_y=400.0, data_x=1000.0, data_y=1.0),
            CalibrationPoint("P3", pixel_x=0.0, pixel_y=0.0, data_x=0.1, data_y=10000.0),
        ],
        x_scale=ScaleType.LOG10,
        y_scale=ScaleType.LOG10,
    )
    engine = MathEngine(calibration)

    # Halfway along X (log10 from -1 to 3 -> 1.0 -> 10.0) and Y (0 to 4 -> 2.0 -> 100.0).
    dx, dy = engine.pixel_to_data(200.0, 200.0)
    assert math.isclose(dx, 10.0, rel_tol=1e-9)
    assert math.isclose(dy, 100.0, rel_tol=1e-9)

    px, py = engine.data_to_pixel(10.0, 100.0)
    assert math.isclose(px, 200.0, rel_tol=1e-9)
    assert math.isclose(py, 200.0, rel_tol=1e-9)


def test_small_physical_scale_is_not_treated_as_collinear() -> None:
    """Collinearity detection should remain scale-invariant for tiny physical units."""
    calibration = AxisCalibration(
        points=[
            CalibrationPoint("P1", pixel_x=0.0, pixel_y=100.0, data_x=0.0, data_y=0.0),
            CalibrationPoint("P2", pixel_x=100.0, pixel_y=100.0, data_x=1e-9, data_y=0.0),
            CalibrationPoint("P3", pixel_x=0.0, pixel_y=0.0, data_x=0.0, data_y=1e-9),
        ]
    )
    engine = MathEngine(calibration)
    dx, dy = engine.pixel_to_data(50.0, 50.0)
    assert math.isclose(dx, 5e-10, rel_tol=1e-9)
    assert math.isclose(dy, 5e-10, rel_tol=1e-9)


def test_incomplete_calibration_and_uncalibrated_access_raise() -> None:
    engine = MathEngine()
    assert not engine.is_calibrated

    with pytest.raises(CalibrationError):
        engine.pixel_to_data(10.0, 20.0)

    with pytest.raises(CalibrationError):
        engine.data_to_pixel(1.0, 2.0)

    incomplete = AxisCalibration(
        points=[
            CalibrationPoint("P1", 0.0, 0.0, 0.0, 0.0),
            CalibrationPoint("P2", 10.0, 0.0, 1.0, 0.0),
        ]
    )
    with pytest.raises(CalibrationError):
        engine.calibrate(incomplete)


@pytest.mark.parametrize("bad_value", [0.0, -1.0, -1e-6])
def test_log10_non_positive_values_raise_calibration_error(bad_value: float) -> None:
    engine = MathEngine()

    bad_x_cal = AxisCalibration(
        points=[
            CalibrationPoint("P1", 0.0, 100.0, bad_value, 1.0),
            CalibrationPoint("P2", 100.0, 100.0, 10.0, 1.0),
            CalibrationPoint("P3", 0.0, 0.0, 1.0, 10.0),
        ],
        x_scale=ScaleType.LOG10,
        y_scale=ScaleType.LINEAR,
    )
    with pytest.raises(CalibrationError):
        engine.calibrate(bad_x_cal)

    valid_log = AxisCalibration(
        points=[
            CalibrationPoint("P1", 0.0, 100.0, 1.0, 1.0),
            CalibrationPoint("P2", 100.0, 100.0, 10.0, 1.0),
            CalibrationPoint("P3", 0.0, 0.0, 1.0, 10.0),
        ],
        x_scale=ScaleType.LOG10,
        y_scale=ScaleType.LOG10,
    )
    engine.calibrate(valid_log)

    with pytest.raises(CalibrationError):
        engine.data_to_pixel(bad_value, 5.0)

    with pytest.raises(CalibrationError):
        engine.data_to_pixel(5.0, bad_value)


def test_non_finite_coordinates_raise_calibration_error(
    linear_calibration: AxisCalibration,
) -> None:
    engine = MathEngine(linear_calibration)

    with pytest.raises(CalibrationError):
        engine.pixel_to_data(float("nan"), 10.0)

    with pytest.raises(CalibrationError):
        engine.data_to_pixel(float("inf"), 10.0)


def test_collinear_and_duplicate_points_raise_singular_matrix_error() -> None:
    engine = MathEngine()

    collinear_pixels = AxisCalibration(
        points=[
            CalibrationPoint("P1", 0.0, 0.0, 0.0, 0.0),
            CalibrationPoint("P2", 50.0, 50.0, 10.0, 0.0),
            CalibrationPoint("P3", 100.0, 100.0, 0.0, 10.0),
        ]
    )
    with pytest.raises(SingularMatrixError):
        engine.calibrate(collinear_pixels)

    collinear_data = AxisCalibration(
        points=[
            CalibrationPoint("P1", 0.0, 0.0, 1.0, 1.0),
            CalibrationPoint("P2", 100.0, 0.0, 2.0, 2.0),
            CalibrationPoint("P3", 0.0, 100.0, 3.0, 3.0),
        ]
    )
    with pytest.raises(SingularMatrixError):
        engine.calibrate(collinear_data)

    duplicate_pixels = AxisCalibration(
        points=[
            CalibrationPoint("P1", 10.0, 10.0, 0.0, 0.0),
            CalibrationPoint("P2", 10.0, 10.0, 10.0, 0.0),
            CalibrationPoint("P3", 10.0, 100.0, 0.0, 10.0),
        ]
    )
    with pytest.raises(SingularMatrixError):
        engine.calibrate(duplicate_pixels)


def test_failed_calibration_preserves_existing_state(
    linear_calibration: AxisCalibration,
) -> None:
    engine = MathEngine(linear_calibration)
    bad = AxisCalibration(
        points=[
            CalibrationPoint("P1", 0.0, 0.0, 0.0, 0.0),
            CalibrationPoint("P2", 10.0, 10.0, 1.0, 0.0),
            CalibrationPoint("P3", 20.0, 20.0, 0.0, 1.0),
        ]
    )
    with pytest.raises(SingularMatrixError):
        engine.calibrate(bad)

    assert engine.is_calibrated
    dx, dy = engine.pixel_to_data(350.0, 300.0)
    assert math.isclose(dx, 5.0, rel_tol=1e-9)
    assert math.isclose(dy, 50.0, rel_tol=1e-9)


def test_recalculate_curves_and_reset(linear_calibration: AxisCalibration) -> None:
    engine = MathEngine(linear_calibration)
    curve = Curve(
        name="Curve 1",
        color="#FF3B30",
        points=[
            DataPoint(pixel_x=350.0, pixel_y=300.0),
            DataPoint(pixel_x=600.0, pixel_y=100.0),
        ],
    )

    engine.recalculate_curves([curve])
    assert math.isclose(curve.points[0].data_x or 0.0, 5.0, rel_tol=1e-9)
    assert math.isclose(curve.points[0].data_y or 0.0, 50.0, rel_tol=1e-9)
    assert math.isclose(curve.points[1].data_x or 0.0, 10.0, rel_tol=1e-9)
    assert math.isclose(curve.points[1].data_y or 0.0, 100.0, rel_tol=1e-9)

    engine.reset()
    assert not engine.is_calibrated
    engine.recalculate_curves([curve])
    assert curve.points[0].data_x is None
    assert curve.points[0].data_y is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2.5", 2.5),
        ("2,5", 2.5),
        ("  -0,75  ", -0.75),
        ("1e-8", 1e-8),
        ("1E-8", 1e-8),
        ("1,5e+3", 1500.0),
        ("\u22123,25E-2", -0.0325),
    ],
)
def test_parse_number_supports_comma_and_scientific_notation(
    raw: str, expected: float
) -> None:
    assert math.isclose(parse_number(raw), expected, rel_tol=1e-12)


@pytest.mark.parametrize("bad_input", ["", "   ", "abc", "1,2,3", "NaN", "inf", "-inf"])
def test_parse_number_rejects_invalid_and_non_finite_inputs(bad_input: str) -> None:
    with pytest.raises(ValueError):
        parse_number(bad_input)

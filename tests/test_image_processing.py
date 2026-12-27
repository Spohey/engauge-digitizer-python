"""Unit tests for core.image_processing (Unicode I/O, HSV masking, and auto-trace)."""

from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np
import pytest

from core.exceptions import ImageProcessingError
from core.image_processing import (
    ImageProcessor,
    bgr_to_hsv,
    bgr_to_rgb,
    clean_mask,
    create_hsv_mask,
    extract_curve_points,
    get_image_dimensions,
    load_image,
    order_quad_points,
    perspective_deskew,
    rgb_to_hsv_color,
    rotate_image_90,
    sample_hsv_at_pixel,
    suppress_axis_and_grid_lines,
)
from core.models import AutoTraceSettings


def _create_synthetic_plot() -> tuple[np.ndarray, np.ndarray]:
    """Create a 600x400 white plot with axes, gray grid, a red sine curve, and noise."""
    img = np.full((400, 600, 3), 255, dtype=np.uint8)

    # Black axes and light gray grid lines.
    cv2.line(img, (50, 350), (550, 350), (0, 0, 0), 2)
    cv2.line(img, (50, 50), (50, 350), (0, 0, 0), 2)
    for y in range(100, 350, 50):
        cv2.line(img, (50, y), (550, y), (220, 220, 220), 1)
    for x in range(100, 550, 100):
        cv2.line(img, (x, 50), (x, 350), (220, 220, 220), 1)

    # Red sine curve (BGR: (0, 0, 255) -> Hue = 0).
    curve_pts = np.array(
        [
            [x, int(round(200 - 80 * math.sin((x - 80) / 70.0)))]
            for x in range(80, 521)
        ],
        dtype=np.int32,
    )
    cv2.polylines(img, [curve_pts], isClosed=False, color=(0, 0, 255), thickness=3)

    # Small isolated red noise speckles (4 px area each, below default min_contour_area).
    img[20:22, 20:22] = (0, 0, 255)
    img[370:372, 560:562] = (0, 0, 255)

    return img, curve_pts


def test_load_image_supports_unicode_turkish_path(tmp_path: Path) -> None:
    img, _ = _create_synthetic_plot()
    unicode_dir = tmp_path / "Türkçe_Klasör_ÇĞİŞÖÜ"
    unicode_dir.mkdir(parents=True, exist_ok=True)
    unicode_file = unicode_dir / "örnek_grafik_çğışöü.png"

    ok, encoded = cv2.imencode(".png", img)
    assert ok
    encoded.tofile(str(unicode_file))

    loaded = load_image(unicode_file)
    assert get_image_dimensions(loaded) == (600, 400)
    assert np.array_equal(loaded, img)

    rgb = bgr_to_rgb(loaded)
    assert rgb.shape == img.shape
    assert tuple(rgb[20, 20]) == (255, 0, 0)


def test_hsv_mask_handles_red_hue_wraparound_and_achromatic_colors() -> None:
    # Build a small HSV image with pure red (H=0), wrap-around red (H=178),
    # green (H=60), and achromatic black (S=0, V=10).
    hsv_img = np.zeros((4, 4, 3), dtype=np.uint8)
    hsv_img[0, 0] = (0, 255, 255)    # Pure red
    hsv_img[0, 1] = (178, 255, 255)  # Red near 180
    hsv_img[0, 2] = (60, 255, 255)   # Green (non-matching)
    hsv_img[1, 0] = (120, 5, 10)     # Achromatic black with arbitrary hue
    hsv_img[1, 1] = (30, 8, 15)      # Achromatic dark gray with different hue

    # Target near 179 should wrap around and match H=0.
    mask_high = create_hsv_mask(hsv_img, (178, 255, 255), hue_tolerance=5, sat_tolerance=20, val_tolerance=20)
    assert mask_high[0, 0] == 255
    assert mask_high[0, 1] == 255
    assert mask_high[0, 2] == 0

    # Target near 0 should wrap around and match H=178.
    mask_low = create_hsv_mask(hsv_img, (2, 255, 255), hue_tolerance=5, sat_tolerance=20, val_tolerance=20)
    assert mask_low[0, 0] == 255
    assert mask_low[0, 1] == 255
    assert mask_low[0, 2] == 0

    # Low-saturation target should ignore hue and match both dark gray/black pixels.
    mask_black = create_hsv_mask(hsv_img, (0, 0, 10), hue_tolerance=5, sat_tolerance=15, val_tolerance=15)
    assert mask_black[1, 0] == 255
    assert mask_black[1, 1] == 255
    assert mask_black[0, 2] == 0

    assert rgb_to_hsv_color(255, 0, 0) == (0, 255, 255)


def test_suppress_grid_lines_and_clean_mask_remove_axes_and_noise() -> None:
    mask = np.zeros((200, 300), dtype=np.uint8)

    # Long horizontal and vertical axis/grid lines spanning > 55% of image.
    cv2.line(mask, (20, 180), (280, 180), 255, 2)
    cv2.line(mask, (20, 20), (20, 180), 255, 2)

    # Diagonal curve segment that should survive grid removal.
    cv2.line(mask, (60, 150), (240, 50), 255, 3)

    # Tiny isolated noise dot (4 px area).
    mask[10:12, 280:282] = 255

    no_grid = suppress_axis_and_grid_lines(mask, line_length_ratio=0.55)
    assert no_grid[180, 150] == 0  # Horizontal axis suppressed
    assert no_grid[100, 20] == 0   # Vertical axis suppressed
    assert no_grid[100, 150] == 255  # Diagonal curve preserved

    cleaned = clean_mask(mask, min_contour_area=20, remove_grid_lines=True)
    assert cleaned[10, 280] == 0     # Small noise blob filtered out
    assert cleaned[100, 150] == 255  # Curve preserved


def test_extract_curve_points_and_auto_trace_accuracy() -> None:
    img, curve_pts = _create_synthetic_plot()
    processor = ImageProcessor()

    seed_x, seed_y = int(curve_pts[0][0]), int(curve_pts[0][1])
    sampled_hsv = sample_hsv_at_pixel(img, seed_x, seed_y)
    assert sampled_hsv[0] == 0  # Pure red

    settings = AutoTraceSettings(
        hue_tolerance=10,
        sat_tolerance=40,
        val_tolerance=40,
        sample_step_px=10,
        min_contour_area=20,
    )
    traced = processor.auto_trace(img, seed_x, seed_y, settings=settings)

    # Span is 80..520 (440 px) with step 10 -> ~45 sampled points.
    assert len(traced) >= 40
    xs = [pt[0] for pt in traced]
    assert xs == sorted(xs)

    # Noise speckles at x=20 and x=560 must not appear in traced output.
    assert xs[0] >= 78
    assert xs[-1] <= 522

    # Verify extracted Y coordinates closely follow the analytical sine wave.
    max_error_px = max(
        abs(y - (200.0 - 80.0 * math.sin((x - 80.0) / 70.0)))
        for x, y in traced
    )
    assert max_error_px <= 2.5

    # Direct extract_curve_points check with a larger step size.
    hsv_img = bgr_to_hsv(img)
    mask = clean_mask(create_hsv_mask(hsv_img, sampled_hsv, 10, 40, 40), min_contour_area=20)
    coarse = extract_curve_points(mask, sample_step_px=40)
    assert len(coarse) < len(traced)
    assert coarse[0][0] == pytest.approx(xs[0], abs=2.0)


def test_image_processing_error_cases(tmp_path: Path) -> None:
    img, _ = _create_synthetic_plot()
    processor = ImageProcessor()

    # Missing file.
    with pytest.raises(ImageProcessingError):
        load_image(tmp_path / "missing.png")

    # Empty file.
    empty_file = tmp_path / "empty.png"
    empty_file.write_bytes(b"")
    with pytest.raises(ImageProcessingError):
        load_image(empty_file)

    # Corrupted non-image bytes.
    corrupt_file = tmp_path / "corrupt.png"
    corrupt_file.write_bytes(b"not-a-valid-png")
    with pytest.raises(ImageProcessingError):
        load_image(corrupt_file)

    # Out-of-bounds seed pixel.
    with pytest.raises(ImageProcessingError):
        processor.auto_trace(img, seed_x=-1, seed_y=10)
    with pytest.raises(ImageProcessingError):
        processor.auto_trace(img, seed_x=600, seed_y=10)

    # Invalid trace settings.
    with pytest.raises(ImageProcessingError):
        processor.auto_trace(img, 100, 100, AutoTraceSettings(sample_step_px=0))
    with pytest.raises(ImageProcessingError):
        processor.auto_trace(img, 100, 100, AutoTraceSettings(hue_tolerance=-5))

    # No matching color present in image (pure green on red/black/white plot).
    with pytest.raises(ImageProcessingError):
        processor.auto_trace_by_hsv(
            img,
            target_hsv=(60, 255, 255),
            settings=AutoTraceSettings(hue_tolerance=5, sat_tolerance=20, val_tolerance=20),
        )


def test_rotate_image_90_cw_and_ccw() -> None:
    img = np.zeros((100, 200, 3), dtype=np.uint8)
    img[0, 0] = (10, 20, 30)  # Top-left marker pixel

    cw = rotate_image_90(img, clockwise=True)
    assert get_image_dimensions(cw) == (100, 200)
    assert tuple(cw[0, 99]) == (10, 20, 30)

    back = rotate_image_90(cw, clockwise=False)
    assert np.array_equal(back, img)


def test_order_quad_points_and_perspective_deskew() -> None:
    # Shuffled corners of a trapezoid should always sort as [TL, TR, BR, BL].
    shuffled = [(320.0, 280.0), (80.0, 60.0), (60.0, 270.0), (300.0, 70.0)]
    ordered = order_quad_points(shuffled)
    assert tuple(ordered[0]) == pytest.approx((80.0, 60.0))
    assert tuple(ordered[1]) == pytest.approx((300.0, 70.0))
    assert tuple(ordered[2]) == pytest.approx((320.0, 280.0))
    assert tuple(ordered[3]) == pytest.approx((60.0, 270.0))

    # Draw a filled blue quadrilateral on a white background and deskew it.
    img = np.full((350, 400, 3), 255, dtype=np.uint8)
    poly = ordered.astype(np.int32)
    cv2.fillConvexPoly(img, poly, (255, 0, 0))

    warped = perspective_deskew(img, shuffled)
    w, h = get_image_dimensions(warped)
    assert w >= 200 and h >= 200
    # Center of the rectified image should be blue (255, 0, 0).
    assert tuple(int(v) for v in warped[h // 2, w // 2]) == (255, 0, 0)

    # Degenerate collinear corners must raise ImageProcessingError.
    collinear = [(10.0, 10.0), (50.0, 10.0), (90.0, 10.0), (130.0, 10.0)]
    with pytest.raises(ImageProcessingError):
        perspective_deskew(img, collinear)

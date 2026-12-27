"""OpenCV-based image loading, HSV color masking, and curve auto-tracing.

All functions operate on standard OpenCV BGR ``numpy.ndarray`` images and are
completely independent of the PyQt6 UI layer.
"""

from __future__ import annotations

from collections.abc import Sequence
import math
from pathlib import Path

import cv2
import numpy as np

from core.exceptions import ImageProcessingError
from core.models import AutoTraceSettings
from services.logger import get_logger

logger = get_logger(__name__)

# Pixels with saturation at or below this threshold are treated as achromatic
# (black/gray), so hue is ignored during HSV masking.
ACHROMATIC_SATURATION_THRESHOLD: int = 15

# Default minimum fraction of image width/height for a straight segment to be
# classified as an axis or grid line during morphological suppression.
DEFAULT_GRID_LINE_RATIO: float = 0.55


def _validate_bgr_image(image_bgr: np.ndarray) -> None:
    """Validate that an array is a non-empty 3-channel uint8 BGR image."""
    if not isinstance(image_bgr, np.ndarray):
        raise ImageProcessingError(
            f"Expected a numpy.ndarray image, got {type(image_bgr).__name__}."
        )
    if image_bgr.size == 0 or image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
        raise ImageProcessingError(
            f"Expected a non-empty 3-channel BGR image, got shape {image_bgr.shape}."
        )
    if image_bgr.dtype != np.uint8:
        raise ImageProcessingError(
            f"Expected uint8 image dtype, got {image_bgr.dtype}."
        )


def _validate_trace_settings(settings: AutoTraceSettings) -> None:
    """Validate auto-trace tolerance and sampling parameters."""
    if settings.hue_tolerance < 0 or settings.sat_tolerance < 0 or settings.val_tolerance < 0:
        raise ImageProcessingError("HSV tolerances must be non-negative integers.")
    if settings.sample_step_px < 1:
        raise ImageProcessingError(
            f"sample_step_px must be >= 1, got {settings.sample_step_px}."
        )
    if settings.min_contour_area < 0:
        raise ImageProcessingError(
            f"min_contour_area must be >= 0, got {settings.min_contour_area}."
        )


def load_image(file_path: Path | str) -> np.ndarray:
    """Load an image from disk safely, supporting Unicode/non-ASCII file paths.

    Uses ``np.fromfile`` + ``cv2.imdecode`` because ``cv2.imread`` fails on
    Windows paths containing non-ASCII characters (e.g., Turkish characters).

    Args:
        file_path: Path to the image file.

    Returns:
        Decoded BGR uint8 image as a NumPy array.

    Raises:
        ImageProcessingError: If the file does not exist or cannot be decoded.
    """
    try:
        path = Path(file_path)
        exists = path.is_file()
    except (OSError, ValueError) as exc:
        raise ImageProcessingError(f"Invalid image file path '{file_path}': {exc}") from exc

    if not exists:
        raise ImageProcessingError(f"Image file does not exist: '{path}'.")

    try:
        raw_bytes = np.fromfile(str(path), dtype=np.uint8)
    except OSError as exc:
        raise ImageProcessingError(f"Failed to read image file '{path}': {exc}") from exc

    if raw_bytes.size == 0:
        raise ImageProcessingError(f"Image file is empty: '{path}'.")

    image = cv2.imdecode(raw_bytes, cv2.IMREAD_COLOR)
    if image is None or image.size == 0:
        raise ImageProcessingError(f"Failed to decode image file: '{path}'.")

    logger.info(
        "Loaded image '%s' (%dx%d).",
        path,
        image.shape[1],
        image.shape[0],
    )
    return image


def get_image_dimensions(image_bgr: np.ndarray) -> tuple[int, int]:
    """Return ``(width, height)`` in pixels for a BGR image."""
    _validate_bgr_image(image_bgr)
    height, width = image_bgr.shape[:2]
    return int(width), int(height)


def bgr_to_rgb(image_bgr: np.ndarray) -> np.ndarray:
    """Convert a BGR image to RGB color order."""
    _validate_bgr_image(image_bgr)
    return cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)


def bgr_to_hsv(image_bgr: np.ndarray) -> np.ndarray:
    """Convert a BGR image to OpenCV HSV color space (H: 0-179, S/V: 0-255)."""
    _validate_bgr_image(image_bgr)
    return cv2.cvtColor(image_bgr, cv2.COLOR_BGR2HSV)


def rotate_image_90(image_bgr: np.ndarray, clockwise: bool = True) -> np.ndarray:
    """Rotate a BGR image by 90 degrees clockwise or counter-clockwise."""
    _validate_bgr_image(image_bgr)
    code = cv2.ROTATE_90_CLOCKWISE if clockwise else cv2.ROTATE_90_COUNTERCLOCKWISE
    return cv2.rotate(image_bgr, code)


def order_quad_points(points: Sequence[tuple[float, float]]) -> np.ndarray:
    """Order four 2D corner points clockwise as [top-left, top-right, bottom-right, bottom-left].

    Sorts corners around their centroid by polar angle (in screen coordinates
    where +Y points downward) and rotates the sequence so the top-left corner
    (minimum ``x + y``) is first.
    """
    if len(points) != 4:
        raise ImageProcessingError(
            f"Perspective deskew requires exactly 4 corner points, got {len(points)}."
        )

    pts = np.array([(float(x), float(y)) for x, y in points], dtype=np.float64)
    if not np.all(np.isfinite(pts)):
        raise ImageProcessingError("Deskew corner coordinates must be finite numbers.")

    cx = float(np.mean(pts[:, 0]))
    cy = float(np.mean(pts[:, 1]))
    # In screen coordinates (+Y down), increasing atan2(y - cy, x - cx) goes clockwise.
    angles = np.arctan2(pts[:, 1] - cy, pts[:, 0] - cx)
    ordered = pts[np.argsort(angles)]

    # Rotate cyclic order so the top-left point (smallest x + y) is at index 0.
    tl_index = int(np.argmin(ordered[:, 0] + ordered[:, 1]))
    ordered = np.roll(ordered, -tl_index, axis=0)
    return ordered.astype(np.float32)


def perspective_deskew(
    image_bgr: np.ndarray,
    corners: Sequence[tuple[float, float]],
) -> np.ndarray:
    """Apply a 4-point perspective transform to rectify a tilted/skewed plot image."""
    _validate_bgr_image(image_bgr)
    src = order_quad_points(corners)
    tl, tr, br, bl = src

    # Reject degenerate or nearly collinear quads using polygon area (shoelace).
    xs = src[:, 0]
    ys = src[:, 1]
    area = 0.5 * abs(
        float(np.dot(xs, np.roll(ys, -1)) - np.dot(ys, np.roll(xs, -1)))
    )
    if area < 100.0:
        raise ImageProcessingError(
            "Selected 4 corners form a degenerate or overly small region."
        )

    width_top = math.hypot(float(tr[0] - tl[0]), float(tr[1] - tl[1]))
    width_bottom = math.hypot(float(br[0] - bl[0]), float(br[1] - bl[1]))
    target_width = int(round(max(width_top, width_bottom)))

    height_left = math.hypot(float(bl[0] - tl[0]), float(bl[1] - tl[1]))
    height_right = math.hypot(float(br[0] - tr[0]), float(br[1] - tr[1]))
    target_height = int(round(max(height_left, height_right)))

    if target_width < 10 or target_height < 10:
        raise ImageProcessingError(
            "Selected 4 corners are too close together for perspective deskew."
        )

    dst = np.array(
        [
            [0.0, 0.0],
            [float(target_width - 1), 0.0],
            [float(target_width - 1), float(target_height - 1)],
            [0.0, float(target_height - 1)],
        ],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(src, dst)
    warped = cv2.warpPerspective(
        image_bgr,
        matrix,
        (target_width, target_height),
        flags=cv2.INTER_CUBIC,
    )
    logger.info("Applied 4-point perspective deskew (%dx%d).", target_width, target_height)
    return warped


def rgb_to_hsv_color(r: int, g: int, b: int) -> tuple[int, int, int]:
    """Convert a single RGB triplet (0-255) into an OpenCV HSV triplet."""
    for channel, name in ((r, "R"), (g, "G"), (b, "B")):
        if not (0 <= channel <= 255):
            raise ImageProcessingError(
                f"RGB channel {name} must be in [0, 255], got {channel}."
            )
    pixel = np.array([[[b, g, r]]], dtype=np.uint8)
    hsv = cv2.cvtColor(pixel, cv2.COLOR_BGR2HSV)[0, 0]
    return int(hsv[0]), int(hsv[1]), int(hsv[2])


def sample_hsv_at_pixel(
    image_bgr: np.ndarray,
    seed_x: int,
    seed_y: int,
    patch_radius: int = 0,
) -> tuple[int, int, int]:
    """Sample the HSV color at ``(seed_x, seed_y)`` in a BGR image.

    When ``patch_radius == 0`` (default), the exact pixel color is returned so
    thin 1-2 px plot lines are not diluted by background pixels. When
    ``patch_radius > 0``, the per-channel median over the clamped window is used.
    """
    _validate_bgr_image(image_bgr)
    height, width = image_bgr.shape[:2]

    if not (0 <= seed_x < width and 0 <= seed_y < height):
        raise ImageProcessingError(
            f"Seed pixel ({seed_x}, {seed_y}) is outside image bounds "
            f"({width}x{height})."
        )
    if patch_radius < 0:
        raise ImageProcessingError(
            f"patch_radius must be >= 0, got {patch_radius}."
        )

    if patch_radius == 0:
        pixel_bgr = image_bgr[seed_y : seed_y + 1, seed_x : seed_x + 1]
        hsv = cv2.cvtColor(pixel_bgr, cv2.COLOR_BGR2HSV)[0, 0]
        return int(hsv[0]), int(hsv[1]), int(hsv[2])

    x0 = max(0, seed_x - patch_radius)
    x1 = min(width, seed_x + patch_radius + 1)
    y0 = max(0, seed_y - patch_radius)
    y1 = min(height, seed_y + patch_radius + 1)
    patch_hsv = cv2.cvtColor(image_bgr[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    median_hsv = np.median(patch_hsv.reshape(-1, 3), axis=0)
    return int(round(median_hsv[0])), int(round(median_hsv[1])), int(round(median_hsv[2]))


def create_hsv_mask(
    image_hsv: np.ndarray,
    target_hsv: tuple[int, int, int],
    hue_tolerance: int,
    sat_tolerance: int,
    val_tolerance: int,
) -> np.ndarray:
    """Create a binary mask (0 or 255) matching pixels within HSV tolerances.

    Handles OpenCV's circular Hue range ``[0, 179]`` so colors near red
    (H ≈ 0 or H ≈ 179) wrap around cleanly across both ends of the spectrum.
    """
    _validate_bgr_image(image_hsv)  # Same 3-channel uint8 shape requirement.
    h, s, v = target_hsv

    low_s = max(0, s - sat_tolerance)
    high_s = min(255, s + sat_tolerance)
    low_v = max(0, v - val_tolerance)
    high_v = min(255, v + val_tolerance)

    # Achromatic colors (black/gray) have unstable hue; match across all hues.
    if s <= ACHROMATIC_SATURATION_THRESHOLD or hue_tolerance >= 90:
        lower = np.array([0, low_s, low_v], dtype=np.uint8)
        upper = np.array([179, high_s, high_v], dtype=np.uint8)
        return cv2.inRange(image_hsv, lower, upper)

    low_h = h - hue_tolerance
    high_h = h + hue_tolerance

    if low_h < 0:
        # Wrap below 0 into [180 + low_h, 179] union [0, high_h].
        mask_low = cv2.inRange(
            image_hsv,
            np.array([0, low_s, low_v], dtype=np.uint8),
            np.array([min(179, high_h), high_s, high_v], dtype=np.uint8),
        )
        mask_high = cv2.inRange(
            image_hsv,
            np.array([180 + low_h, low_s, low_v], dtype=np.uint8),
            np.array([179, high_s, high_v], dtype=np.uint8),
        )
        return cv2.bitwise_or(mask_low, mask_high)

    if high_h > 179:
        # Wrap above 179 into [low_h, 179] union [0, high_h - 180].
        mask_high = cv2.inRange(
            image_hsv,
            np.array([max(0, low_h), low_s, low_v], dtype=np.uint8),
            np.array([179, high_s, high_v], dtype=np.uint8),
        )
        mask_low = cv2.inRange(
            image_hsv,
            np.array([0, low_s, low_v], dtype=np.uint8),
            np.array([high_h - 180, high_s, high_v], dtype=np.uint8),
        )
        return cv2.bitwise_or(mask_high, mask_low)

    lower = np.array([low_h, low_s, low_v], dtype=np.uint8)
    upper = np.array([high_h, high_s, high_v], dtype=np.uint8)
    return cv2.inRange(image_hsv, lower, upper)


def suppress_axis_and_grid_lines(
    mask: np.ndarray,
    line_length_ratio: float = DEFAULT_GRID_LINE_RATIO,
) -> np.ndarray:
    """Remove long straight horizontal/vertical axis and grid lines from a mask.

    Uses elongated 1D morphological opening kernels to isolate straight lines
    spanning at least ``line_length_ratio`` of the image width or height, then
    subtracts them from the mask.
    """
    height, width = mask.shape[:2]
    horiz_len = max(30, int(width * line_length_ratio))
    vert_len = max(30, int(height * line_length_ratio))

    horiz_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (horiz_len, 1))
    vert_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (1, vert_len))

    horiz_lines = cv2.morphologyEx(mask, cv2.MORPH_OPEN, horiz_kernel)
    vert_lines = cv2.morphologyEx(mask, cv2.MORPH_OPEN, vert_kernel)
    grid_mask = cv2.bitwise_or(horiz_lines, vert_lines)

    # Dilate detected grid lines slightly (1px) to clear anti-aliased fringes.
    if np.any(grid_mask):
        dilate_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
        grid_mask = cv2.dilate(grid_mask, dilate_kernel, iterations=1)
        return cv2.subtract(mask, grid_mask)
    return mask.copy()


def clean_mask(
    mask: np.ndarray,
    min_contour_area: int = 20,
    remove_grid_lines: bool = True,
    grid_line_ratio: float = DEFAULT_GRID_LINE_RATIO,
) -> np.ndarray:
    """Clean a binary curve mask via morphological closing, grid removal, and area filtering."""
    if mask.ndim != 2 or mask.dtype != np.uint8:
        raise ImageProcessingError("Mask must be a 2D uint8 binary array.")

    cleaned = mask.copy()

    if remove_grid_lines:
        cleaned = suppress_axis_and_grid_lines(cleaned, line_length_ratio=grid_line_ratio)

    # Close small 1-2 px breaks caused by grid intersections or anti-aliasing.
    close_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_CLOSE, close_kernel)

    if min_contour_area <= 0:
        return cleaned

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(cleaned, connectivity=8)
    filtered = np.zeros_like(cleaned)
    for label_idx in range(1, num_labels):
        area = int(stats[label_idx, cv2.CC_STAT_AREA])
        if area >= min_contour_area:
            filtered[labels == label_idx] = 255

    return filtered


def _split_vertical_clusters(y_indices: np.ndarray, max_gap_px: int = 2) -> list[np.ndarray]:
    """Split sorted 1D foreground Y indices into contiguous vertical runs."""
    if y_indices.size == 0:
        return []
    split_points = np.where(np.diff(y_indices) > max_gap_px)[0] + 1
    return [cluster for cluster in np.split(y_indices, split_points) if cluster.size > 0]


def extract_curve_points(
    mask: np.ndarray,
    sample_step_px: int = 10,
    reference_y: float | None = None,
) -> list[tuple[float, float]]:
    """Sample curve centerline ``(pixel_x, pixel_y)`` points along the X axis.

    At each sampled X column, foreground Y pixels are grouped into contiguous
    vertical clusters. When multiple clusters exist in the same column, the
    cluster whose median is closest to the previous tracked Y value is chosen
    to maintain continuity along the curve.
    """
    if mask.ndim != 2 or mask.dtype != np.uint8:
        raise ImageProcessingError("Mask must be a 2D uint8 binary array.")
    if sample_step_px < 1:
        raise ImageProcessingError(
            f"sample_step_px must be >= 1, got {sample_step_px}."
        )

    active_columns = np.flatnonzero(np.any(mask > 0, axis=0))
    if active_columns.size == 0:
        return []

    x_min = int(active_columns[0])
    x_max = int(active_columns[-1])

    sample_xs = list(range(x_min, x_max + 1, sample_step_px))
    if sample_xs[-1] != x_max:
        sample_xs.append(x_max)

    points: list[tuple[float, float]] = []
    tracked_y: float | None = reference_y

    for x in sample_xs:
        ys = np.flatnonzero(mask[:, x] > 0)
        if ys.size == 0:
            continue

        clusters = _split_vertical_clusters(ys)
        if len(clusters) == 1:
            y_center = float(np.median(clusters[0]))
        elif tracked_y is not None:
            y_center = min(
                (float(np.median(cluster)) for cluster in clusters),
                key=lambda candidate: abs(candidate - tracked_y),
            )
        else:
            largest_cluster = max(clusters, key=lambda cluster: cluster.size)
            y_center = float(np.median(largest_cluster))

        tracked_y = y_center
        points.append((float(x), y_center))

    return points


class ImageProcessor:
    """High-level facade coordinating image loading and HSV-based curve auto-tracing."""

    def load_image(self, file_path: Path | str) -> np.ndarray:
        """Load a BGR image safely from a Unicode-compatible path."""
        return load_image(file_path)

    def rotate_90(self, image_bgr: np.ndarray, clockwise: bool = True) -> np.ndarray:
        """Rotate a BGR image by 90 degrees clockwise or counter-clockwise."""
        return rotate_image_90(image_bgr, clockwise=clockwise)

    def perspective_deskew(
        self,
        image_bgr: np.ndarray,
        corners: Sequence[tuple[float, float]],
    ) -> np.ndarray:
        """Rectify a tilted plot image using 4 corner points."""
        return perspective_deskew(image_bgr, corners)

    def auto_trace(
        self,
        image_bgr: np.ndarray,
        seed_x: int,
        seed_y: int,
        settings: AutoTraceSettings | None = None,
        remove_grid_lines: bool = True,
    ) -> list[tuple[float, float]]:
        """Auto-trace a curve starting from a user-clicked seed pixel.

        Args:
            image_bgr: Source plot image in OpenCV BGR format.
            seed_x: Clicked pixel X coordinate on the target curve.
            seed_y: Clicked pixel Y coordinate on the target curve.
            settings: HSV tolerance and sampling configuration.
            remove_grid_lines: Whether to suppress long horizontal/vertical grid lines.

        Returns:
            Ordered list of ``(pixel_x, pixel_y)`` centerline points.

        Raises:
            ImageProcessingError: If inputs are invalid or no curve points are detected.
        """
        active_settings = settings or AutoTraceSettings()
        _validate_bgr_image(image_bgr)
        _validate_trace_settings(active_settings)

        target_hsv = sample_hsv_at_pixel(image_bgr, seed_x, seed_y, patch_radius=0)
        return self.auto_trace_by_hsv(
            image_bgr=image_bgr,
            target_hsv=target_hsv,
            settings=active_settings,
            remove_grid_lines=remove_grid_lines,
            reference_y=float(seed_y),
        )

    def auto_trace_by_hsv(
        self,
        image_bgr: np.ndarray,
        target_hsv: tuple[int, int, int],
        settings: AutoTraceSettings | None = None,
        remove_grid_lines: bool = True,
        reference_y: float | None = None,
    ) -> list[tuple[float, float]]:
        """Auto-trace a curve matching an explicit OpenCV HSV target color."""
        active_settings = settings or AutoTraceSettings()
        _validate_bgr_image(image_bgr)
        _validate_trace_settings(active_settings)

        image_hsv = bgr_to_hsv(image_bgr)
        raw_mask = create_hsv_mask(
            image_hsv=image_hsv,
            target_hsv=target_hsv,
            hue_tolerance=active_settings.hue_tolerance,
            sat_tolerance=active_settings.sat_tolerance,
            val_tolerance=active_settings.val_tolerance,
        )
        cleaned = clean_mask(
            mask=raw_mask,
            min_contour_area=active_settings.min_contour_area,
            remove_grid_lines=remove_grid_lines,
        )
        points = extract_curve_points(
            mask=cleaned,
            sample_step_px=active_settings.sample_step_px,
            reference_y=reference_y,
        )

        if not points:
            raise ImageProcessingError(
                "Auto-trace found no matching curve points. Try increasing HSV "
                "tolerances or clicking directly on the curve."
            )

        logger.info("Auto-trace extracted %d point(s).", len(points))
        return points

"""Small text formatting helpers shared by UI widgets."""

from __future__ import annotations

PLACEHOLDER: str = "\u2014"  # Em dash shown for unavailable values.


def format_number(value: float | None, significant_digits: int = 5) -> str:
    """Format a number compactly using significant digits, or a placeholder for None."""
    if value is None:
        return PLACEHOLDER
    if value == 0:
        return "0"
    return f"{value:.{significant_digits}g}"


def format_hsv(hsv: tuple[int, int, int] | None) -> str:
    """Format an OpenCV HSV triplet as human-readable degrees and percentages.

    OpenCV stores Hue in ``[0, 179]`` and Saturation/Value in ``[0, 255]``; the UI
    displays Hue in degrees ``[0, 358]`` and S/V as percentages.
    """
    if hsv is None:
        return f"H:{PLACEHOLDER}  S:{PLACEHOLDER}  V:{PLACEHOLDER}"
    h, s, v = hsv
    return f"H:{h * 2}  S:{round(s / 2.55)}  V:{round(v / 2.55)}"

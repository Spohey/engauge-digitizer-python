"""Small text formatting and numeric parsing helpers shared by UI widgets."""

from __future__ import annotations

import math

PLACEHOLDER: str = "\u2014"  # Em dash shown for unavailable values.

# Regex allowing optional sign, '.' or ',' decimal separator, and scientific notation.
NUMERIC_INPUT_PATTERN: str = (
    r"^\s*[+\-−]?(?:\d+(?:[.,]\d*)?|[.,]\d+)(?:[eE][+\-−]?\d+)?\s*$"
)


def parse_number(text: str) -> float:
    """Parse a user-entered numeric string into a finite float.

    Supports leading/trailing whitespace, dot or Turkish comma decimals
    (e.g. ``"2.5"``, ``"2,5"``, ``"-0,75"``), Unicode minus signs, and
    scientific notation (e.g. ``"1e-8"``, ``"1E-8"``, ``"1,5e+3"``).

    Raises:
        ValueError: If the string is empty, malformed, or evaluates to NaN/inf.
    """
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Numeric input cannot be empty.")

    normalized = cleaned.replace("\u2212", "-").replace(",", ".")
    try:
        value = float(normalized)
    except ValueError as exc:
        raise ValueError(f"Invalid numeric value: {text!r}.") from exc

    if not math.isfinite(value):
        raise ValueError(f"Numeric value must be finite, got {text!r}.")
    return value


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

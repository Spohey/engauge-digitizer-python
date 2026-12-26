"""Data export service supporting CSV, Excel (XLSX), and JSON formats."""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pandas as pd

from core.exceptions import ExportError
from core.models import Curve
from services.logger import get_logger

logger = get_logger(__name__)

# Excel sheet names cannot contain these characters and must be <= 31 characters.
_INVALID_EXCEL_SHEET_CHARS = re.compile(r"[:\\/?*\[\]]")
_MAX_EXCEL_SHEET_NAME_LEN = 31


def _sanitize_sheet_name(name: str, existing_names: set[str]) -> str:
    """Create a valid, unique Excel worksheet title from a curve name."""
    cleaned = _INVALID_EXCEL_SHEET_CHARS.sub("_", name).strip() or "Curve"
    base = cleaned[:_MAX_EXCEL_SHEET_NAME_LEN]

    candidate = base
    suffix_index = 2
    while candidate.lower() in existing_names:
        suffix = f"_{suffix_index}"
        max_base_len = _MAX_EXCEL_SHEET_NAME_LEN - len(suffix)
        candidate = f"{base[:max_base_len]}{suffix}"
        suffix_index += 1

    existing_names.add(candidate.lower())
    return candidate


def _curve_to_rows(curve: Curve, include_curve_name: bool) -> list[dict[str, Any]]:
    """Convert a Curve's digitized points into a list of tabular row dictionaries."""
    rows: list[dict[str, Any]] = []
    for index, point in enumerate(curve.points, start=1):
        row: dict[str, Any] = {}
        if include_curve_name:
            row["curve_name"] = curve.name
        row["point_index"] = index
        row["pixel_x"] = point.pixel_x
        row["pixel_y"] = point.pixel_y
        row["data_x"] = point.data_x
        row["data_y"] = point.data_y
        rows.append(row)
    return rows


def _validate_curves_for_export(curves: Sequence[Curve]) -> None:
    """Ensure at least one curve with at least one point is available for export."""
    if not curves:
        raise ExportError("No curves available to export.")
    total_points = sum(len(curve.points) for curve in curves)
    if total_points == 0:
        raise ExportError("No digitized points available to export.")


class ExportService:
    """Exports digitized curve data to CSV, Excel (XLSX), and JSON files."""

    SUPPORTED_FORMATS: tuple[str, ...] = ("csv", "xlsx", "json")

    def export_data(
        self,
        curves: Sequence[Curve],
        file_path: Path | str,
        fmt: str,
    ) -> Path:
        """Dispatch export to the appropriate writer based on ``fmt``.

        Args:
            curves: Curves whose digitized points will be exported.
            file_path: Output file path.
            fmt: Target format: ``"csv"``, ``"xlsx"``, or ``"json"`` (case-insensitive).

        Returns:
            The Path of the written export file.

        Raises:
            ExportError: If the format is unsupported, no data exists, or writing fails.
        """
        normalized_fmt = fmt.strip().lower().lstrip(".")
        if normalized_fmt == "csv":
            return self.export_csv(curves, file_path)
        if normalized_fmt == "xlsx":
            return self.export_excel(curves, file_path)
        if normalized_fmt == "json":
            return self.export_json(curves, file_path)

        raise ExportError(
            f"Unsupported export format '{fmt}'. "
            f"Expected one of: {', '.join(self.SUPPORTED_FORMATS)}."
        )

    def export_csv(self, curves: Sequence[Curve], file_path: Path | str) -> Path:
        """Export all curves into a single UTF-8 CSV file using pandas."""
        _validate_curves_for_export(curves)
        target_path = Path(file_path)

        rows: list[dict[str, Any]] = []
        for curve in curves:
            rows.extend(_curve_to_rows(curve, include_curve_name=True))

        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            df = pd.DataFrame(rows)
            df.to_csv(target_path, index=False, encoding="utf-8")
        except Exception as exc:
            logger.error("CSV export failed for '%s': %s", target_path, exc)
            raise ExportError(f"Failed to export CSV to '{target_path}': {exc}") from exc

        logger.info("Exported %d row(s) to CSV '%s'.", len(rows), target_path)
        return target_path

    def export_excel(self, curves: Sequence[Curve], file_path: Path | str) -> Path:
        """Export each curve as a separate worksheet in an XLSX workbook."""
        _validate_curves_for_export(curves)
        target_path = Path(file_path)

        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            used_sheet_names: set[str] = set()
            with pd.ExcelWriter(target_path, engine="openpyxl") as writer:
                for curve in curves:
                    sheet_name = _sanitize_sheet_name(curve.name, used_sheet_names)
                    rows = _curve_to_rows(curve, include_curve_name=False)
                    df = pd.DataFrame(
                        rows,
                        columns=[
                            "point_index",
                            "pixel_x",
                            "pixel_y",
                            "data_x",
                            "data_y",
                        ],
                    )
                    df.to_excel(writer, sheet_name=sheet_name, index=False)
        except Exception as exc:
            logger.error("Excel export failed for '%s': %s", target_path, exc)
            raise ExportError(
                f"Failed to export Excel workbook to '{target_path}': {exc}"
            ) from exc

        logger.info(
            "Exported %d curve(s) to Excel workbook '%s'.",
            len(curves),
            target_path,
        )
        return target_path

    def export_json(self, curves: Sequence[Curve], file_path: Path | str) -> Path:
        """Export curves and their digitized points to a structured UTF-8 JSON file."""
        _validate_curves_for_export(curves)
        target_path = Path(file_path)

        payload: dict[str, Any] = {
            "exported_curves": len(curves),
            "total_points": sum(len(curve.points) for curve in curves),
            "curves": [
                {
                    "id": curve.id,
                    "name": curve.name,
                    "color": curve.color,
                    "points": _curve_to_rows(curve, include_curve_name=False),
                }
                for curve in curves
            ],
        }

        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(payload, indent=2, ensure_ascii=False)
            target_path.write_text(serialized, encoding="utf-8")
        except Exception as exc:
            logger.error("JSON export failed for '%s': %s", target_path, exc)
            raise ExportError(
                f"Failed to export JSON to '{target_path}': {exc}"
            ) from exc

        logger.info("Exported %d curve(s) to JSON '%s'.", len(curves), target_path)
        return target_path

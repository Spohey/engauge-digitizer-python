"""Dialog for entering the known data coordinates of a calibration point."""

from __future__ import annotations

import math
from collections.abc import Mapping

from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

import config
from core.models import CalibrationPoint, ScaleType
from ui.formatting import format_number
from ui.styles import Theme


class CalibrationPointDialog(QDialog):
    """Asks which reference point (P1/P2/P3) was clicked and its data values."""

    def __init__(
        self,
        pixel_x: float,
        pixel_y: float,
        default_point_id: str,
        existing_points: Mapping[str, CalibrationPoint],
        x_scale: ScaleType,
        y_scale: ScaleType,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Calibration Point")
        self.setModal(True)
        self.setMinimumWidth(340)

        self._existing = dict(existing_points)
        self._x_scale = x_scale
        self._y_scale = y_scale
        self._result: tuple[str, float, float] | None = None

        pixel_label = QLabel(f"Pixel position: ({pixel_x:.1f}, {pixel_y:.1f})", self)
        pixel_label.setObjectName("monoLabel")

        self._point_combo = QComboBox(self)
        for point_id in config.CALIBRATION_POINT_IDS:
            suffix = " (replace)" if point_id in self._existing else ""
            self._point_combo.addItem(f"{point_id}{suffix}", point_id)
        self._point_combo.setCurrentIndex(
            max(0, self._point_combo.findData(default_point_id))
        )
        self._point_combo.currentIndexChanged.connect(self._prefill_values)

        self._x_edit = QLineEdit(self)
        self._y_edit = QLineEdit(self)
        self._x_edit.setPlaceholderText("> 0" if x_scale is ScaleType.LOG10 else "e.g. 0")
        self._y_edit.setPlaceholderText("> 0" if y_scale is ScaleType.LOG10 else "e.g. 0")

        form = QFormLayout()
        form.setSpacing(8)
        form.addRow("Reference point", self._point_combo)
        form.addRow(f"Data X ({x_scale.name.title()})", self._x_edit)
        form.addRow(f"Data Y ({y_scale.name.title()})", self._y_edit)

        hint = QLabel(
            "Tip: P1 = origin, P2 = a point on the X axis, P3 = a point on the Y axis.\n"
            "The three points must not lie on a straight line.",
            self,
        )
        hint.setObjectName("mutedLabel")
        hint.setWordWrap(True)

        self._error_label = QLabel(self)
        self._error_label.setStyleSheet(f"color: {Theme.WARNING};")
        self._error_label.setWordWrap(True)
        self._error_label.hide()

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel,
            self,
        )
        buttons.accepted.connect(self._handle_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(pixel_label)
        layout.addLayout(form)
        layout.addWidget(hint)
        layout.addWidget(self._error_label)
        layout.addWidget(buttons)

        self._prefill_values()
        self._x_edit.setFocus()

    def values(self) -> tuple[str, float, float] | None:
        """Return ``(point_id, data_x, data_y)`` after acceptance, else None."""
        return self._result

    def _prefill_values(self) -> None:
        point = self._existing.get(str(self._point_combo.currentData()))
        self._x_edit.setText("" if point is None else format_number(point.data_x, 12))
        self._y_edit.setText("" if point is None else format_number(point.data_y, 12))

    def _parse(self, text: str, axis: str, scale: ScaleType) -> float:
        try:
            value = float(text.strip().replace(",", "."))
        except ValueError:
            raise ValueError(f"Data {axis} must be a number.") from None
        if not math.isfinite(value):
            raise ValueError(f"Data {axis} must be a finite number.")
        if scale is ScaleType.LOG10 and value <= 0:
            raise ValueError(f"Data {axis} must be greater than 0 on a Log10 axis.")
        return value

    def _handle_accept(self) -> None:
        try:
            data_x = self._parse(self._x_edit.text(), "X", self._x_scale)
            data_y = self._parse(self._y_edit.text(), "Y", self._y_scale)
        except ValueError as exc:
            self._error_label.setText(str(exc))
            self._error_label.show()
            return
        self._result = (str(self._point_combo.currentData()), data_x, data_y)
        self.accept()

"""Calibration Status side-panel section."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QComboBox, QGridLayout, QLabel, QWidget

from core.models import AxisCalibration, ScaleType

_SCALE_OPTIONS: tuple[tuple[str, ScaleType], ...] = (
    ("Linear", ScaleType.LINEAR),
    ("Log10", ScaleType.LOG10),
)


class CalibrationPanel(QWidget):
    """Shows the axes calibration state and X/Y scale selectors."""

    scales_changed = pyqtSignal(object, object)  # x_scale, y_scale (ScaleType)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._badge = QLabel(self)
        self._badge.setObjectName("axesBadge")
        self._points_label = QLabel(self)
        self._points_label.setObjectName("monoLabel")

        self._x_combo = self._make_scale_combo()
        self._y_combo = self._make_scale_combo()

        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        grid.setColumnStretch(0, 1)

        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        grid.addWidget(QLabel("Axes State", self), 0, 0)
        grid.addWidget(self._badge, 0, 1, alignment=right)
        grid.addWidget(QLabel("Reference Points", self), 1, 0)
        grid.addWidget(self._points_label, 1, 1, alignment=right)
        grid.addWidget(QLabel("X Scale", self), 2, 0)
        grid.addWidget(self._x_combo, 2, 1)
        grid.addWidget(QLabel("Y Scale", self), 3, 0)
        grid.addWidget(self._y_combo, 3, 1)

        self.set_calibration(AxisCalibration())

    def _make_scale_combo(self) -> QComboBox:
        combo = QComboBox(self)
        combo.setMinimumWidth(110)
        for label, scale in _SCALE_OPTIONS:
            combo.addItem(label, scale)
        combo.currentIndexChanged.connect(self._handle_scale_changed)
        return combo

    def set_calibration(self, calibration: AxisCalibration) -> None:
        """Refresh the badge, point count, and scale selectors."""
        calibrated = calibration.is_complete
        self._badge.setText("\u2713 Calibrated" if calibrated else "Not Calibrated")
        self._badge.setProperty("calibrated", "true" if calibrated else "false")
        # Re-polish so the dynamic property selector is re-evaluated.
        style = self._badge.style()
        if style is not None:
            style.unpolish(self._badge)
            style.polish(self._badge)

        self._points_label.setText(f"{len(calibration.points)} / 3")

        for combo, scale in ((self._x_combo, calibration.x_scale), (self._y_combo, calibration.y_scale)):
            combo.blockSignals(True)
            combo.setCurrentIndex(max(0, combo.findData(scale)))
            combo.blockSignals(False)

    def _handle_scale_changed(self, _index: int) -> None:
        self.scales_changed.emit(self._x_combo.currentData(), self._y_combo.currentData())

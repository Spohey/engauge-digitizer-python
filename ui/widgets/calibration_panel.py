"""Calibration Status side-panel section."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QComboBox, QGridLayout, QLabel, QWidget

from core.models import AxisCalibration, ScaleType
from ui.i18n import tr

_SCALE_OPTIONS: tuple[tuple[str, ScaleType], ...] = (
    ("scale.linear", ScaleType.LINEAR),
    ("scale.log10", ScaleType.LOG10),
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

        self._calibration = AxisCalibration()
        self._axes_state_label = QLabel(tr("cal.axes_state"), self)
        self._ref_points_label = QLabel(tr("cal.ref_points"), self)
        self._x_scale_label = QLabel(tr("cal.x_scale"), self)
        self._y_scale_label = QLabel(tr("cal.y_scale"), self)

        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        grid.addWidget(self._axes_state_label, 0, 0)
        grid.addWidget(self._badge, 0, 1, alignment=right)
        grid.addWidget(self._ref_points_label, 1, 0)
        grid.addWidget(self._points_label, 1, 1, alignment=right)
        grid.addWidget(self._x_scale_label, 2, 0)
        grid.addWidget(self._x_combo, 2, 1)
        grid.addWidget(self._y_scale_label, 3, 0)
        grid.addWidget(self._y_combo, 3, 1)

        self.set_calibration(self._calibration)

    def _make_scale_combo(self) -> QComboBox:
        combo = QComboBox(self)
        combo.setMinimumWidth(110)
        for key, scale in _SCALE_OPTIONS:
            combo.addItem(tr(key), scale)
        combo.currentIndexChanged.connect(self._handle_scale_changed)
        return combo

    def set_calibration(self, calibration: AxisCalibration) -> None:
        """Refresh the badge, point count, and scale selectors."""
        self._calibration = calibration
        calibrated = calibration.is_complete
        self._badge.setText(tr("cal.calibrated") if calibrated else tr("cal.not_calibrated"))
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

    def retranslate_ui(self) -> None:
        """Refresh all labels, badge text, and scale combo items for the active language."""
        self._axes_state_label.setText(tr("cal.axes_state"))
        self._ref_points_label.setText(tr("cal.ref_points"))
        self._x_scale_label.setText(tr("cal.x_scale"))
        self._y_scale_label.setText(tr("cal.y_scale"))
        for combo in (self._x_combo, self._y_combo):
            combo.blockSignals(True)
            for idx, (key, _scale) in enumerate(_SCALE_OPTIONS):
                combo.setItemText(idx, tr(key))
            combo.blockSignals(False)
        self.set_calibration(self._calibration)

    def _handle_scale_changed(self, _index: int) -> None:
        self.scales_changed.emit(self._x_combo.currentData(), self._y_combo.currentData())

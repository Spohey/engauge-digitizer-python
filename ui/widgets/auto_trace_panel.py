"""Auto-Trace Settings side-panel section."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

import config
from core.models import AutoTraceSettings
from ui.formatting import format_hsv
from ui.i18n import tr
from ui.icons import make_icon
from ui.styles import Theme


class _ToleranceSlider(QWidget):
    """Labeled horizontal slider showing its current value on the right."""

    def __init__(self, title: str, maximum: int, value: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._title_label = QLabel(title, self)
        self._value_label = QLabel(str(value), self)
        self._value_label.setObjectName("monoLabel")
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slider.setRange(0, maximum)
        self.slider.setValue(value)
        self.slider.valueChanged.connect(lambda v: self._value_label.setText(str(v)))

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.addWidget(self._title_label)
        header.addStretch(1)
        header.addWidget(self._value_label)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addLayout(header)
        layout.addWidget(self.slider)

    def set_title(self, title: str) -> None:
        self._title_label.setText(title)

    def value(self) -> int:
        return self.slider.value()


class AutoTracePanel(QWidget):
    """HSV color picking, tolerance sliders, sampling step, and trace trigger."""

    pick_color_requested = pyqtSignal()
    run_requested = pyqtSignal(object, bool)  # AutoTraceSettings, suppress_grid

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._pick_button = QPushButton(tr("trace.pick_color"), self)
        self._pick_button.setIcon(make_icon("pick_color"))
        self._pick_button.setCheckable(True)
        self._pick_button.setToolTip(tr("trace.pick_color.tip"))
        self._pick_button.clicked.connect(self._handle_pick_clicked)

        preview = QFrame(self)
        preview.setObjectName("colorPreview")
        self._swatch = QLabel(preview)
        self._swatch.setFixedSize(12, 12)
        self._hsv_label = QLabel(format_hsv(None), preview)
        self._hsv_label.setObjectName("monoLabel")
        preview_layout = QHBoxLayout(preview)
        preview_layout.setContentsMargins(6, 3, 6, 3)
        preview_layout.setSpacing(6)
        preview_layout.addWidget(self._swatch)
        preview_layout.addWidget(self._hsv_label, 1)

        pick_row = QHBoxLayout()
        pick_row.setSpacing(6)
        pick_row.addWidget(self._pick_button)
        pick_row.addWidget(preview, 1)

        self._hue = _ToleranceSlider(tr("trace.hue_tol"), 90, config.DEFAULT_HUE_TOLERANCE, self)
        self._sat = _ToleranceSlider(tr("trace.sat_tol"), 255, config.DEFAULT_SAT_TOLERANCE, self)
        self._val = _ToleranceSlider(tr("trace.val_tol"), 255, config.DEFAULT_VAL_TOLERANCE, self)

        self._step = QSpinBox(self)
        self._step.setRange(1, 200)
        self._step.setValue(config.DEFAULT_SAMPLE_STEP_PX)
        self._step.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self._step.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._step.setFixedWidth(72)
        self._step_label = QLabel(tr("trace.sample_step"), self)
        step_row = QHBoxLayout()
        step_row.addWidget(self._step_label)
        step_row.addStretch(1)
        step_row.addWidget(self._step)

        self._suppress_grid = QCheckBox(tr("trace.suppress_grid"), self)
        self._suppress_grid.setChecked(True)

        self._run_button = QPushButton(tr("trace.run"), self)
        self._run_button.setObjectName("primaryButton")
        self._run_button.setIcon(make_icon("play", "#FFFFFF"))
        self._run_button.clicked.connect(self._handle_run_clicked)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(7)
        layout.addLayout(pick_row)
        layout.addWidget(self._hue)
        layout.addWidget(self._sat)
        layout.addWidget(self._val)
        layout.addLayout(step_row)
        layout.addWidget(self._suppress_grid)
        layout.addWidget(self._run_button)

        self._picked_hsv: tuple[int, int, int] | None = None
        self.set_picked_color(None)

    def refresh_theme(self) -> None:
        """Update panel icons and empty swatch border after a theme switch."""
        self._pick_button.setIcon(make_icon("pick_color"))
        if self._picked_hsv is None:
            self.set_picked_color(None)

    def retranslate_ui(self) -> None:
        """Refresh all labels and tooltips for the active language."""
        self._pick_button.setText(tr("trace.pick_color"))
        self._pick_button.setToolTip(tr("trace.pick_color.tip"))
        self._hue.set_title(tr("trace.hue_tol"))
        self._sat.set_title(tr("trace.sat_tol"))
        self._val.set_title(tr("trace.val_tol"))
        self._step_label.setText(tr("trace.sample_step"))
        self._suppress_grid.setText(tr("trace.suppress_grid"))
        self._run_button.setText(tr("trace.run"))
        self._run_button.setToolTip(
            tr("trace.run.tip_pick") if self._picked_hsv is None else tr("trace.run.tip_ready")
        )

    def settings(self) -> AutoTraceSettings:
        """Return the current auto-trace settings."""
        return AutoTraceSettings(
            hue_tolerance=self._hue.value(),
            sat_tolerance=self._sat.value(),
            val_tolerance=self._val.value(),
            sample_step_px=self._step.value(),
            min_contour_area=config.DEFAULT_MIN_CONTOUR_AREA,
        )

    def suppress_grid(self) -> bool:
        return self._suppress_grid.isChecked()

    def set_picked_color(self, hsv: tuple[int, int, int] | None) -> None:
        """Update the color preview from an OpenCV HSV triplet (or reset it)."""
        self._picked_hsv = hsv
        self._hsv_label.setText(format_hsv(hsv))
        if hsv is None:
            self._swatch.setStyleSheet(
                f"background: transparent; border: 1px dashed {Theme.BORDER_STRONG}; border-radius: 2px;"
            )
            self._run_button.setEnabled(False)
            self._run_button.setToolTip(tr("trace.run.tip_pick"))
            return

        h, s, v = hsv
        color = QColor.fromHsv(min(h * 2, 359), s, v)
        self._swatch.setStyleSheet(f"background: {color.name()}; border-radius: 2px;")
        self._run_button.setEnabled(True)
        self._run_button.setToolTip(tr("trace.run.tip_ready"))

    def set_pick_active(self, active: bool) -> None:
        """Reflect whether Auto-Trace (color pick) mode is active."""
        self._pick_button.setChecked(active)

    def _handle_pick_clicked(self) -> None:
        self.pick_color_requested.emit()

    def _handle_run_clicked(self) -> None:
        self.run_requested.emit(self.settings(), self.suppress_grid())

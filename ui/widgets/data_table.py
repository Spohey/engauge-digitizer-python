"""Points table side-panel section showing digitized coordinates of the active curve."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont, QKeyEvent
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core.models import Curve
from ui.formatting import PLACEHOLDER, format_number
from ui.i18n import tr
from ui.styles import Theme

_POINT_ID_ROLE = Qt.ItemDataRole.UserRole


class _PointsTableWidget(QTableWidget):
    """Read-only QTableWidget that emits delete_pressed when Delete is hit."""

    delete_pressed = pyqtSignal()

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is not None and event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.delete_pressed.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class DataTablePanel(QWidget):
    """Compact scrollable table of the active curve's points with Sort and Delete support."""

    delete_point_requested = pyqtSignal(str, str)  # curve_id, point_id
    sort_by_x_requested = pyqtSignal(str)  # curve_id

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._curve_id: str | None = None
        self._mono_font = QFont(Theme.MONO_FONT_FAMILY, 8)

        self._table = _PointsTableWidget(0, 3, self)
        self._table.setObjectName("pointsTable")
        self._table.setHorizontalHeaderLabels(["#", "X", "Y"])
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(22)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setAlternatingRowColors(True)
        self._table.setShowGrid(False)
        self._table.setMinimumHeight(110)
        self._table.setMaximumHeight(200)

        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setHighlightSections(False)

        self._table.itemSelectionChanged.connect(self._update_controls)
        self._table.delete_pressed.connect(self._emit_delete_selected)

        self._curve: Curve | None = None
        self._calibrated: bool = False
        self._count_label = QLabel(tr("points.count_many", count=0), self)
        self._count_label.setObjectName("mutedLabel")

        self._sort_button = QPushButton(tr("points.sort_x"), self)
        self._sort_button.setToolTip(tr("points.sort_x.tip"))
        self._sort_button.clicked.connect(self._emit_sort_by_x)

        self._delete_button = QPushButton(tr("points.delete"), self)
        self._delete_button.setToolTip(tr("points.delete.tip"))
        self._delete_button.clicked.connect(self._emit_delete_selected)

        actions = QHBoxLayout()
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(4)
        actions.addWidget(self._sort_button, 1)
        actions.addWidget(self._delete_button, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self._table)
        layout.addWidget(self._count_label)
        layout.addLayout(actions)

        self._update_controls()

    def selected_point_id(self) -> str | None:
        """Return the point ID of the currently selected row, or None."""
        row = self._table.currentRow()
        if row < 0:
            return None
        item = self._table.item(row, 0)
        return None if item is None else str(item.data(_POINT_ID_ROLE))

    def clear_selection(self) -> None:
        """Clear any selected row in the points table."""
        self._table.clearSelection()
        self._table.setCurrentCell(-1, -1)
        self._update_controls()

    def set_curve(self, curve: Curve | None, calibrated: bool) -> None:
        """Populate the table with points from ``curve``."""
        self._curve = curve
        self._calibrated = calibrated
        self._curve_id = None if curve is None else curve.id
        self._table.setHorizontalHeaderLabels(
            ["#", "X", "Y"] if calibrated else ["#", "X (px)", "Y (px)"]
        )

        self._table.blockSignals(True)
        try:
            self._table.setRowCount(0)
            if curve is None:
                self._count_label.setText(tr("points.no_curve"))
                return

            self._table.setRowCount(len(curve.points))
            right_align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            for row, point in enumerate(curve.points):
                idx_item = QTableWidgetItem(str(row + 1))
                idx_item.setData(_POINT_ID_ROLE, point.id)
                idx_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                idx_item.setFont(self._mono_font)

                if calibrated:
                    x_text = format_number(point.data_x)
                    y_text = format_number(point.data_y)
                else:
                    x_text = f"{point.pixel_x:.1f}" if point.pixel_x is not None else PLACEHOLDER
                    y_text = f"{point.pixel_y:.1f}" if point.pixel_y is not None else PLACEHOLDER

                x_item = QTableWidgetItem(x_text)
                x_item.setTextAlignment(right_align)
                x_item.setFont(self._mono_font)

                y_item = QTableWidgetItem(y_text)
                y_item.setTextAlignment(right_align)
                y_item.setFont(self._mono_font)

                self._table.setItem(row, 0, idx_item)
                self._table.setItem(row, 1, x_item)
                self._table.setItem(row, 2, y_item)

            count = len(curve.points)
            self._count_label.setText(
                tr("points.count_one") if count == 1 else tr("points.count_many", count=count)
            )
        finally:
            self._table.blockSignals(False)
        self._update_controls()

    def retranslate_ui(self) -> None:
        """Refresh button labels, tooltips, and count text for the active language."""
        self._sort_button.setText(tr("points.sort_x"))
        self._sort_button.setToolTip(tr("points.sort_x.tip"))
        self._delete_button.setText(tr("points.delete"))
        self._delete_button.setToolTip(tr("points.delete.tip"))
        self.set_curve(self._curve, self._calibrated)

    def _update_controls(self) -> None:
        has_curve = self._curve_id is not None
        has_selection = has_curve and self.selected_point_id() is not None
        self._sort_button.setEnabled(has_curve and self._table.rowCount() >= 2)
        self._delete_button.setEnabled(has_selection)

    def _emit_sort_by_x(self) -> None:
        if self._curve_id is not None and self._table.rowCount() >= 2:
            self.sort_by_x_requested.emit(self._curve_id)

    def _emit_delete_selected(self) -> None:
        if self._curve_id is None:
            return
        point_id = self.selected_point_id()
        if point_id is not None:
            self.delete_point_requested.emit(self._curve_id, point_id)

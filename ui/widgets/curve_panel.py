"""Curves side-panel section: curve list with color, point count, and visibility."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import partial

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.models import Curve
from ui.i18n import tr
from ui.icons import make_icon
from ui.styles import Theme

_ROW_HEIGHT = 30
_CURVE_ID_ROLE = Qt.ItemDataRole.UserRole


class CurveRowWidget(QWidget):
    """Single curve row: color swatch, name, point count, and eye toggle."""

    def __init__(
        self,
        curve: Curve,
        on_visibility_toggled: Callable[[str, bool], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._curve_id = curve.id
        self._on_visibility_toggled = on_visibility_toggled

        swatch = QLabel(self)
        swatch.setFixedSize(10, 10)
        swatch.setStyleSheet(f"background: {curve.color}; border-radius: 2px;")

        name_label = QLabel(curve.name, self)
        name_label.setToolTip(curve.name)
        name_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        if not curve.visible:
            name_label.setObjectName("mutedLabel")

        count_label = QLabel(tr("curves.pts", count=len(curve.points)), self)
        count_label.setObjectName("monoLabel")

        self._eye = QToolButton(self)
        self._eye.setObjectName("eyeButton")
        self._eye.setCheckable(True)
        self._eye.setChecked(curve.visible)
        self._eye.setAutoRaise(True)
        self._update_eye_icon(curve.visible)
        self._eye.toggled.connect(self._handle_toggled)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 2, 4, 2)
        layout.setSpacing(8)
        layout.addWidget(swatch)
        layout.addWidget(name_label, 1)
        layout.addWidget(count_label)
        layout.addWidget(self._eye)

    def _update_eye_icon(self, visible: bool) -> None:
        icon_name = "eye" if visible else "eye_off"
        self._eye.setIcon(make_icon(icon_name, Theme.TEXT if visible else Theme.TEXT_MUTED))
        self._eye.setToolTip(tr("curves.hide") if visible else tr("curves.show"))

    def _handle_toggled(self, checked: bool) -> None:
        self._update_eye_icon(checked)
        # Deferred: the list is rebuilt in response and this row will be deleted.
        QTimer.singleShot(0, partial(self._on_visibility_toggled, self._curve_id, checked))


class CurvePanel(QWidget):
    """List of curves with Add / Rename / Delete actions."""

    curve_selected = pyqtSignal(str)
    visibility_toggled = pyqtSignal(str, bool)
    add_requested = pyqtSignal()
    rename_requested = pyqtSignal(str)
    delete_requested = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        self._list = QListWidget(self)
        self._list.setObjectName("curveList")
        self._list.setSpacing(2)
        self._list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setMinimumHeight(100)
        self._list.setMaximumHeight(190)
        self._list.currentItemChanged.connect(self._handle_current_item_changed)

        self._add_button = QPushButton(tr("curves.add"), self)
        self._add_button.setIcon(make_icon("plus"))
        self._rename_button = QPushButton(tr("curves.rename"), self)
        self._delete_button = QPushButton(tr("curves.delete"), self)
        self._add_button.clicked.connect(self.add_requested.emit)
        self._rename_button.clicked.connect(self._emit_for_current(self.rename_requested))
        self._delete_button.clicked.connect(self._emit_for_current(self.delete_requested))

        buttons = QHBoxLayout()
        buttons.setSpacing(4)
        for button in (self._add_button, self._rename_button, self._delete_button):
            buttons.addWidget(button, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(self._list)
        layout.addLayout(buttons)

        self._update_buttons()

    def current_curve_id(self) -> str | None:
        """Return the id of the highlighted curve, or None."""
        item = self._list.currentItem()
        return None if item is None else str(item.data(_CURVE_ID_ROLE))

    def refresh_theme(self) -> None:
        """Update button icons after a theme switch."""
        self._add_button.setIcon(make_icon("plus"))

    def retranslate_ui(self) -> None:
        """Refresh button labels for the active language."""
        self._add_button.setText(tr("curves.add"))
        self._rename_button.setText(tr("curves.rename"))
        self._delete_button.setText(tr("curves.delete"))

    def set_curves(self, curves: Sequence[Curve], active_curve_id: str | None) -> None:
        """Rebuild the list from the given curves and highlight the active one."""
        self._list.blockSignals(True)
        try:
            self._list.clear()
            for curve in curves:
                item = QListWidgetItem()
                item.setData(_CURVE_ID_ROLE, curve.id)
                item.setSizeHint(QSize(0, _ROW_HEIGHT))
                self._list.addItem(item)
                row = CurveRowWidget(curve, self.visibility_toggled.emit, self._list)
                self._list.setItemWidget(item, row)
                if curve.id == active_curve_id:
                    self._list.setCurrentItem(item)
        finally:
            self._list.blockSignals(False)
        self._update_buttons()

    def _emit_for_current(self, signal: pyqtSignal) -> Callable[[], None]:
        def emit() -> None:
            curve_id = self.current_curve_id()
            if curve_id is not None:
                signal.emit(curve_id)

        return emit

    def _handle_current_item_changed(
        self, current: QListWidgetItem | None, _previous: QListWidgetItem | None
    ) -> None:
        self._update_buttons()
        if current is None:
            return
        curve_id = str(current.data(_CURVE_ID_ROLE))
        # Deferred: selecting a curve triggers a list rebuild.
        QTimer.singleShot(0, partial(self.curve_selected.emit, curve_id))

    def _update_buttons(self) -> None:
        has_selection = self._list.currentItem() is not None
        self._rename_button.setEnabled(has_selection)
        self._delete_button.setEnabled(has_selection)

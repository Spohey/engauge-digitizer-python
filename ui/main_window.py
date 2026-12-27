"""Main application window: menus, toolbar, canvas, side panel, and status bar."""

from __future__ import annotations

from functools import partial
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QKeyEvent,
    QKeySequence,
)
from PyQt6.QtWidgets import (
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QStatusBar,
    QTextEdit,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import config
from controllers.app_controller import AppController
from core.models import AppMode, AxisCalibration, Curve
from ui.canvas import ImageCanvas, extract_first_image_path, ndarray_to_qpixmap
from ui.dialogs.calibration_dialog import CalibrationPointDialog
from ui.formatting import PLACEHOLDER, format_number
from ui.icons import make_icon
from ui.styles import Theme, ThemeMode, apply_theme, current_theme_mode, save_theme
from ui.widgets.auto_trace_panel import AutoTracePanel
from ui.widgets.calibration_panel import CalibrationPanel
from ui.widgets.collapsible_section import CollapsibleSection
from ui.widgets.curve_panel import CurvePanel
from ui.widgets.data_table import DataTablePanel

MODE_LABELS: dict[AppMode, str] = {
    AppMode.SELECT_PAN: "Select/Pan",
    AppMode.CALIBRATE_AXES: "Calibrate Axes",
    AppMode.ADD_POINT: "Add Point",
    AppMode.AUTO_TRACE: "Auto-Trace",
}
MODE_ICONS: dict[AppMode, str] = {
    AppMode.SELECT_PAN: "pan",
    AppMode.CALIBRATE_AXES: "calibrate",
    AppMode.ADD_POINT: "add_point",
    AppMode.AUTO_TRACE: "auto_trace",
}
MODE_SHORTCUT_KEYS: dict[AppMode, str] = {
    AppMode.SELECT_PAN: "mode_select_pan",
    AppMode.CALIBRATE_AXES: "mode_calibrate",
    AppMode.ADD_POINT: "mode_add_point",
    AppMode.AUTO_TRACE: "mode_auto_trace",
}
EXPORT_FORMATS: tuple[tuple[str, str, str], ...] = (
    ("csv", "Export as CSV...", ".csv"),
    ("xlsx", "Export as Excel (XLSX)...", ".xlsx"),
    ("json", "Export as JSON...", ".json"),
)
PROJECT_SUFFIX = ".digproj.json"
STATUS_MESSAGE_TIMEOUT_MS = 6000


class MainWindow(QMainWindow):
    """Top-level window. Delegates every user action to the AppController."""

    def __init__(self, controller: AppController, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._controller = controller
        self._last_dir = str(Path.home())
        self._mode_actions: dict[AppMode, QAction] = {}
        self._themed_actions: list[tuple[QAction, str]] = []
        self._sections: list[CollapsibleSection] = []

        self.setWindowTitle(config.WINDOW_TITLE)
        self.setWindowIcon(make_icon("calibrate", Theme.ACCENT))
        self.resize(1440, 900)
        self.setMinimumSize(1024, 640)
        self.setAcceptDrops(True)

        self._canvas = ImageCanvas(self)
        self.setCentralWidget(self._canvas)

        self._create_actions()
        self._create_menus()
        self._create_toolbar()
        self._create_side_panel()
        self._create_status_bar()
        self._connect_signals()

        self._controller.initialize()
        self._update_title()

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def _make_action(
        self,
        text: str,
        slot: object = None,
        shortcuts: tuple[str, ...] = (),
        icon_name: str | None = None,
        tip: str | None = None,
        checkable: bool = False,
    ) -> QAction:
        action = QAction(text, self)
        if icon_name:
            action.setIcon(make_icon(icon_name))
            self._themed_actions.append((action, icon_name))
        if shortcuts:
            action.setShortcuts([QKeySequence(s) for s in shortcuts])
        tooltip = tip or text.replace("...", "")
        if shortcuts:
            tooltip = f"{tooltip} ({shortcuts[0]})"
        action.setToolTip(tooltip)
        action.setStatusTip(tip or text)
        action.setCheckable(checkable)
        if callable(slot):
            action.triggered.connect(lambda _checked=False, fn=slot: fn())
        return action

    def _create_actions(self) -> None:
        sc = config.SHORTCUTS
        self._new_project_act = self._make_action("New Project", self._new_project, (sc["new_project"],))
        self._open_image_act = self._make_action(
            "Open Image", self._open_image, (sc["open_image"],), "open_image", "Open a plot image"
        )
        self._open_project_act = self._make_action(
            "Open Project...", self._open_project, (sc["open_project"],)
        )
        self._save_project_act = self._make_action(
            "Save Project", self._save_project, (sc["save_project"],), "save", "Save the project"
        )
        self._save_project_as_act = self._make_action(
            "Save Project As...", self._save_project_as, (sc["save_project_as"],)
        )
        self._exit_act = self._make_action("Exit", self.close, (sc["exit"],))

        self._undo_act = self._make_action("Undo", self._controller.undo, (sc["undo"],), "undo")
        self._redo_act = self._make_action(
            "Redo", self._controller.redo, (sc["redo"], "Ctrl+Shift+Z"), "redo"
        )
        self._delete_point_act = self._make_action(
            "Delete Selected Point", self._delete_selected_point, (sc["delete_selected"],)
        )
        # Keep Delete from intercepting text/number inputs; handled via keyPressEvent.
        self._delete_point_act.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)

        self._zoom_in_act = self._make_action(
            "Zoom In", self._canvas.zoom_in, (sc["zoom_in"], "Ctrl+="), "zoom_in"
        )
        self._zoom_out_act = self._make_action(
            "Zoom Out", self._canvas.zoom_out, (sc["zoom_out"],), "zoom_out"
        )
        self._zoom_fit_act = self._make_action(
            "Zoom to Fit", self._canvas.fit_to_view, (sc["zoom_fit"],), "zoom_fit"
        )
        self._magnifier_act = self._make_action(
            "Show Magnifier",
            shortcuts=("M",),
            tip="Show zoomed cursor magnifier in digitizing modes",
            checkable=True,
        )
        self._magnifier_act.setChecked(self._canvas.loupe_enabled)
        self._magnifier_act.toggled.connect(self._canvas.set_loupe_enabled)

        self._theme_act = self._make_action(
            "Dark Mode",
            tip="Toggle between Dark and Light themes",
            checkable=True,
        )
        self._theme_act.setChecked(current_theme_mode() is ThemeMode.DARK)
        self._theme_act.toggled.connect(self._on_theme_toggled)
        self._sync_theme_action_appearance()

        self._mode_group = QActionGroup(self)
        self._mode_group.setExclusive(True)
        for mode, label in MODE_LABELS.items():
            action = self._make_action(
                label,
                partial(self._controller.set_mode, mode),
                (sc[MODE_SHORTCUT_KEYS[mode]],),
                MODE_ICONS[mode],
                checkable=True,
            )
            self._mode_group.addAction(action)
            self._mode_actions[mode] = action

        self._clear_calibration_act = self._make_action(
            "Clear Calibration", self._controller.clear_calibration
        )

        self._export_actions: list[QAction] = []
        for fmt, label, _suffix in EXPORT_FORMATS:
            shortcuts = (sc["export_data"],) if fmt == "csv" else ()
            self._export_actions.append(
                self._make_action(label, partial(self._export, fmt), shortcuts)
            )

        self._guide_act = self._make_action("Usage Guide", self._show_usage_guide, ("F1",))
        self._about_act = self._make_action("About", self._show_about)

    def _create_menus(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("&File")
        for action in (self._new_project_act, self._open_image_act, self._open_project_act):
            file_menu.addAction(action)
        file_menu.addSeparator()
        file_menu.addAction(self._save_project_act)
        file_menu.addAction(self._save_project_as_act)
        file_menu.addSeparator()
        file_menu.addAction(self._exit_act)

        edit_menu = menu_bar.addMenu("&Edit")
        edit_menu.addAction(self._undo_act)
        edit_menu.addAction(self._redo_act)
        edit_menu.addSeparator()
        edit_menu.addAction(self._delete_point_act)

        self._view_menu = menu_bar.addMenu("&View")
        for action in (self._zoom_in_act, self._zoom_out_act, self._zoom_fit_act):
            self._view_menu.addAction(action)
        self._view_menu.addSeparator()
        self._view_menu.addAction(self._magnifier_act)
        self._view_menu.addAction(self._theme_act)
        self._view_menu.addSeparator()

        tools_menu = menu_bar.addMenu("&Tools")
        for action in self._mode_actions.values():
            tools_menu.addAction(action)
        tools_menu.addSeparator()
        tools_menu.addAction(self._clear_calibration_act)

        self._export_menu = menu_bar.addMenu("E&xport")
        for action in self._export_actions:
            self._export_menu.addAction(action)

        help_menu = menu_bar.addMenu("&Help")
        help_menu.addAction(self._guide_act)
        help_menu.addAction(self._about_act)

        self._corner_label = QLabel(self)
        self._corner_label.setObjectName("menuCornerLabel")
        menu_bar.setCornerWidget(self._corner_label, Qt.Corner.TopRightCorner)

    def _create_toolbar(self) -> None:
        toolbar = QToolBar("Main Toolbar", self)
        toolbar.setObjectName("mainToolbar")
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setIconSize(QSize(16, 16))
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        toolbar.toggleViewAction().setText("Toolbar")
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)

        toolbar.addAction(self._open_image_act)
        toolbar.addAction(self._save_project_act)
        toolbar.addSeparator()
        for action in self._mode_actions.values():
            toolbar.addAction(action)
        toolbar.addSeparator()

        icon_only = (
            self._undo_act,
            self._redo_act,
            None,
            self._zoom_in_act,
            self._zoom_out_act,
            self._zoom_fit_act,
        )
        for action in icon_only:
            if action is None:
                toolbar.addSeparator()
                continue
            toolbar.addAction(action)
            button = toolbar.widgetForAction(action)
            if isinstance(button, QToolButton):
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        toolbar.addSeparator()

        export_button = QToolButton(toolbar)
        export_button.setObjectName("exportButton")
        export_button.setText("Export")
        export_button.setIcon(make_icon("export", "#FFFFFF"))
        export_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        export_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        export_menu = QMenu(export_button)
        for action in self._export_actions:
            export_menu.addAction(action)
        export_button.setMenu(export_menu)
        toolbar.addWidget(export_button)

        spacer = QWidget(toolbar)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        self._theme_button = QToolButton(toolbar)
        self._theme_button.setDefaultAction(self._theme_act)
        self._theme_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        toolbar.addWidget(self._theme_button)

        self._view_menu.addAction(toolbar.toggleViewAction())

    def _create_side_panel(self) -> None:
        self._curve_panel = CurvePanel()
        self._auto_trace_panel = AutoTracePanel()
        self._calibration_panel = CalibrationPanel()
        self._data_table_panel = DataTablePanel()

        container = QWidget()
        container.setObjectName("sidePanel")
        container.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._sections = [
            CollapsibleSection("Curves", self._curve_panel),
            CollapsibleSection("Auto-Trace Settings", self._auto_trace_panel),
            CollapsibleSection("Calibration Status", self._calibration_panel),
            CollapsibleSection("Points", self._data_table_panel),
        ]
        for section in self._sections:
            layout.addWidget(section)
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setObjectName("sideScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(container)

        dock = QDockWidget("Side Panel", self)
        dock.setObjectName("sideDock")
        dock.setTitleBarWidget(QWidget(dock))  # Hide the native dock title bar.
        dock.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        dock.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea)
        dock.setMinimumWidth(280)
        dock.setWidget(scroll)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)
        self.resizeDocks([dock], [300], Qt.Orientation.Horizontal)

        toggle = dock.toggleViewAction()
        toggle.setText("Side Panel")
        self._view_menu.addAction(toggle)

    def _create_status_bar(self) -> None:
        status_bar = QStatusBar(self)
        status_bar.setSizeGripEnabled(False)
        self.setStatusBar(status_bar)

        container = QWidget(status_bar)
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        def field(name: str, min_width: int = 0) -> QLabel:
            label = QLabel(container)
            label.setObjectName(name)
            if min_width:
                label.setMinimumWidth(min_width)
            return label

        self._mode_label = field("statusFieldLeft", 150)
        self._mode_label.setTextFormat(Qt.TextFormat.RichText)
        self._cursor_label = field("statusFieldLeft", 170)
        self._data_label = field("statusFieldLeft", 230)
        self._message_label = field("statusMessage")
        self._zoom_label = field("statusFieldRight", 100)
        self._active_label = field("statusFieldRight", 150)

        for widget in (self._mode_label, self._cursor_label, self._data_label):
            layout.addWidget(widget)
        layout.addWidget(self._message_label, 1)
        layout.addWidget(self._zoom_label)
        layout.addWidget(self._active_label)
        status_bar.addWidget(container, 1)

        self._message_timer = QTimer(self)
        self._message_timer.setSingleShot(True)
        self._message_timer.timeout.connect(self._message_label.clear)

        self._on_cursor_left()
        self._on_zoom_changed(100.0)

    def _connect_signals(self) -> None:
        c = self._controller
        c.image_loaded.connect(self._on_image_loaded)
        c.mode_changed.connect(self._on_mode_changed)
        c.calibration_updated.connect(self._on_calibration_updated)
        c.curves_updated.connect(self._on_curves_updated)
        c.history_changed.connect(self._on_history_changed)
        c.cursor_coords_updated.connect(self._on_cursor_coords)
        c.trace_color_picked.connect(self._auto_trace_panel.set_picked_color)
        c.dirty_changed.connect(lambda _dirty: self._update_title())
        c.error_occurred.connect(self._show_error)
        c.status_message.connect(self._show_status_message)

        self._canvas.canvas_clicked.connect(self._on_canvas_clicked)
        self._canvas.cursor_moved.connect(c.update_cursor)
        self._canvas.cursor_left.connect(self._on_cursor_left)
        self._canvas.point_moved.connect(c.move_point)
        self._canvas.calibration_point_moved.connect(c.move_calibration_point)
        self._canvas.delete_selected_requested.connect(self._delete_selected_point)
        self._canvas.escape_pressed.connect(self._handle_escape)
        self._canvas.zoom_changed.connect(self._on_zoom_changed)
        self._canvas.image_dropped.connect(self._open_dropped_image)

        self._curve_panel.curve_selected.connect(c.select_curve)
        self._curve_panel.visibility_toggled.connect(c.toggle_curve_visibility)
        self._curve_panel.add_requested.connect(lambda: c.create_curve())
        self._curve_panel.rename_requested.connect(self._rename_curve)
        self._curve_panel.delete_requested.connect(self._delete_curve)

        self._auto_trace_panel.pick_color_requested.connect(
            partial(c.set_mode, AppMode.AUTO_TRACE)
        )
        self._auto_trace_panel.run_requested.connect(c.run_auto_trace)
        self._calibration_panel.scales_changed.connect(c.set_axis_scales)
        self._data_table_panel.delete_point_requested.connect(c.delete_point)
        self._data_table_panel.sort_by_x_requested.connect(c.sort_curve_points_by_x)

    # ------------------------------------------------------------------
    # Controller -> UI handlers
    # ------------------------------------------------------------------

    def _on_image_loaded(self, _path: str) -> None:
        image = self._controller.image
        self._canvas.set_image(None if image is None else ndarray_to_qpixmap(image))
        # Fit again once layout has settled (e.g., when loading before show()).
        QTimer.singleShot(0, self._canvas.fit_to_view)
        self._update_title()

    def _on_mode_changed(self, mode: AppMode) -> None:
        action = self._mode_actions.get(mode)
        if action is not None:
            action.setChecked(True)
        self._canvas.set_mode(mode)
        self._auto_trace_panel.set_pick_active(mode is AppMode.AUTO_TRACE)
        self._mode_label.setText(
            f'<span style="color:{Theme.ACCENT};">\u25CF</span>&nbsp;Mode: {MODE_LABELS[mode]}'
        )

    def _on_calibration_updated(self, calibration: AxisCalibration) -> None:
        self._canvas.set_calibration_points(calibration.points)
        self._calibration_panel.set_calibration(calibration)

    def _on_curves_updated(self, curves: list[Curve], active_curve_id: str | None) -> None:
        self._canvas.set_curves(curves, active_curve_id)
        self._curve_panel.set_curves(curves, active_curve_id)
        active = next((curve for curve in curves if curve.id == active_curve_id), None)
        self._data_table_panel.set_curve(active, self._controller.calibration.is_complete)
        if active is None:
            self._active_label.setText(f"Active Curve: {PLACEHOLDER}")
        else:
            self._active_label.setText(f"Active Curve: {len(active.points)} pts")
            self._active_label.setToolTip(active.name)

    def _on_history_changed(self, can_undo: bool, can_redo: bool) -> None:
        self._undo_act.setEnabled(can_undo)
        self._redo_act.setEnabled(can_redo)
        undo_desc = self._controller.undo_description
        redo_desc = self._controller.redo_description
        self._undo_act.setToolTip(f"Undo {undo_desc}" if undo_desc else "Undo")
        self._redo_act.setToolTip(f"Redo {redo_desc}" if redo_desc else "Redo")

    def _on_cursor_coords(
        self, pixel_x: float, pixel_y: float, data_x: float | None, data_y: float | None
    ) -> None:
        self._cursor_label.setText(f"Cursor: {pixel_x:.0f}, {pixel_y:.0f} px")
        self._data_label.setText(
            f"Data: x = {format_number(data_x)}, y = {format_number(data_y)}"
        )

    def _on_cursor_left(self) -> None:
        self._cursor_label.setText(f"Cursor: {PLACEHOLDER}")
        self._data_label.setText(f"Data: {PLACEHOLDER}")

    def _on_zoom_changed(self, percent: float) -> None:
        self._zoom_label.setText(f"Zoom: {percent:.0f}%")

    def _sync_theme_action_appearance(self) -> None:
        is_dark = current_theme_mode() is ThemeMode.DARK
        self._theme_act.setIcon(make_icon("sun" if is_dark else "moon"))
        self._theme_act.setToolTip(
            "Switch to Light Mode" if is_dark else "Switch to Dark Mode"
        )

    def _on_theme_toggled(self, dark_enabled: bool) -> None:
        mode = ThemeMode.DARK if dark_enabled else ThemeMode.LIGHT
        self.apply_theme_mode(mode)

    def apply_theme_mode(self, mode: ThemeMode) -> None:
        """Switch between Dark and Light themes live and persist the choice."""
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_theme(app, mode)
        save_theme(mode)

        self._theme_act.blockSignals(True)
        self._theme_act.setChecked(mode is ThemeMode.DARK)
        self._theme_act.blockSignals(False)
        self._sync_theme_action_appearance()

        for action, icon_name in self._themed_actions:
            action.setIcon(make_icon(icon_name))
        for section in self._sections:
            section.refresh_theme()
        self._curve_panel.refresh_theme()
        self._auto_trace_panel.refresh_theme()
        self._calibration_panel.set_calibration(self._controller.calibration)
        self._canvas.refresh_theme()
        self._on_curves_updated(
            self._controller.curves,
            None if self._controller.active_curve is None else self._controller.active_curve.id,
        )
        self._show_status_message(f"Switched to {mode.value.title()} Mode.")

    def _show_error(self, message: str) -> None:
        QMessageBox.warning(self, "Engauge Digitizer", message)

    def _show_status_message(self, message: str) -> None:
        self._message_label.setText(message)
        self._message_timer.start(STATUS_MESSAGE_TIMEOUT_MS)

    def _update_title(self) -> None:
        image_path = self._controller.image_path
        project_path = self._controller.project_path
        dirty = "*" if self._controller.is_dirty else ""
        display_name = (
            Path(image_path).name
            if image_path
            else (project_path.name if project_path is not None else None)
        )
        if display_name:
            self.setWindowTitle(f"{display_name}{dirty} \u2014 {config.WINDOW_TITLE}")
            self._corner_label.setText(f"{display_name}{dirty}   {config.WINDOW_TITLE}")
        else:
            self.setWindowTitle(config.WINDOW_TITLE)
            self._corner_label.setText(config.WINDOW_TITLE)
        self._corner_label.adjustSize()
        self.menuBar().updateGeometry()

    # ------------------------------------------------------------------
    # Canvas interaction
    # ------------------------------------------------------------------

    def _on_canvas_clicked(self, x: float, y: float) -> None:
        mode = self._controller.mode
        if mode is AppMode.CALIBRATE_AXES:
            self._prompt_calibration_point(x, y)
        elif mode is AppMode.ADD_POINT:
            self._controller.add_point(x, y)
        elif mode is AppMode.AUTO_TRACE:
            self._controller.pick_trace_color(int(x), int(y))

    def _prompt_calibration_point(self, x: float, y: float) -> None:
        calibration = self._controller.calibration
        existing = {point.id: point for point in calibration.points}
        default_id = self._controller.next_calibration_point_id()
        if default_id is None:
            # All points set: default to replacing the nearest reference point.
            nearest = min(
                calibration.points,
                key=lambda p: (p.pixel_x - x) ** 2 + (p.pixel_y - y) ** 2,
            )
            default_id = nearest.id

        dialog = CalibrationPointDialog(
            x, y, default_id, existing, calibration.x_scale, calibration.y_scale, self
        )
        if dialog.exec() != CalibrationPointDialog.DialogCode.Accepted:
            return
        values = dialog.values()
        if values is None:
            return
        point_id, data_x, data_y = values
        self._controller.add_calibration_point(x, y, data_x, data_y, point_id)

    def _handle_escape(self) -> None:
        """Return to Select/Pan mode and clear any active point or marker selection."""
        self._canvas.clear_selection()
        self._data_table_panel.clear_selection()
        if self._controller.mode is not AppMode.SELECT_PAN:
            self._controller.set_mode(AppMode.SELECT_PAN)

    @staticmethod
    def _is_text_input_focused() -> bool:
        """Return True when focus is inside a text or numeric editor widget."""
        focus = QApplication.focusWidget()
        if focus is None:
            return False
        if isinstance(focus, (QLineEdit, QAbstractSpinBox, QTextEdit, QPlainTextEdit)):
            return True
        if isinstance(focus, QComboBox) and focus.isEditable():
            return True
        return False

    def _delete_selected_point(self) -> None:
        selected = self._canvas.selected_point()
        if selected is not None:
            self._controller.delete_point(*selected)
            return
        table_point_id = self._data_table_panel.selected_point_id()
        active_curve = self._controller.active_curve
        if table_point_id is not None and active_curve is not None:
            self._controller.delete_point(active_curve.id, table_point_id)
            return
        self._show_status_message("Select a point on the canvas or in the Points table to delete it.")

    # ------------------------------------------------------------------
    # Curve dialogs
    # ------------------------------------------------------------------

    def _rename_curve(self, curve_id: str) -> None:
        curve = next((c for c in self._controller.curves if c.id == curve_id), None)
        if curve is None:
            return
        name, ok = QInputDialog.getText(
            self, "Rename Curve", "Curve name:", QLineEdit.EchoMode.Normal, curve.name
        )
        if ok and name.strip() and name.strip() != curve.name:
            self._controller.rename_curve(curve_id, name)

    def _delete_curve(self, curve_id: str) -> None:
        curve = next((c for c in self._controller.curves if c.id == curve_id), None)
        if curve is None:
            return
        answer = QMessageBox.question(
            self,
            "Delete Curve",
            f"Delete curve '{curve.name}' and its {len(curve.points)} point(s)?\n"
            "You can undo this action.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._controller.delete_curve(curve_id)

    # ------------------------------------------------------------------
    # File actions
    # ------------------------------------------------------------------

    def open_image_path(self, path: str) -> None:
        """Load an image from a path (used for command-line arguments and drag-and-drop)."""
        if self._controller.load_image(path):
            self._last_dir = str(Path(path).resolve().parent)

    def _open_dropped_image(self, path: str) -> None:
        """Open a dropped image using the same unsaved-changes flow as Open Image."""
        if not self._confirm_discard_changes():
            return
        self.open_image_path(path)

    def _confirm_discard_changes(self) -> bool:
        if not self._controller.is_dirty:
            return True
        answer = QMessageBox.question(
            self,
            "Unsaved Changes",
            "The current project has unsaved changes. Save them first?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if answer == QMessageBox.StandardButton.Save:
            return self._save_project()
        return answer == QMessageBox.StandardButton.Discard

    def _new_project(self) -> None:
        if self._confirm_discard_changes():
            self._controller.new_project()

    def _open_image(self) -> None:
        if not self._confirm_discard_changes():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Image", self._last_dir, config.IMAGE_FILE_FILTER
        )
        if path:
            self.open_image_path(path)

    def _open_project(self) -> None:
        if not self._confirm_discard_changes():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "Open Project", self._last_dir, config.PROJECT_FILE_FILTER
        )
        if path and self._controller.load_project(path):
            self._last_dir = str(Path(path).resolve().parent)

    def _save_project(self) -> bool:
        if self._controller.project_path is None:
            return self._save_project_as()
        return self._controller.save_project()

    def _save_project_as(self) -> bool:
        image_path = self._controller.image_path
        stem = Path(image_path).stem if image_path else "untitled"
        suggested = str(Path(self._last_dir) / f"{stem}{PROJECT_SUFFIX}")
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Project As", suggested, config.PROJECT_FILE_FILTER
        )
        if not path:
            return False
        if not path.lower().endswith(".json"):
            path += PROJECT_SUFFIX
        if self._controller.save_project(path):
            self._last_dir = str(Path(path).resolve().parent)
            return True
        return False

    def _export(self, fmt: str) -> None:
        suffix = next(s for f, _label, s in EXPORT_FORMATS if f == fmt)
        image_path = self._controller.image_path
        stem = Path(image_path).stem if image_path else "digitized_data"
        suggested = str(Path(self._last_dir) / f"{stem}_data{suffix}")
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Data", suggested, config.EXPORT_FILE_FILTERS[fmt]
        )
        if not path:
            return
        if not path.lower().endswith(suffix):
            path += suffix
        if self._controller.export_data(path, fmt):
            self._last_dir = str(Path(path).resolve().parent)

    # ------------------------------------------------------------------
    # Help
    # ------------------------------------------------------------------

    def _show_usage_guide(self) -> None:
        QMessageBox.information(
            self,
            "Usage Guide",
            "1. File \u2192 Open Image to load a plot (PNG, JPG, BMP, TIFF).\n"
            "2. Calibrate Axes (2): click three reference points and enter their data values.\n"
            "    P1 = origin, P2 = a point on the X axis, P3 = a point on the Y axis.\n"
            "3. Add Point (3): click on the curve to digitize points into the active curve.\n"
            "4. Auto-Trace (4): click the curve to pick its color, then 'Run Auto-Trace'.\n"
            "5. Select/Pan (1): drag points to move them, drag the background to pan.\n"
            "    Press Delete to remove the selected point.\n"
            "6. Export your data as CSV, Excel, or JSON.\n\n"
            "Mouse wheel zooms; middle mouse button pans in any mode.",
        )

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            "About",
            f"<b>{config.WINDOW_TITLE}</b><br>"
            "A pure-Python plot digitizer built with PyQt6, OpenCV, NumPy, and pandas.<br><br>"
            "Extract numeric data from images of graphs via 3-point axis calibration, "
            "manual point picking, and HSV-based auto-tracing.",
        )

    # ------------------------------------------------------------------
    # Qt events
    # ------------------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is None:
            return
        key = event.key()
        mods = event.modifiers()
        disallowed_mods = (
            Qt.KeyboardModifier.ControlModifier
            | Qt.KeyboardModifier.AltModifier
            | Qt.KeyboardModifier.MetaModifier
        )

        if key == Qt.Key.Key_Escape:
            self._handle_escape()
            event.accept()
            return

        if not self._is_text_input_focused() and not (mods & disallowed_mods):
            if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                if (
                    self._canvas.selected_point() is not None
                    or self._data_table_panel.selected_point_id() is not None
                ):
                    self._delete_selected_point()
                    event.accept()
                    return

            step = 5.0 if (mods & Qt.KeyboardModifier.ShiftModifier) else 1.0
            deltas = {
                Qt.Key.Key_Up: (0.0, -step),
                Qt.Key.Key_Down: (0.0, step),
                Qt.Key.Key_Left: (-step, 0.0),
                Qt.Key.Key_Right: (step, 0.0),
            }
            if key in deltas and self._canvas.nudge_selected(*deltas[key]):
                event.accept()
                return

        super().keyPressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent | None) -> None:
        if event is None:
            return
        if extract_first_image_path(event.mimeData()) is not None:
            event.acceptProposedAction()
            self._canvas.set_drag_hover(True)
        else:
            self._canvas.set_drag_hover(False)
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent | None) -> None:
        if event is None:
            return
        if extract_first_image_path(event.mimeData()) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent | None) -> None:
        self._canvas.set_drag_hover(False)
        if event is not None:
            event.accept()

    def dropEvent(self, event: QDropEvent | None) -> None:
        self._canvas.set_drag_hover(False)
        if event is None:
            return
        image_path = extract_first_image_path(event.mimeData())
        if image_path is None:
            event.ignore()
            return
        event.acceptProposedAction()
        QTimer.singleShot(0, lambda path=image_path: self._open_dropped_image(path))

    def closeEvent(self, event: QCloseEvent | None) -> None:
        if event is None:
            return
        if self._confirm_discard_changes():
            event.accept()
        else:
            event.ignore()

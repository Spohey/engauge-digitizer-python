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
from ui.canvas import (
    ImageCanvas,
    extract_first_image_path,
    ndarray_to_qpixmap,
    qimage_to_bgr_ndarray,
)
from ui.dialogs.calibration_dialog import CalibrationPointDialog
from ui.formatting import PLACEHOLDER, format_number
from ui.i18n import Language, current_language, save_language, set_language, tr
from ui.icons import make_icon
from ui.styles import Theme, ThemeMode, apply_theme, current_theme_mode, save_theme
from ui.widgets.auto_trace_panel import AutoTracePanel
from ui.widgets.calibration_panel import CalibrationPanel
from ui.widgets.collapsible_section import CollapsibleSection
from ui.widgets.curve_panel import CurvePanel
from ui.widgets.data_table import DataTablePanel

MODE_LABEL_KEYS: dict[AppMode, str] = {
    AppMode.SELECT_PAN: "mode.select_pan",
    AppMode.CALIBRATE_AXES: "mode.calibrate_axes",
    AppMode.ADD_POINT: "mode.add_point",
    AppMode.AUTO_TRACE: "mode.auto_trace",
    AppMode.PERSPECTIVE_DESKEW: "mode.perspective_deskew",
}
TOOLBAR_MODES: tuple[AppMode, ...] = (
    AppMode.SELECT_PAN,
    AppMode.CALIBRATE_AXES,
    AppMode.ADD_POINT,
    AppMode.AUTO_TRACE,
)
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
    ("csv", "action.export_csv", ".csv"),
    ("xlsx", "action.export_xlsx", ".xlsx"),
    ("json", "action.export_json", ".json"),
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
        self._translatable_actions: list[tuple[QAction, str, str | None, tuple[str, ...]]] = []
        self._sections: list[tuple[CollapsibleSection, str]] = []
        self._last_zoom_percent: float = 100.0
        self._last_cursor: tuple[float, float, float | None, float | None] | None = None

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
        text_key: str,
        slot: object = None,
        shortcuts: tuple[str, ...] = (),
        icon_name: str | None = None,
        tip_key: str | None = None,
        checkable: bool = False,
    ) -> QAction:
        action = QAction(self)
        if icon_name:
            action.setIcon(make_icon(icon_name))
            self._themed_actions.append((action, icon_name))
        if shortcuts:
            action.setShortcuts([QKeySequence(s) for s in shortcuts])
        action.setCheckable(checkable)
        if callable(slot):
            action.triggered.connect(lambda _checked=False, fn=slot: fn())
        self._translatable_actions.append((action, text_key, tip_key, shortcuts))
        self._apply_action_text(action, text_key, tip_key, shortcuts)
        return action

    @staticmethod
    def _apply_action_text(
        action: QAction,
        text_key: str,
        tip_key: str | None,
        shortcuts: tuple[str, ...],
    ) -> None:
        label = tr(text_key)
        tip = tr(tip_key) if tip_key else label.replace("...", "")
        tooltip = f"{tip} ({shortcuts[0]})" if shortcuts else tip
        action.setText(label)
        action.setToolTip(tooltip)
        action.setStatusTip(tip)

    def _create_actions(self) -> None:
        sc = config.SHORTCUTS
        self._new_project_act = self._make_action("action.new_project", self._new_project, (sc["new_project"],))
        self._open_image_act = self._make_action(
            "action.open_image", self._open_image, (sc["open_image"],), "open_image", "action.open_image.tip"
        )
        self._open_project_act = self._make_action(
            "action.open_project", self._open_project, (sc["open_project"],)
        )
        self._save_project_act = self._make_action(
            "action.save_project", self._save_project, (sc["save_project"],), "save", "action.save_project.tip"
        )
        self._save_project_as_act = self._make_action(
            "action.save_project_as", self._save_project_as, (sc["save_project_as"],)
        )
        self._exit_act = self._make_action("action.exit", self.close, (sc["exit"],))

        self._undo_act = self._make_action("action.undo", self._controller.undo, (sc["undo"],), "undo")
        self._redo_act = self._make_action(
            "action.redo", self._controller.redo, (sc["redo"], "Ctrl+Shift+Z"), "redo"
        )
        self._delete_point_act = self._make_action(
            "action.delete_point", self._delete_selected_point, (sc["delete_selected"],)
        )
        # Keep Delete from intercepting text/number inputs; handled via keyPressEvent.
        self._delete_point_act.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)

        self._paste_image_act = self._make_action(
            "action.paste_image",
            self._paste_image_from_clipboard,
            ("Ctrl+V",),
            tip_key="action.paste_image.tip",
        )
        # Keep Ctrl+V from intercepting text/number inputs; handled via keyPressEvent.
        self._paste_image_act.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)

        self._zoom_in_act = self._make_action(
            "action.zoom_in", self._canvas.zoom_in, (sc["zoom_in"], "Ctrl+="), "zoom_in"
        )
        self._zoom_out_act = self._make_action(
            "action.zoom_out", self._canvas.zoom_out, (sc["zoom_out"],), "zoom_out"
        )
        self._zoom_fit_act = self._make_action(
            "action.zoom_fit", self._canvas.fit_to_view, (sc["zoom_fit"],), "zoom_fit"
        )
        self._magnifier_act = self._make_action(
            "action.show_magnifier",
            shortcuts=("M",),
            tip_key="action.show_magnifier.tip",
            checkable=True,
        )
        self._magnifier_act.setChecked(self._canvas.loupe_enabled)
        self._magnifier_act.toggled.connect(self._canvas.set_loupe_enabled)

        self._theme_act = self._make_action(
            "action.dark_mode",
            tip_key="action.dark_mode.tip",
            checkable=True,
        )
        self._theme_act.setChecked(current_theme_mode() is ThemeMode.DARK)
        self._theme_act.toggled.connect(self._on_theme_toggled)
        self._sync_theme_action_appearance()

        self._lang_group = QActionGroup(self)
        self._lang_group.setExclusive(True)
        self._lang_actions: dict[Language, QAction] = {}
        for lang, key in ((Language.EN, "action.language.en"), (Language.TR, "action.language.tr")):
            act = self._make_action(key, partial(self.apply_language, lang), checkable=True)
            act.setChecked(current_language() is lang)
            self._lang_group.addAction(act)
            self._lang_actions[lang] = act

        self._mode_group = QActionGroup(self)
        self._mode_group.setExclusive(True)
        for mode in TOOLBAR_MODES:
            label_key = MODE_LABEL_KEYS[mode]
            action = self._make_action(
                label_key,
                partial(self._controller.set_mode, mode),
                (sc[MODE_SHORTCUT_KEYS[mode]],),
                MODE_ICONS[mode],
                checkable=True,
            )
            self._mode_group.addAction(action)
            self._mode_actions[mode] = action

        self._clear_calibration_act = self._make_action(
            "action.clear_calibration", self._controller.clear_calibration
        )
        self._rotate_cw_act = self._make_action(
            "action.rotate_cw", partial(self._rotate_image, True)
        )
        self._rotate_ccw_act = self._make_action(
            "action.rotate_ccw", partial(self._rotate_image, False)
        )
        self._deskew_act = self._make_action(
            "action.deskew",
            self._start_perspective_deskew,
            tip_key="action.deskew.tip",
            checkable=True,
        )
        self._mode_group.addAction(self._deskew_act)
        self._mode_actions[AppMode.PERSPECTIVE_DESKEW] = self._deskew_act

        self._reset_transform_act = self._make_action(
            "action.reset_transform", self._reset_image_transform
        )
        self._reset_transform_act.setEnabled(False)

        self._export_actions: list[QAction] = []
        for fmt, label_key, _suffix in EXPORT_FORMATS:
            shortcuts = (sc["export_data"],) if fmt == "csv" else ()
            self._export_actions.append(
                self._make_action(label_key, partial(self._export, fmt), shortcuts)
            )

        self._guide_act = self._make_action("action.usage_guide", self._show_usage_guide, ("F1",))
        self._about_act = self._make_action("action.about", self._show_about)

    def _create_menus(self) -> None:
        menu_bar = self.menuBar()

        self._file_menu = menu_bar.addMenu(tr("menu.file"))
        for action in (self._new_project_act, self._open_image_act, self._open_project_act):
            self._file_menu.addAction(action)
        self._file_menu.addSeparator()
        self._file_menu.addAction(self._save_project_act)
        self._file_menu.addAction(self._save_project_as_act)
        self._file_menu.addSeparator()
        self._file_menu.addAction(self._exit_act)

        self._edit_menu = menu_bar.addMenu(tr("menu.edit"))
        self._edit_menu.addAction(self._undo_act)
        self._edit_menu.addAction(self._redo_act)
        self._edit_menu.addSeparator()
        self._edit_menu.addAction(self._paste_image_act)
        self._edit_menu.addAction(self._delete_point_act)

        self._view_menu = menu_bar.addMenu(tr("menu.view"))
        for action in (self._zoom_in_act, self._zoom_out_act, self._zoom_fit_act):
            self._view_menu.addAction(action)
        self._view_menu.addSeparator()
        self._view_menu.addAction(self._magnifier_act)
        self._view_menu.addAction(self._theme_act)
        self._language_menu = self._view_menu.addMenu(tr("menu.language"))
        for lang_act in self._lang_actions.values():
            self._language_menu.addAction(lang_act)
        self._view_menu.addSeparator()

        self._tools_menu = menu_bar.addMenu(tr("menu.tools"))
        for mode in TOOLBAR_MODES:
            self._tools_menu.addAction(self._mode_actions[mode])
        self._tools_menu.addSeparator()
        self._tools_menu.addAction(self._rotate_cw_act)
        self._tools_menu.addAction(self._rotate_ccw_act)
        self._tools_menu.addAction(self._deskew_act)
        self._tools_menu.addAction(self._reset_transform_act)
        self._tools_menu.addSeparator()
        self._tools_menu.addAction(self._clear_calibration_act)

        self._export_menu = menu_bar.addMenu(tr("menu.export"))
        for action in self._export_actions:
            self._export_menu.addAction(action)

        self._help_menu = menu_bar.addMenu(tr("menu.help"))
        self._help_menu.addAction(self._guide_act)
        self._help_menu.addAction(self._about_act)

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
        self._toolbar_toggle_act = toolbar.toggleViewAction()
        self._toolbar_toggle_act.setText(tr("action.toolbar"))
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)

        toolbar.addAction(self._open_image_act)
        toolbar.addAction(self._save_project_act)
        toolbar.addSeparator()
        for mode in TOOLBAR_MODES:
            toolbar.addAction(self._mode_actions[mode])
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

        self._export_button = QToolButton(toolbar)
        self._export_button.setObjectName("exportButton")
        self._export_button.setText(tr("action.export"))
        self._export_button.setIcon(make_icon("export", "#FFFFFF"))
        self._export_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._export_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        export_menu = QMenu(self._export_button)
        for action in self._export_actions:
            export_menu.addAction(action)
        self._export_button.setMenu(export_menu)
        toolbar.addWidget(self._export_button)

        spacer = QWidget(toolbar)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        self._lang_button = QToolButton(toolbar)
        self._lang_button.setText(current_language().value.upper())
        self._lang_button.setToolTip(tr("action.lang_button.tip"))
        self._lang_button.clicked.connect(self._toggle_language)
        toolbar.addWidget(self._lang_button)

        self._theme_button = QToolButton(toolbar)
        self._theme_button.setDefaultAction(self._theme_act)
        self._theme_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        toolbar.addWidget(self._theme_button)

        self._view_menu.addAction(self._toolbar_toggle_act)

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
            (CollapsibleSection(tr("section.curves"), self._curve_panel), "section.curves"),
            (CollapsibleSection(tr("section.auto_trace"), self._auto_trace_panel), "section.auto_trace"),
            (CollapsibleSection(tr("section.calibration"), self._calibration_panel), "section.calibration"),
            (CollapsibleSection(tr("section.points"), self._data_table_panel), "section.points"),
        ]
        for section, _key in self._sections:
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

        self._side_panel_toggle_act = dock.toggleViewAction()
        self._side_panel_toggle_act.setText(tr("action.side_panel"))
        self._view_menu.addAction(self._side_panel_toggle_act)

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
        c.deskew_points_updated.connect(self._canvas.set_deskew_points)
        c.image_transform_changed.connect(self._reset_transform_act.setEnabled)
        c.dirty_changed.connect(lambda _dirty: self._update_title())
        c.error_occurred.connect(self._show_error)
        c.status_message.connect(self._show_status_message)

        self._canvas.canvas_clicked.connect(self._on_canvas_clicked)
        self._canvas.cursor_moved.connect(c.update_cursor)
        self._canvas.cursor_left.connect(self._on_cursor_left)
        self._canvas.point_moved.connect(c.move_point)
        self._canvas.point_delete_requested.connect(c.delete_point)
        self._canvas.calibration_point_moved.connect(c.move_calibration_point)
        self._canvas.delete_selected_requested.connect(self._delete_selected_point)
        self._canvas.escape_pressed.connect(self._handle_escape)
        self._canvas.paste_requested.connect(self._paste_image_from_clipboard)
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
        mode_text = tr("status.mode", mode=tr(MODE_LABEL_KEYS[mode]))
        self._mode_label.setText(
            f'<span style="color:{Theme.ACCENT};">\u25CF</span>&nbsp;{mode_text}'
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
            self._active_label.setText(tr("status.active_curve_empty", placeholder=PLACEHOLDER))
        else:
            self._active_label.setText(tr("status.active_curve", count=len(active.points)))
            self._active_label.setToolTip(active.name)

    def _on_history_changed(self, can_undo: bool, can_redo: bool) -> None:
        self._undo_act.setEnabled(can_undo)
        self._redo_act.setEnabled(can_redo)
        undo_desc = self._controller.undo_description
        redo_desc = self._controller.redo_description
        self._undo_act.setToolTip(
            tr("action.undo_desc", desc=undo_desc) if undo_desc else tr("action.undo")
        )
        self._redo_act.setToolTip(
            tr("action.redo_desc", desc=redo_desc) if redo_desc else tr("action.redo")
        )

    def _on_cursor_coords(
        self, pixel_x: float, pixel_y: float, data_x: float | None, data_y: float | None
    ) -> None:
        self._last_cursor = (pixel_x, pixel_y, data_x, data_y)
        self._cursor_label.setText(
            tr("status.cursor", x=f"{pixel_x:.0f}", y=f"{pixel_y:.0f}")
        )
        self._data_label.setText(
            tr("status.data", x=format_number(data_x), y=format_number(data_y))
        )

    def _on_cursor_left(self) -> None:
        self._last_cursor = None
        self._cursor_label.setText(tr("status.cursor_empty", placeholder=PLACEHOLDER))
        self._data_label.setText(tr("status.data_empty", placeholder=PLACEHOLDER))

    def _on_zoom_changed(self, percent: float) -> None:
        self._last_zoom_percent = percent
        self._zoom_label.setText(tr("status.zoom", pct=f"{percent:.0f}"))

    def _sync_theme_action_appearance(self) -> None:
        is_dark = current_theme_mode() is ThemeMode.DARK
        self._theme_act.setIcon(make_icon("sun" if is_dark else "moon"))
        self._theme_act.setToolTip(
            tr("action.switch_light") if is_dark else tr("action.switch_dark")
        )

    def _toggle_language(self) -> None:
        next_lang = Language.TR if current_language() is Language.EN else Language.EN
        self.apply_language(next_lang)

    def apply_language(self, language: Language) -> None:
        """Switch UI language live without restarting and persist the preference."""
        set_language(language)
        save_language(language)
        self.retranslate_ui()
        self._show_status_message(tr("status.lang_changed"))

    def retranslate_ui(self) -> None:
        """Update all visible UI texts across menus, toolbar, panels, canvas, and status bar."""
        self._file_menu.setTitle(tr("menu.file"))
        self._edit_menu.setTitle(tr("menu.edit"))
        self._view_menu.setTitle(tr("menu.view"))
        self._language_menu.setTitle(tr("menu.language"))
        self._tools_menu.setTitle(tr("menu.tools"))
        self._export_menu.setTitle(tr("menu.export"))
        self._help_menu.setTitle(tr("menu.help"))

        for action, text_key, tip_key, shortcuts in self._translatable_actions:
            self._apply_action_text(action, text_key, tip_key, shortcuts)
        self._sync_theme_action_appearance()

        for lang, act in self._lang_actions.items():
            act.setChecked(lang is current_language())
        self._lang_button.setText(current_language().value.upper())
        self._lang_button.setToolTip(tr("action.lang_button.tip"))
        self._export_button.setText(tr("action.export"))
        self._toolbar_toggle_act.setText(tr("action.toolbar"))
        self._side_panel_toggle_act.setText(tr("action.side_panel"))

        for section, title_key in self._sections:
            section.set_title(tr(title_key))
            section.refresh_theme()
        self._curve_panel.retranslate_ui()
        self._auto_trace_panel.retranslate_ui()
        self._calibration_panel.retranslate_ui()
        self._data_table_panel.retranslate_ui()

        self._on_mode_changed(self._controller.mode)
        self._on_curves_updated(
            self._controller.curves,
            None if self._controller.active_curve is None else self._controller.active_curve.id,
        )
        self._on_history_changed(self._undo_act.isEnabled(), self._redo_act.isEnabled())
        if self._last_cursor is not None:
            self._on_cursor_coords(*self._last_cursor)
        else:
            self._on_cursor_left()
        self._on_zoom_changed(self._last_zoom_percent)
        self._canvas.viewport().update()
        self._update_title()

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
        for section, _key in self._sections:
            section.refresh_theme()
        self._curve_panel.refresh_theme()
        self._auto_trace_panel.refresh_theme()
        self._calibration_panel.set_calibration(self._controller.calibration)
        self._canvas.refresh_theme()
        self._on_curves_updated(
            self._controller.curves,
            None if self._controller.active_curve is None else self._controller.active_curve.id,
        )
        self._show_status_message(
            tr("status.theme_dark") if mode is ThemeMode.DARK else tr("status.theme_light")
        )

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
        elif mode is AppMode.PERSPECTIVE_DESKEW:
            self._controller.add_deskew_corner(x, y)

    def _confirm_image_transform(self) -> bool:
        """Warn the user if rotating/deskewing/resetting will clear existing annotations."""
        if not self._controller.has_annotations:
            return True
        answer = QMessageBox.question(
            self,
            tr("dialog.transform_warn.title"),
            tr("dialog.transform_warn.body"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def _rotate_image(self, clockwise: bool) -> None:
        if self._controller.image is None:
            self._controller.rotate_image(clockwise=clockwise)
            return
        if self._confirm_image_transform():
            self._controller.rotate_image(clockwise=clockwise)

    def _start_perspective_deskew(self) -> None:
        if self._controller.image is None:
            self._controller.set_mode(AppMode.SELECT_PAN)
            self._show_status_message("Open an image first (File \u2192 Open Image).")
            return
        if not self._confirm_image_transform():
            self._controller.set_mode(AppMode.SELECT_PAN)
            return
        self._controller.clear_deskew_points()
        self._controller.set_mode(AppMode.PERSPECTIVE_DESKEW)
        self._show_status_message(tr("status.deskew_prompt"))

    def _reset_image_transform(self) -> None:
        if not self._controller.can_reset_image_transform:
            return
        if self._confirm_image_transform():
            self._controller.reset_image_transform()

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
        self._controller.clear_deskew_points()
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
        self._show_status_message(tr("status.select_point_to_delete"))

    # ------------------------------------------------------------------
    # Curve dialogs
    # ------------------------------------------------------------------

    def _rename_curve(self, curve_id: str) -> None:
        curve = next((c for c in self._controller.curves if c.id == curve_id), None)
        if curve is None:
            return
        name, ok = QInputDialog.getText(
            self,
            tr("dialog.rename.title"),
            tr("dialog.rename.prompt"),
            QLineEdit.EchoMode.Normal,
            curve.name,
        )
        if ok and name.strip() and name.strip() != curve.name:
            self._controller.rename_curve(curve_id, name)

    def _delete_curve(self, curve_id: str) -> None:
        curve = next((c for c in self._controller.curves if c.id == curve_id), None)
        if curve is None:
            return
        answer = QMessageBox.question(
            self,
            tr("dialog.delete_curve.title"),
            tr("dialog.delete_curve.body", name=curve.name, count=len(curve.points)),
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

    def _paste_image_from_clipboard(self) -> None:
        """Load an image from the system clipboard into the canvas if available."""
        clipboard = QApplication.clipboard()
        if clipboard is None:
            self._show_status_message(tr("status.clipboard_empty"))
            return
        qimage = clipboard.image()
        if qimage.isNull():
            self._show_status_message(tr("status.clipboard_empty"))
            return
        if not self._confirm_discard_changes():
            return
        try:
            image_bgr = qimage_to_bgr_ndarray(qimage)
        except ValueError:
            self._show_status_message(tr("status.clipboard_empty"))
            return
        if self._controller.load_image_array(image_bgr):
            self._show_status_message(tr("status.clipboard_pasted"))

    def _confirm_discard_changes(self) -> bool:
        if not self._controller.is_dirty:
            return True
        answer = QMessageBox.question(
            self,
            tr("dialog.unsaved.title"),
            tr("dialog.unsaved.body"),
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
            self, tr("dialog.open_image.title"), self._last_dir, config.IMAGE_FILE_FILTER
        )
        if path:
            self.open_image_path(path)

    def _open_project(self) -> None:
        if not self._confirm_discard_changes():
            return
        path, _ = QFileDialog.getOpenFileName(
            self, tr("dialog.open_project.title"), self._last_dir, config.PROJECT_FILE_FILTER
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
            self, tr("dialog.save_project.title"), suggested, config.PROJECT_FILE_FILTER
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
            self, tr("dialog.export.title"), suggested, config.EXPORT_FILE_FILTERS[fmt]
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
            tr("dialog.guide.title"),
            tr("dialog.guide.body"),
        )

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            tr("dialog.about.title"),
            tr("dialog.about.body", title=config.WINDOW_TITLE),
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

        if (
            not self._is_text_input_focused()
            and key == Qt.Key.Key_V
            and (mods & Qt.KeyboardModifier.ControlModifier)
            and not (mods & (Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier))
        ):
            self._paste_image_from_clipboard()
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

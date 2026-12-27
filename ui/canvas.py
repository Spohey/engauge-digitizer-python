"""Interactive QGraphicsView canvas: image display, zoom/pan, crosshair, and markers.

The canvas is a passive view. It renders state pushed to it by the main window
and reports user interactions through Qt signals; it never mutates the project
state or calls core/services directly.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QEvent, QMimeData, QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QContextMenuEvent,
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QFont,
    QFontMetricsF,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QWheelEvent,
)
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsSceneMouseEvent,
    QGraphicsView,
    QMenu,
    QStyleOptionGraphicsItem,
    QWidget,
)

import config
from core.models import AppMode, CalibrationPoint, Curve
from ui.formatting import format_number
from ui.i18n import tr
from ui.styles import Theme

PointMovedCallback = Callable[[str, str, float, float], None]
CalibrationPointMovedCallback = Callable[[str, float, float], None]

# Zoom level above which pixels are drawn without smoothing for precise digitizing.
_PIXELATED_ZOOM_THRESHOLD: float = 2.0


def extract_first_image_path(mime_data: QMimeData | None) -> str | None:
    """Return the first local file path with a supported image extension, or None."""
    if mime_data is None or not mime_data.hasUrls():
        return None
    for url in mime_data.urls():
        if not url.isLocalFile():
            continue
        path = Path(url.toLocalFile())
        if path.is_file() and path.suffix.lower() in config.SUPPORTED_IMAGE_EXTENSIONS:
            return str(path)
    return None


def qimage_to_bgr_ndarray(qimage: QImage) -> np.ndarray:
    """Convert a non-null QImage into a contiguous OpenCV BGR uint8 ndarray.

    Handles 4-byte scanline padding (``bytesPerLine``) so images with odd widths
    convert without row skew.
    """
    if qimage.isNull():
        raise ValueError("Cannot convert a null QImage.")
    rgb_image = qimage.convertToFormat(QImage.Format.Format_RGB888)
    width = rgb_image.width()
    height = rgb_image.height()
    stride = rgb_image.bytesPerLine()
    ptr = rgb_image.constBits()
    if ptr is None:
        raise ValueError("Failed to read QImage pixel buffer.")
    ptr.setsize(stride * height)
    raw = np.frombuffer(ptr, dtype=np.uint8).reshape((height, stride))
    rgb = raw[:, : width * 3].reshape((height, width, 3))
    return np.ascontiguousarray(rgb[:, :, ::-1])


def ndarray_to_qpixmap(image_bgr: np.ndarray) -> QPixmap:
    """Convert an OpenCV BGR uint8 image array into a QPixmap."""
    if image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
        raise ValueError("Expected a 3-channel BGR image array.")
    rgb = np.ascontiguousarray(image_bgr[:, :, ::-1])
    height, width = rgb.shape[:2]
    buffer = rgb.tobytes()
    qimage = QImage(buffer, width, height, 3 * width, QImage.Format.Format_RGB888)
    # copy() detaches the QImage from the temporary Python buffer.
    return QPixmap.fromImage(qimage.copy())


class PointItem(QGraphicsEllipseItem):
    """Digitized data point marker with constant on-screen size and drag support."""

    def __init__(
        self,
        curve_id: str,
        point_id: str,
        x: float,
        y: float,
        color: str,
        radius: float,
        movable: bool,
        is_active: bool,
        bounds: QRectF,
        on_moved: PointMovedCallback,
    ) -> None:
        super().__init__(-radius, -radius, radius * 2.0, radius * 2.0)
        self.curve_id = curve_id
        self.point_id = point_id
        self._fill = QColor(color)
        self._bounds = bounds
        self._on_moved = on_moved
        self._press_pos: QPointF | None = None

        self.setPos(x, y)
        self.setZValue(10 if is_active else 5)
        self.setOpacity(1.0 if is_active else 0.7)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, movable)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, movable)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, movable)
        if movable:
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        else:
            self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def boundingRect(self) -> QRectF:
        return self.rect().adjusted(-2.0, -2.0, 2.0, 2.0)

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: object) -> object:
        # Keep dragged points clamped inside the image area.
        if (
            change == QGraphicsItem.GraphicsItemChange.ItemPositionChange
            and isinstance(value, QPointF)
            and not self._bounds.isNull()
        ):
            x = min(max(value.x(), self._bounds.left()), self._bounds.right())
            y = min(max(value.y(), self._bounds.top()), self._bounds.bottom())
            return QPointF(x, y)
        return super().itemChange(change, value)

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        self._press_pos = QPointF(self.pos())
        super().mousePressEvent(event)
        # Enforce single selection so only one point is dragged and committed.
        scene = self.scene()
        if scene is not None:
            for item in scene.selectedItems():
                if item is not self:
                    item.setSelected(False)
        self.setSelected(True)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        start = self._press_pos
        self._press_pos = None
        if start is None or self.pos() == start:
            return
        curve_id, point_id = self.curve_id, self.point_id
        new_x, new_y = self.pos().x(), self.pos().y()
        callback = self._on_moved
        # Defer the commit: the controller rebuilds all items in response, and
        # this item must not be deleted while its own event handler is running.
        QTimer.singleShot(0, lambda: callback(curve_id, point_id, new_x, new_y))

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.isSelected():
            painter.setPen(QPen(QColor("#FFFFFF"), 2.0))
        else:
            painter.setPen(QPen(QColor(0, 0, 0, 170), 1.0))
        painter.setBrush(QBrush(self._fill))
        painter.drawEllipse(self.rect())


class CalibrationMarkerItem(QGraphicsItem):
    """Calibration reference marker (target circle + crosshair + data label)."""

    RADIUS: float = 9.0

    def __init__(
        self,
        point: CalibrationPoint,
        movable: bool,
        bounds: QRectF,
        on_moved: CalibrationPointMovedCallback,
        label_on_left: bool = False,
    ) -> None:
        super().__init__()
        self.point_id = point.id
        self._bounds = bounds
        self._on_moved = on_moved
        self._press_pos: QPointF | None = None

        self.setPos(point.pixel_x, point.pixel_y)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, movable)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, movable)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, movable)
        if movable:
            self.setCursor(Qt.CursorShape.SizeAllCursor)
        else:
            self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.setZValue(20)

        self._color = QColor(config.CALIBRATION_MARKER_COLOR)
        self._font = QFont(Theme.MONO_FONT_FAMILY, 8)
        self._label = (
            f"{point.id} ({format_number(point.data_x)}, {format_number(point.data_y)})"
        )

        metrics = QFontMetricsF(self._font)
        label_w = metrics.horizontalAdvance(self._label) + 12.0
        label_h = metrics.height() + 4.0
        label_x = -self.RADIUS - label_w - 5.0 if label_on_left else self.RADIUS + 5.0
        self._label_rect = QRectF(
            label_x, -self.RADIUS - label_h - 2.0, label_w, label_h
        )
        extent = self.RADIUS + 6.0
        self._bounds_rect = (
            QRectF(-extent, -extent, extent * 2.0, extent * 2.0)
            .united(self._label_rect)
            .adjusted(-2.0, -2.0, 2.0, 2.0)
        )

    def boundingRect(self) -> QRectF:
        return self._bounds_rect

    def shape(self) -> QPainterPath:
        """Hit-test area covering both the target crosshair and its label box."""
        path = QPainterPath()
        hit_r = self.RADIUS + 5.0
        path.addEllipse(QPointF(0.0, 0.0), hit_r, hit_r)
        path.addRect(self._label_rect)
        return path

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: object) -> object:
        # Keep dragged calibration markers clamped inside the image area.
        if (
            change == QGraphicsItem.GraphicsItemChange.ItemPositionChange
            and isinstance(value, QPointF)
            and not self._bounds.isNull()
        ):
            x = min(max(value.x(), self._bounds.left()), self._bounds.right())
            y = min(max(value.y(), self._bounds.top()), self._bounds.bottom())
            return QPointF(x, y)
        return super().itemChange(change, value)

    def mousePressEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        self._press_pos = QPointF(self.pos())
        super().mousePressEvent(event)
        scene = self.scene()
        if scene is not None:
            for item in scene.selectedItems():
                if item is not self:
                    item.setSelected(False)
        self.setSelected(True)

    def mouseReleaseEvent(self, event: QGraphicsSceneMouseEvent) -> None:
        super().mouseReleaseEvent(event)
        start = self._press_pos
        self._press_pos = None
        if start is None or self.pos() == start:
            return
        point_id = self.point_id
        new_x, new_y = self.pos().x(), self.pos().y()
        callback = self._on_moved
        # Defer commit because rebuilding markers replaces this item.
        QTimer.singleShot(0, lambda: callback(point_id, new_x, new_y))

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Target circle with a crosshair extending past its edge.
        if self.isSelected():
            painter.setPen(QPen(QColor("#FFFFFF"), 3.2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(QPointF(0.0, 0.0), self.RADIUS, self.RADIUS)

        painter.setPen(QPen(self._color, 2.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(0.0, 0.0), self.RADIUS, self.RADIUS)
        extent = self.RADIUS + 5.0
        painter.drawLine(QPointF(-extent, 0.0), QPointF(extent, 0.0))
        painter.drawLine(QPointF(0.0, -extent), QPointF(0.0, extent))

        # Label box, e.g. "P1 (0, 0)".
        bg = QColor(Theme.PANEL_BG)
        bg.setAlpha(235)
        painter.setPen(QPen(self._color, 1.5 if self.isSelected() else 1.0))
        painter.setBrush(bg)
        painter.drawRoundedRect(self._label_rect, 2.0, 2.0)
        painter.setFont(self._font)
        painter.drawText(self._label_rect, Qt.AlignmentFlag.AlignCenter, self._label)


class ImageCanvas(QGraphicsView):
    """Zoomable, pannable plot canvas with crosshair cursor and point overlays."""

    canvas_clicked = pyqtSignal(float, float)
    cursor_moved = pyqtSignal(float, float)
    cursor_left = pyqtSignal()
    point_moved = pyqtSignal(str, str, float, float)
    point_delete_requested = pyqtSignal(str, str)  # curve_id, point_id
    calibration_point_moved = pyqtSignal(str, float, float)
    delete_selected_requested = pyqtSignal()
    escape_pressed = pyqtSignal()
    paste_requested = pyqtSignal()
    zoom_changed = pyqtSignal(float)
    image_dropped = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("canvas")

        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)

        self._pixmap_item: QGraphicsPixmapItem | None = None
        self._point_items: list[PointItem] = []
        self._calibration_items: list[CalibrationMarkerItem] = []
        self._curves: list[Curve] = []
        self._active_curve_id: str | None = None
        self._calibration_points: list[CalibrationPoint] = []
        self._deskew_points: list[tuple[float, float]] = []

        self._mode: AppMode = AppMode.SELECT_PAN
        self._loupe_enabled: bool = True
        self._drag_hover_active: bool = False
        self._cursor_scene_pos: QPointF | None = None
        self._pan_anchor: QPointF | None = None

        self.setRenderHints(
            QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
        )
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        # Full updates keep the crosshair overlay free of redraw artifacts.
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setBackgroundBrush(QColor(Theme.CANVAS_BG))
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setAcceptDrops(True)
        self._apply_mode_interaction()

    # ------------------------------------------------------------------
    # Public state API
    # ------------------------------------------------------------------

    @property
    def has_image(self) -> bool:
        """Return True when an image is displayed."""
        return self._pixmap_item is not None

    @property
    def zoom_percent(self) -> float:
        """Return the current zoom level as a percentage."""
        return self.transform().m11() * 100.0

    def set_image(self, pixmap: QPixmap | None) -> None:
        """Display a new image (or clear the canvas) and fit it to the view."""
        self._scene.clear()
        self._point_items.clear()
        self._calibration_items.clear()
        self._pixmap_item = None
        self.resetTransform()

        if pixmap is None or pixmap.isNull():
            self._scene.setSceneRect(QRectF())
            self._emit_zoom()
            self.viewport().update()
            return

        self._pixmap_item = self._scene.addPixmap(pixmap)
        self._pixmap_item.setZValue(0)
        self._scene.setSceneRect(QRectF(pixmap.rect()))
        self._render_calibration()
        self._render_points()
        self.fit_to_view()

    def set_mode(self, mode: AppMode) -> None:
        """Switch interaction behavior for the given application mode."""
        self._mode = mode
        self._apply_mode_interaction()
        self._render_calibration()
        self._render_points()
        self.viewport().update()

    @property
    def loupe_enabled(self) -> bool:
        """Return True when the cursor magnifier overlay is enabled."""
        return self._loupe_enabled

    def set_loupe_enabled(self, enabled: bool) -> None:
        """Enable or disable the cursor magnifier overlay."""
        self._loupe_enabled = bool(enabled)
        self.viewport().update()

    def set_drag_hover(self, active: bool) -> None:
        """Show or hide the drag-and-drop visual overlay on the canvas."""
        active_flag = bool(active)
        if self._drag_hover_active != active_flag:
            self._drag_hover_active = active_flag
            self.viewport().update()

    def refresh_theme(self) -> None:
        """Re-apply theme-dependent canvas background and overlay colors."""
        self.setBackgroundBrush(QColor(Theme.CANVAS_BG))
        self._scene.update()
        self.viewport().update()

    def set_calibration_points(self, points: Sequence[CalibrationPoint]) -> None:
        """Render P1/P2/P3 calibration markers."""
        self._calibration_points = list(points)
        self._render_calibration()

    def set_deskew_points(self, points: Sequence[tuple[float, float]]) -> None:
        """Update in-progress 4-point perspective deskew corner markers."""
        self._deskew_points = [(float(x), float(y)) for x, y in points]
        self.viewport().update()

    def set_curves(self, curves: Sequence[Curve], active_curve_id: str | None) -> None:
        """Render digitized points of all visible curves."""
        self._curves = list(curves)
        self._active_curve_id = active_curve_id
        self._render_points()

    def selected_point(self) -> tuple[str, str] | None:
        """Return ``(curve_id, point_id)`` of the selected point, or None."""
        for item in self._scene.selectedItems():
            if isinstance(item, PointItem):
                return item.curve_id, item.point_id
        return None

    def selected_calibration_point(self) -> str | None:
        """Return the ``point_id`` (P1/P2/P3) of the selected calibration marker, or None."""
        for item in self._scene.selectedItems():
            if isinstance(item, CalibrationMarkerItem):
                return item.point_id
        return None

    def clear_selection(self) -> None:
        """Clear any selected data point or calibration marker on the canvas."""
        self._scene.clearSelection()

    def nudge_selected(self, dx: float, dy: float) -> bool:
        """Move the currently selected data or calibration point by ``(dx, dy)`` pixels.

        Returns True if a selected marker was nudged, False otherwise.
        """
        bounds = self._scene.sceneRect()
        for item in self._scene.selectedItems():
            if isinstance(item, (PointItem, CalibrationMarkerItem)):
                pos = item.pos()
                new_x = pos.x() + dx
                new_y = pos.y() + dy
                if not bounds.isNull():
                    new_x = min(max(new_x, bounds.left()), bounds.right())
                    new_y = min(max(new_y, bounds.top()), bounds.bottom())
                if new_x == pos.x() and new_y == pos.y():
                    return True
                if isinstance(item, PointItem):
                    self.point_moved.emit(item.curve_id, item.point_id, new_x, new_y)
                else:
                    self.calibration_point_moved.emit(item.point_id, new_x, new_y)
                return True
        return False

    # ------------------------------------------------------------------
    # Zoom
    # ------------------------------------------------------------------

    def zoom_in(self) -> None:
        self._zoom_by(config.CANVAS_ZOOM_FACTOR)

    def zoom_out(self) -> None:
        self._zoom_by(1.0 / config.CANVAS_ZOOM_FACTOR)

    def fit_to_view(self) -> None:
        """Scale the view so the whole image is visible."""
        if self._pixmap_item is None:
            return
        self.resetTransform()
        self.fitInView(self._pixmap_item, Qt.AspectRatioMode.KeepAspectRatio)
        self._emit_zoom()

    def _zoom_by(self, factor: float) -> None:
        if self._pixmap_item is None:
            return
        current = self.transform().m11()
        target = min(max(current * factor, config.CANVAS_MIN_ZOOM), config.CANVAS_MAX_ZOOM)
        relative = target / current
        if abs(relative - 1.0) < 1e-9:
            return
        self.scale(relative, relative)
        self._emit_zoom()

    def _emit_zoom(self) -> None:
        if self._pixmap_item is not None:
            mode = (
                Qt.TransformationMode.FastTransformation
                if self.transform().m11() >= _PIXELATED_ZOOM_THRESHOLD
                else Qt.TransformationMode.SmoothTransformation
            )
            self._pixmap_item.setTransformationMode(mode)
        self.zoom_changed.emit(self.zoom_percent)

    # ------------------------------------------------------------------
    # Rendering helpers
    # ------------------------------------------------------------------

    def _apply_mode_interaction(self) -> None:
        if self._mode is AppMode.SELECT_PAN:
            # Hand-drag panning only starts when no movable item accepts the press.
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        else:
            self.setDragMode(QGraphicsView.DragMode.NoDrag)
            self._scene.clearSelection()
            self.viewport().setCursor(Qt.CursorShape.CrossCursor)

    def _render_calibration(self) -> None:
        selected = self.selected_calibration_point()
        for item in self._calibration_items:
            self._scene.removeItem(item)
        self._calibration_items.clear()
        if self._pixmap_item is None:
            return
        movable = self._mode is AppMode.SELECT_PAN
        bounds = self._scene.sceneRect()
        scene_width = bounds.width()
        for point in self._calibration_points:
            label_on_left = scene_width > 0 and point.pixel_x > scene_width * 0.7
            marker = CalibrationMarkerItem(
                point,
                movable=movable,
                bounds=bounds,
                on_moved=self.calibration_point_moved.emit,
                label_on_left=label_on_left,
            )
            self._scene.addItem(marker)
            self._calibration_items.append(marker)
            if movable and selected == point.id:
                marker.setSelected(True)

    def _render_points(self) -> None:
        selected = self.selected_point()
        for item in self._point_items:
            self._scene.removeItem(item)
        self._point_items.clear()
        if self._pixmap_item is None:
            return

        movable = self._mode is AppMode.SELECT_PAN
        bounds = self._scene.sceneRect()
        for curve in self._curves:
            if not curve.visible:
                continue
            is_active = curve.id == self._active_curve_id
            radius = config.POINT_MARKER_RADIUS_PX if is_active else config.POINT_MARKER_RADIUS_PX - 1.0
            for point in curve.points:
                item = PointItem(
                    curve_id=curve.id,
                    point_id=point.id,
                    x=point.pixel_x,
                    y=point.pixel_y,
                    color=curve.color,
                    radius=radius,
                    movable=movable,
                    is_active=is_active,
                    bounds=bounds,
                    on_moved=self.point_moved.emit,
                )
                self._scene.addItem(item)
                self._point_items.append(item)
                if movable and selected == (curve.id, point.id):
                    item.setSelected(True)

    def _is_inside_image(self, pos: QPointF) -> bool:
        return self._pixmap_item is not None and self._scene.sceneRect().contains(pos)

    def _find_point_item_at(
        self, viewport_pos: QPoint, max_distance_px: float = 10.0
    ) -> PointItem | None:
        """Return the nearest visible PointItem within ``max_distance_px`` of ``viewport_pos``."""
        best_item: PointItem | None = None
        best_dist_sq = max_distance_px * max_distance_px
        vx, vy = float(viewport_pos.x()), float(viewport_pos.y())
        for item in self._point_items:
            item_vp = self.mapFromScene(item.pos())
            dx = item_vp.x() - vx
            dy = item_vp.y() - vy
            dist_sq = dx * dx + dy * dy
            if dist_sq <= best_dist_sq:
                best_dist_sq = dist_sq
                best_item = item
        return best_item

    def contextMenuEvent(self, event: QContextMenuEvent | None) -> None:
        """Show a localized Delete Point context menu when right-clicking a curve point."""
        if event is None or self._pixmap_item is None:
            return
        item = self._find_point_item_at(event.pos())
        if item is None:
            event.ignore()
            return

        menu = QMenu(self)
        delete_action = menu.addAction(tr("points.delete_context"))
        chosen = menu.exec(event.globalPos())
        if chosen is delete_action:
            curve_id, point_id = item.curve_id, item.point_id
            QTimer.singleShot(0, lambda: self.point_delete_requested.emit(curve_id, point_id))
        event.accept()

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        super().drawBackground(painter, rect)
        if self._pixmap_item is not None:
            return
        painter.save()
        painter.resetTransform()
        painter.setPen(QColor(Theme.TEXT_MUTED))
        painter.setFont(QFont(Theme.UI_FONT_FAMILY, 11))
        painter.drawText(
            self.viewport().rect(),
            Qt.AlignmentFlag.AlignCenter,
            tr("canvas.empty_hint"),
        )
        painter.restore()

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        super().drawForeground(painter, rect)
        if self._drag_hover_active:
            self._draw_drop_overlay(painter)
            return

        if self._deskew_points and self._pixmap_item is not None:
            self._draw_deskew_overlay(painter)

        pos = self._cursor_scene_pos
        if pos is None or self._pixmap_item is None or self._pan_anchor is not None:
            return

        painter.save()
        color = QColor(config.CROSSHAIR_COLOR)
        color.setAlpha(150)
        pen = QPen(color, 0)  # Cosmetic 1px pen, independent of zoom.
        painter.setPen(pen)
        painter.drawLine(QPointF(rect.left(), pos.y()), QPointF(rect.right(), pos.y()))
        painter.drawLine(QPointF(pos.x(), rect.top()), QPointF(pos.x(), rect.bottom()))

        # Reticle circle with a constant on-screen radius.
        scale = self.transform().m11() or 1.0
        reticle_color = QColor(Theme.TEXT)
        reticle_color.setAlpha(200)
        reticle_pen = QPen(reticle_color, 0, Qt.PenStyle.DashLine)
        painter.setPen(reticle_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        radius = 9.0 / scale
        painter.drawEllipse(pos, radius, radius)
        painter.restore()

        if (
            self._loupe_enabled
            and self._mode
            in (
                AppMode.CALIBRATE_AXES,
                AppMode.ADD_POINT,
                AppMode.AUTO_TRACE,
                AppMode.PERSPECTIVE_DESKEW,
            )
            and self._is_inside_image(pos)
        ):
            self._draw_magnifier(painter, pos)

    def _draw_deskew_overlay(self, painter: QPainter) -> None:
        """Draw numbered corner markers and connecting lines for 4-point deskew."""
        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        vp_pts = [QPointF(self.mapFromScene(x, y)) for x, y in self._deskew_points]
        accent = QColor(Theme.ACCENT)
        if len(vp_pts) >= 2:
            line_pen = QPen(accent, 1.5, Qt.PenStyle.DashLine)
            painter.setPen(line_pen)
            for idx in range(len(vp_pts) - 1):
                painter.drawLine(vp_pts[idx], vp_pts[idx + 1])

        font = QFont(Theme.MONO_FONT_FAMILY, 8, QFont.Weight.Bold)
        painter.setFont(font)
        for idx, pt in enumerate(vp_pts, start=1):
            painter.setPen(QPen(QColor("#FFFFFF"), 1.5))
            painter.setBrush(accent)
            painter.drawEllipse(pt, 9.0, 9.0)
            painter.drawText(
                QRectF(pt.x() - 9.0, pt.y() - 9.0, 18.0, 18.0),
                Qt.AlignmentFlag.AlignCenter,
                str(idx),
            )
        painter.restore()

    def _draw_drop_overlay(self, painter: QPainter) -> None:
        """Draw a subtle dashed frame and prompt when a valid image is dragged over."""
        vp_rect = QRectF(self.viewport().rect())
        if vp_rect.isEmpty():
            return

        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        tint = QColor(Theme.ACCENT)
        tint.setAlpha(20)
        painter.fillRect(vp_rect, tint)

        frame_rect = vp_rect.adjusted(12.0, 12.0, -12.0, -12.0)
        border_pen = QPen(QColor(Theme.ACCENT), 2.0, Qt.PenStyle.DashLine)
        painter.setPen(border_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(frame_rect, 6.0, 6.0)

        label = tr("canvas.drop_hint")
        font = QFont(Theme.UI_FONT_FAMILY, 11, QFont.Weight.DemiBold)
        painter.setFont(font)
        metrics = QFontMetricsF(font)
        pill_w = metrics.horizontalAdvance(label) + 32.0
        pill_h = metrics.height() + 16.0
        pill_rect = QRectF(
            vp_rect.center().x() - pill_w / 2.0,
            vp_rect.center().y() - pill_h / 2.0,
            pill_w,
            pill_h,
        )

        pill_bg = QColor(Theme.PANEL_BG)
        pill_bg.setAlpha(235)
        painter.setPen(QPen(QColor(Theme.ACCENT), 1.0))
        painter.setBrush(pill_bg)
        painter.drawRoundedRect(pill_rect, 5.0, 5.0)
        painter.setPen(QColor(Theme.TEXT))
        painter.drawText(pill_rect, Qt.AlignmentFlag.AlignCenter, label)
        painter.restore()

    def _draw_magnifier(self, painter: QPainter, scene_pos: QPointF) -> None:
        """Draw a zoomed pixel-crisp square loupe near the cursor in viewport space."""
        if self._pixmap_item is None:
            return
        pixmap = self._pixmap_item.pixmap()
        if pixmap.isNull():
            return

        loupe_size = float(config.LOUPE_SIZE_PX)
        magnification = float(config.LOUPE_MAGNIFICATION)
        offset = 20.0
        margin = 10.0

        vp = self.mapFromScene(scene_pos)
        vp_rect = self.viewport().rect()

        # Place bottom-right of cursor by default; flip inward near viewport edges.
        x = vp.x() + offset
        if x + loupe_size + margin > vp_rect.width():
            x = vp.x() - offset - loupe_size
        y = vp.y() + offset
        if y + loupe_size + margin > vp_rect.height():
            y = vp.y() - offset - loupe_size

        x = min(max(x, margin), max(margin, vp_rect.width() - loupe_size - margin))
        y = min(max(y, margin), max(margin, vp_rect.height() - loupe_size - margin))
        loupe_rect = QRectF(x, y, loupe_size, loupe_size)

        half_src = (loupe_size / magnification) / 2.0
        src_rect = QRectF(
            scene_pos.x() - half_src,
            scene_pos.y() - half_src,
            half_src * 2.0,
            half_src * 2.0,
        )
        img_rect = QRectF(0.0, 0.0, float(pixmap.width()), float(pixmap.height()))
        clipped_src = src_rect.intersected(img_rect)

        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        painter.fillRect(loupe_rect, QColor(Theme.CANVAS_BG))
        if not clipped_src.isEmpty():
            # Map only the in-bounds portion of the source patch into the loupe rect.
            dst_x = loupe_rect.left() + (clipped_src.left() - src_rect.left()) * magnification
            dst_y = loupe_rect.top() + (clipped_src.top() - src_rect.top()) * magnification
            dst_rect = QRectF(
                dst_x,
                dst_y,
                clipped_src.width() * magnification,
                clipped_src.height() * magnification,
            )
            painter.setClipRect(loupe_rect)
            painter.drawPixmap(dst_rect, pixmap, clipped_src)
            painter.setClipping(False)

        # Thin centered crosshair inside the loupe with a small center gap.
        cx = loupe_rect.center().x()
        cy = loupe_rect.center().y()
        gap = 3.0
        cross_pen = QPen(QColor(Theme.ACCENT), 1.0)
        painter.setPen(cross_pen)
        painter.drawLine(QPointF(loupe_rect.left(), cy), QPointF(cx - gap, cy))
        painter.drawLine(QPointF(cx + gap, cy), QPointF(loupe_rect.right(), cy))
        painter.drawLine(QPointF(cx, loupe_rect.top()), QPointF(cx, cy - gap))
        painter.drawLine(QPointF(cx, cy + gap), QPointF(cx, loupe_rect.bottom()))

        # Crisp 1px outer frame.
        painter.setPen(QPen(QColor(Theme.BORDER_STRONG), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(loupe_rect)
        painter.restore()

    # ------------------------------------------------------------------
    # Input events
    # ------------------------------------------------------------------

    def wheelEvent(self, event: QWheelEvent | None) -> None:
        if event is None or self._pixmap_item is None:
            super().wheelEvent(event)
            return
        delta = event.angleDelta().y()
        if delta == 0:
            super().wheelEvent(event)
            return
        self._zoom_by(config.CANVAS_ZOOM_FACTOR if delta > 0 else 1.0 / config.CANVAS_ZOOM_FACTOR)
        event.accept()

    def mousePressEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        if event.button() == Qt.MouseButton.MiddleButton:
            # Middle-button panning works in every mode.
            self._pan_anchor = event.position()
            self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton and self._mode is not AppMode.SELECT_PAN:
            pos = self.mapToScene(event.position().toPoint())
            if self._is_inside_image(pos):
                self.canvas_clicked.emit(pos.x(), pos.y())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        if self._pan_anchor is not None:
            delta = event.position() - self._pan_anchor
            self._pan_anchor = event.position()
            hbar = self.horizontalScrollBar()
            vbar = self.verticalScrollBar()
            hbar.setValue(hbar.value() - round(delta.x()))
            vbar.setValue(vbar.value() - round(delta.y()))
            event.accept()
            return

        pos = self.mapToScene(event.position().toPoint())
        self._cursor_scene_pos = pos
        self.viewport().update()
        if self._is_inside_image(pos):
            self.cursor_moved.emit(pos.x(), pos.y())
        else:
            self.cursor_left.emit()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        if event.button() == Qt.MouseButton.MiddleButton and self._pan_anchor is not None:
            self._pan_anchor = None
            if self._mode is AppMode.SELECT_PAN:
                self.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            else:
                self.viewport().setCursor(Qt.CursorShape.CrossCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)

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
            self.escape_pressed.emit()
            event.accept()
            return

        if (
            key == Qt.Key.Key_V
            and (mods & Qt.KeyboardModifier.ControlModifier)
            and not (mods & (Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier))
        ):
            self.paste_requested.emit()
            event.accept()
            return

        if not (mods & disallowed_mods):
            if key in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
                if self.selected_point() is not None:
                    self.delete_selected_requested.emit()
                    event.accept()
                    return

            step = 5.0 if (mods & Qt.KeyboardModifier.ShiftModifier) else 1.0
            deltas = {
                Qt.Key.Key_Up: (0.0, -step),
                Qt.Key.Key_Down: (0.0, step),
                Qt.Key.Key_Left: (-step, 0.0),
                Qt.Key.Key_Right: (step, 0.0),
            }
            if key in deltas and self.nudge_selected(*deltas[key]):
                event.accept()
                return

        super().keyPressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent | None) -> None:
        if event is None:
            return
        if extract_first_image_path(event.mimeData()) is not None:
            event.acceptProposedAction()
            self.set_drag_hover(True)
        else:
            self.set_drag_hover(False)
            event.ignore()

    def dragMoveEvent(self, event: QDragMoveEvent | None) -> None:
        if event is None:
            return
        if extract_first_image_path(event.mimeData()) is not None:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event: QDragLeaveEvent | None) -> None:
        self.set_drag_hover(False)
        if event is not None:
            event.accept()

    def dropEvent(self, event: QDropEvent | None) -> None:
        self.set_drag_hover(False)
        if event is None:
            return
        image_path = extract_first_image_path(event.mimeData())
        if image_path is None:
            event.ignore()
            return
        event.acceptProposedAction()
        # Defer emission so the OS drop operation completes before any modal dialog opens.
        QTimer.singleShot(0, lambda path=image_path: self.image_dropped.emit(path))

    def viewportEvent(self, event: QEvent | None) -> bool:
        if event is not None and event.type() == QEvent.Type.Leave:
            self._cursor_scene_pos = None
            self.viewport().update()
            self.cursor_left.emit()
        return super().viewportEvent(event)

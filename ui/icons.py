"""Vector toolbar and panel icons drawn at runtime with QPainter.

Icons are painted on a 32x32 logical grid so the application ships without any
external image assets. Each icon includes a dimmed variant for disabled state.
"""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from ui.styles import Theme

_GRID = 32.0
_DrawFn = Callable[[QPainter, QColor], None]
_DRAWERS: dict[str, _DrawFn] = {}
_ICON_CACHE: dict[tuple[str, str, str], QIcon] = {}


def _register(name: str) -> Callable[[_DrawFn], _DrawFn]:
    """Decorator registering an icon drawing function under ``name``."""

    def decorator(func: _DrawFn) -> _DrawFn:
        _DRAWERS[name] = func
        return func

    return decorator


def _pen(color: QColor, width: float = 2.4) -> QPen:
    return QPen(
        color,
        width,
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )


def _polyline(painter: QPainter, *points: tuple[float, float]) -> None:
    painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))


def render_pixmap(name: str, color: str | QColor, size: int = 32) -> QPixmap:
    """Render the named icon into a transparent square pixmap of ``size`` pixels."""
    if name not in _DRAWERS:
        raise KeyError(f"Unknown icon name: '{name}'.")

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / _GRID, size / _GRID)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    _DRAWERS[name](painter, QColor(color))
    painter.end()
    return pixmap


def make_icon(name: str, color: str | None = None) -> QIcon:
    """Return a cached QIcon with normal and disabled-state pixmaps."""
    resolved = Theme.TEXT if color is None else color
    key = (name, resolved, Theme.TEXT_DISABLED)
    cached = _ICON_CACHE.get(key)
    if cached is not None:
        return cached

    icon = QIcon()
    for size in (16, 32, 48):
        icon.addPixmap(render_pixmap(name, resolved, size), QIcon.Mode.Normal)
        icon.addPixmap(render_pixmap(name, Theme.TEXT_DISABLED, size), QIcon.Mode.Disabled)
    _ICON_CACHE[key] = icon
    return icon


# ---------------------------------------------------------------------------
# Icon drawing functions (32x32 logical coordinates)
# ---------------------------------------------------------------------------


@_register("open_image")
def _draw_open_image(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawRoundedRect(QRectF(4, 6, 24, 20), 3, 3)
    _polyline(p, (7, 23), (13, 15), (18, 20), (21, 17), (25, 22))
    p.drawEllipse(QPointF(21, 11.5), 2, 2)


@_register("save")
def _draw_save(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawRoundedRect(QRectF(5, 5, 22, 22), 3, 3)
    p.drawRect(QRectF(10, 5, 11, 7))
    p.drawRect(QRectF(9, 17, 14, 10))


@_register("pan")
def _draw_pan(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawLine(QPointF(16, 4), QPointF(16, 28))
    p.drawLine(QPointF(4, 16), QPointF(28, 16))
    _polyline(p, (12, 8), (16, 4), (20, 8))
    _polyline(p, (12, 24), (16, 28), (20, 24))
    _polyline(p, (8, 12), (4, 16), (8, 20))
    _polyline(p, (24, 12), (28, 16), (24, 20))


@_register("calibrate")
def _draw_calibrate(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawEllipse(QPointF(16, 16), 9, 9)
    p.drawLine(QPointF(16, 3), QPointF(16, 10))
    p.drawLine(QPointF(16, 22), QPointF(16, 29))
    p.drawLine(QPointF(3, 16), QPointF(10, 16))
    p.drawLine(QPointF(22, 16), QPointF(29, 16))
    p.setBrush(c)
    p.drawEllipse(QPointF(16, 16), 1.5, 1.5)


@_register("add_point")
def _draw_add_point(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawEllipse(QPointF(16, 16), 11, 11)
    p.drawLine(QPointF(16, 10), QPointF(16, 22))
    p.drawLine(QPointF(10, 16), QPointF(22, 16))


@_register("auto_trace")
def _draw_auto_trace(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 3.0))
    p.drawLine(QPointF(6, 26), QPointF(19, 13))
    p.setPen(_pen(c, 2.0))
    for cx, cy, r in ((23, 7, 3.0), (27, 16, 2.0), (12, 7, 2.0)):
        p.drawLine(QPointF(cx, cy - r), QPointF(cx, cy + r))
        p.drawLine(QPointF(cx - r, cy), QPointF(cx + r, cy))


def _undo_path() -> QPainterPath:
    path = QPainterPath()
    path.moveTo(8, 13)
    path.cubicTo(12, 6, 25, 7, 25, 16)
    path.cubicTo(25, 22, 20, 25, 15, 25)
    return path


@_register("undo")
def _draw_undo(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawPath(_undo_path())
    _polyline(p, (8, 6), (8, 13), (15, 13))


@_register("redo")
def _draw_redo(p: QPainter, c: QColor) -> None:
    p.translate(_GRID, 0)
    p.scale(-1, 1)
    _draw_undo(p, c)


def _draw_magnifier(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawEllipse(QPointF(14, 14), 8, 8)
    p.setPen(_pen(c, 3.2))
    p.drawLine(QPointF(20.5, 20.5), QPointF(27, 27))
    p.setPen(_pen(c, 2.2))


@_register("zoom_in")
def _draw_zoom_in(p: QPainter, c: QColor) -> None:
    _draw_magnifier(p, c)
    p.drawLine(QPointF(10, 14), QPointF(18, 14))
    p.drawLine(QPointF(14, 10), QPointF(14, 18))


@_register("zoom_out")
def _draw_zoom_out(p: QPainter, c: QColor) -> None:
    _draw_magnifier(p, c)
    p.drawLine(QPointF(10, 14), QPointF(18, 14))


@_register("zoom_fit")
def _draw_zoom_fit(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    _polyline(p, (5, 11), (5, 5), (11, 5))
    _polyline(p, (21, 5), (27, 5), (27, 11))
    _polyline(p, (27, 21), (27, 27), (21, 27))
    _polyline(p, (11, 27), (5, 27), (5, 21))
    p.setPen(_pen(c, 1.8))
    p.drawRect(QRectF(11, 11, 10, 10))


@_register("export")
def _draw_export(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c))
    p.drawLine(QPointF(16, 5), QPointF(16, 20))
    _polyline(p, (10, 14), (16, 20), (22, 14))
    _polyline(p, (6, 20), (6, 26), (26, 26), (26, 20))


def _eye_outline(p: QPainter) -> None:
    path = QPainterPath()
    path.moveTo(3, 16)
    path.quadTo(16, 3, 29, 16)
    path.quadTo(16, 29, 3, 16)
    p.drawPath(path)
    p.drawEllipse(QPointF(16, 16), 4, 4)


@_register("eye")
def _draw_eye(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 2.2))
    _eye_outline(p)


@_register("eye_off")
def _draw_eye_off(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 2.2))
    _eye_outline(p)
    p.drawLine(QPointF(6, 27), QPointF(26, 5))


@_register("pick_color")
def _draw_pick_color(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 5.0))
    p.drawLine(QPointF(21, 11), QPointF(25, 7))
    p.setPen(_pen(c, 2.4))
    p.drawLine(QPointF(14, 11), QPointF(21, 18))
    p.drawLine(QPointF(19, 13), QPointF(8, 24))
    p.setBrush(c)
    p.drawEllipse(QPointF(7, 25), 1.6, 1.6)


@_register("play")
def _draw_play(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 1.5))
    p.setBrush(c)
    p.drawPolygon(QPolygonF([QPointF(11, 7), QPointF(25, 16), QPointF(11, 25)]))


@_register("chevron_up")
def _draw_chevron_up(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 2.8))
    _polyline(p, (9, 20), (16, 13), (23, 20))


@_register("chevron_down")
def _draw_chevron_down(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 2.8))
    _polyline(p, (9, 13), (16, 20), (23, 13))


@_register("check")
def _draw_check(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 3.0))
    _polyline(p, (8, 17), (14, 23), (25, 10))


@_register("plus")
def _draw_plus(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 2.6))
    p.drawLine(QPointF(16, 8), QPointF(16, 24))
    p.drawLine(QPointF(8, 16), QPointF(24, 16))


@_register("sun")
def _draw_sun(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 2.2))
    p.drawEllipse(QPointF(16, 16), 5.5, 5.5)
    for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0), (-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7), (0.7, 0.7)):
        p.drawLine(QPointF(16 + dx * 8.5, 16 + dy * 8.5), QPointF(16 + dx * 12, 16 + dy * 12))


@_register("moon")
def _draw_moon(p: QPainter, c: QColor) -> None:
    p.setPen(_pen(c, 2.2))
    path = QPainterPath()
    path.moveTo(21, 6)
    path.cubicTo(11, 7, 7, 17, 13, 24)
    path.cubicTo(18, 28, 25, 26, 27, 21)
    path.cubicTo(20, 22, 16, 16, 19, 10)
    path.cubicTo(20, 8, 20.5, 7, 21, 6)
    p.drawPath(path)

"""Collapsible titled section used to group controls in the side panel."""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from ui.i18n import tr
from ui.icons import make_icon
from ui.styles import Theme


class CollapsibleSection(QWidget):
    """A header bar with a title and chevron that shows or hides its content."""

    def __init__(self, title: str, content: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._expanded = True

        self._header = QWidget(self)
        self._header.setObjectName("sectionHeader")
        self._header.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self._header.setCursor(Qt.CursorShape.PointingHandCursor)
        self._header.installEventFilter(self)

        self._title_label = QLabel(title, self._header)
        self._title_label.setObjectName("sectionTitle")

        self._chevron = QToolButton(self._header)
        self._chevron.setObjectName("chevronButton")
        self._chevron.setAutoRaise(True)
        self._chevron.clicked.connect(self.toggle)

        header_layout = QHBoxLayout(self._header)
        header_layout.setContentsMargins(10, 6, 6, 6)
        header_layout.addWidget(self._title_label)
        header_layout.addStretch(1)
        header_layout.addWidget(self._chevron)

        self._body = QWidget(self)
        self._body.setObjectName("sectionBody")
        self._body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        body_layout = QVBoxLayout(self._body)
        body_layout.setContentsMargins(10, 8, 10, 10)
        body_layout.addWidget(content)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._header)
        layout.addWidget(self._body)

        self._update_chevron()

    def is_expanded(self) -> bool:
        return self._expanded

    def set_expanded(self, expanded: bool) -> None:
        """Show or hide the section body."""
        self._expanded = expanded
        self._body.setVisible(expanded)
        self._update_chevron()

    def toggle(self) -> None:
        self.set_expanded(not self._expanded)

    def set_title(self, title: str) -> None:
        """Update the section header title text."""
        self._title_label.setText(title)

    def refresh_theme(self) -> None:
        """Redraw the chevron icon using the active theme's muted color."""
        self._update_chevron()

    def _update_chevron(self) -> None:
        icon_name = "chevron_up" if self._expanded else "chevron_down"
        self._chevron.setIcon(make_icon(icon_name, Theme.TEXT_MUTED))
        self._chevron.setToolTip(
            tr("section.collapse") if self._expanded else tr("section.expand")
        )

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        if (
            watched is self._header
            and event is not None
            and event.type() == QEvent.Type.MouseButtonRelease
        ):
            self.toggle()
            return True
        return super().eventFilter(watched, event)

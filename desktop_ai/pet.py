from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QVBoxLayout, QWidget


PET_ART = {
    "meerkat": "🦦",
    "monkey": "🐒",
    "cat": "🐈",
    "dog": "🐕",
    "fox": "🦊",
    "penguin": "🐧",
}


class PetOverlay(QWidget):
    """Small, draggable desktop companion that stays independent of the main window."""

    open_requested = Signal()
    hide_requested = Signal()
    quit_requested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._pet_key = "meerkat"
        self._drag_offset: QPoint | None = None
        self._dragged = False
        self.setWindowTitle("DESKTOP AI – mazlíček")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(112, 132)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(2)

        self.avatar = QLabel(PET_ART[self._pet_key])
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar.setStyleSheet(
            "QLabel { background: rgba(25, 36, 56, 225); border: 1px solid #536985; "
            "border-radius: 30px; font-size:  fiftypt; padding: 5px; }"
        )
        self.avatar.setText("🦦")
        self.avatar.setStyleSheet(
            "QLabel { background: rgba(25, 36, 56, 225); border: 1px solid #536985; "
            "border-radius: 30px; font-size:  fiftypt; padding: 5px; }".replace("fifty", "50")
        )
        layout.addWidget(self.avatar, 1)

        self.caption = QLabel("DESKTOP AI")
        self.caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.caption.setStyleSheet(
            "QLabel { color: #e5e7eb; background: rgba(16, 24, 39, 220); "
            "border-radius: 7px; padding: 3px 6px; font-size: 8pt; font-weight: 700; }"
        )
        layout.addWidget(self.caption)
        self.setToolTip("Klikni pro otevření DESKTOP AI. Pravým tlačítkem otevřeš nabídku.")

    def set_pet(self, pet_key: str) -> None:
        self._pet_key = pet_key if pet_key in PET_ART else "meerkat"
        self.avatar.setText(PET_ART[self._pet_key])

    def move_to_default_position(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        self.move(area.right() - self.width() - 24, area.bottom() - self.height() - 48)

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        open_action = menu.addAction("Otevřít DESKTOP AI")
        hide_action = menu.addAction("Skrýt mazlíčka")
        menu.addSeparator()
        quit_action = menu.addAction("Ukončit DESKTOP AI")
        chosen = menu.exec(event.globalPos())
        if chosen is open_action:
            self.open_requested.emit()
        elif chosen is hide_action:
            self.hide_requested.emit()
        elif chosen is quit_action:
            self.quit_requested.emit()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._dragged = False
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            if (event.globalPosition().toPoint() - self.frameGeometry().topLeft()).manhattanLength() > 5:
                self._dragged = True
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            if not self._dragged:
                self.open_requested.emit()
            self._drag_offset = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

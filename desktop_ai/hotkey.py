from __future__ import annotations

import logging

from pynput import keyboard
from PySide6.QtCore import QObject, Signal

LOG = logging.getLogger(__name__)


class HotkeyBridge(QObject):
    open_requested = Signal()


class GlobalHotkey:
    def __init__(self, bridge: HotkeyBridge):
        self.bridge = bridge
        self.listener = keyboard.GlobalHotKeys({
            "<alt>+;": self._on_hotkey,
        })

    def _on_hotkey(self) -> None:
        self.bridge.open_requested.emit()

    def start(self) -> None:
        try:
            self.listener.start()
        except Exception:
            LOG.exception("Global hotkey could not be registered")

    def stop(self) -> None:
        if self.listener.is_alive():
            self.listener.stop()
            self.listener.join(timeout=1.0)

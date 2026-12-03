import sys

from PySide6.QtWidgets import QApplication

from desktop_ai.core import configure_logging
from desktop_ai.ui import MainWindow


def main() -> int:
    configure_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("DESKTOP AI")
    app.setOrganizationName("DESKTOP AI")
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

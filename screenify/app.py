"""Application initialization and Qt lifecycle."""

from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication

from screenify import config
from ui.main_window import MainWindow
from ui.styles import APP_STYLESHEET

logger = logging.getLogger(__name__)


def create_app(argv: list[str] | None = None) -> QApplication:
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setApplicationDisplayName(config.APP_NAME)
    app.setApplicationVersion(config.APP_VERSION)
    app.setOrganizationName(config.APP_NAME)
    app.setStyleSheet(APP_STYLESHEET)
    return app


def run(argv: list[str] | None = None) -> int:
    app = create_app(argv)
    window = MainWindow()
    window.show()
    return app.exec()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        return run()
    except Exception:
        logger.exception("Screenify failed to start")
        return 1

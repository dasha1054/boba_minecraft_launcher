"""Точка входа."""
from __future__ import annotations

import sys
import traceback
import warnings

# Подавляем предупреждения customtkinter и asyncio о устаревших методах
warnings.filterwarnings("ignore", category=DeprecationWarning)

from infrastructure.container import Container
from infrastructure.logger import get_logger
from infrastructure.config import AppConfig
from presentation.main_window import MainWindow


def _setup_exception_hooks() -> None:
    def _handle(exc_type, exc_value, exc_tb):
        log = get_logger("fatal")
        log.error("Uncaught exception", exc_info=(exc_type, exc_value, exc_tb))
        traceback.print_exception(exc_type, exc_value, exc_tb)

    sys.excepthook = _handle


def main() -> int:
    _setup_exception_hooks()
    log = get_logger("bootstrap")
    log.info("Starting Boba Launcher", version=AppConfig.VERSION)

    try:
        container = Container()
        container.bootstrap()
        log.info("DI container ready")

        # Асинхронная проверка обновлений (в фоновом потоке, НЕ блокирует UI)
        container.updater_service.check_for_updates_async()

        # Запуск главного окна
        app = MainWindow(container=container)
        app.mainloop()
        return 0
    except Exception as e:
        log.critical("Fatal error during startup", error=str(e))
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())
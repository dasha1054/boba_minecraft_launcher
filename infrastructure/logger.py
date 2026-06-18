"""Структурированный логгер с ротацией и записью в файл + консоль."""
from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from typing import Any

from infrastructure.config import AppConfig

_INITIALIZED = False
_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)-20s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def _init_logging() -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    _INITIALIZED = True

    # ИСПРАВЛЕНИЕ: вызываем staticmethod со скобками ()
    log_dir = AppConfig.logs_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "launcher.log"

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)

    # Файловый handler с ротацией (5 MB × 5)
    file_handler = RotatingFileHandler(
        log_file, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(_LOG_FORMAT, _DATE_FORMAT))

    # Консольный handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(logging.Formatter(_LOG_FORMAT, _DATE_FORMAT))

    root.addHandler(file_handler)
    root.addHandler(console_handler)


class Logger:
    """Обёртка над logging с convenience-методами."""

    def __init__(self, name: str) -> None:
        _init_logging()
        self._logger = logging.getLogger(name)

    def _fmt(self, msg: str, **kwargs: Any) -> str:
        if not kwargs:
            return msg
        extras = " ".join(f"{k}={v!r}" for k, v in kwargs.items())
        return f"{msg} | {extras}"

    def debug(self, msg: str, **kwargs: Any) -> None:
        self._logger.debug(self._fmt(msg, **kwargs))

    def info(self, msg: str, **kwargs: Any) -> None:
        self._logger.info(self._fmt(msg, **kwargs))

    def warning(self, msg: str, **kwargs: Any) -> None:
        self._logger.warning(self._fmt(msg, **kwargs))

    def error(self, msg: str, **kwargs: Any) -> None:
        self._logger.error(self._fmt(msg, **kwargs))

    def critical(self, msg: str, **kwargs: Any) -> None:
        self._logger.critical(self._fmt(msg, **kwargs))

    def exception(self, msg: str, **kwargs: Any) -> None:
        self._logger.exception(self._fmt(msg, **kwargs))


def get_logger(name: str) -> Logger:
    return Logger(name)
"""Автообновление лаунчера."""
from __future__ import annotations

import os
import platform
import stat
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from infrastructure.config import AppConfig
from infrastructure.http_client import HttpClient, HttpError
from infrastructure.logger import get_logger

_log = get_logger("updater")


@dataclass
class UpdateInfo:
    version: str
    download_url: str
    sha256: str
    release_notes: str
    changelog_url: str = ""
    min_version: str = ""


class UpdaterService:
    def __init__(self, http: HttpClient, cache_dir: Path) -> None:
        self.http = http
        self.staging_dir = cache_dir / "updates"
        self.staging_dir.mkdir(parents=True, exist_ok=True)

    def check_for_updates_async(self,
                                on_update_available: Optional[Callable[[UpdateInfo], None]] = None
                                ) -> None:
        """Проверить обновления. Если URL не настроен — тихо выходим."""
        url = AppConfig.LAUNCHER_UPDATE_URL
        # Если URL пустой или фейковый — пропускаем без запроса
        if not url or "bobalauncher.app" in url:
            _log.debug("Auto-update URL not configured, skipping")
            return

        def _worker():
            try:
                data = self.http.get_json(url)
                latest = data.get("version", "")
                if self._is_newer(latest, AppConfig.VERSION):
                    info = UpdateInfo(
                        version=latest,
                        download_url=data.get("download_url", ""),
                        sha256=data.get("sha256", ""),
                        release_notes=data.get("release_notes", ""),
                        changelog_url=data.get("changelog_url", ""),
                        min_version=data.get("min_version", ""),
                    )
                    if on_update_available:
                        on_update_available(info)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True, name="updater-check").start()

    def _is_newer(self, remote: str, local: str) -> bool:
        def _parse(v: str):
            try:
                return tuple(int(x) for x in v.split("."))
            except Exception:
                return (0,)
        return _parse(remote) > _parse(local)
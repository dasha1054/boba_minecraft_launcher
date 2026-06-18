"""Оркестратор загрузки: assets, libraries, client jar.

Параллельная загрузка через ThreadPoolExecutor с контролем размера пула.
"""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from domain.events import DownloadProgress, EventBus
from domain.models import VersionManifest
from infrastructure.config import AppConfig
from infrastructure.http_client import HttpClient, HttpError
from infrastructure.logger import get_logger

_log = get_logger("downloader")

ProgressCallback = Callable[[int, int, str], None]  # downloaded, total, file


@dataclass
class DownloadTask:
    url: str
    dest: Path
    sha1: str = ""  # Mojang использует SHA-1
    size: int = 0
    name: str = ""  # для UI


class DownloadService:
    def __init__(self, http: HttpClient, assets_dir: Path, libraries_dir: Path,
                 event_bus: EventBus, max_workers: int = 8) -> None:
        self.http = http
        self.assets_dir = assets_dir
        self.libraries_dir = libraries_dir
        self.events = event_bus
        self.max_workers = max_workers

    # ---------- Assets ----------
    def download_assets(self, manifest: VersionManifest,
                        progress: Optional[ProgressCallback] = None) -> None:
        """Скачать asset index и все объекты."""
        if not manifest.asset_index_url:
            _log.warning("No asset index URL", version=manifest.id)
            return

        indexes_dir = self.assets_dir / "indexes"
        objects_dir = self.assets_dir / "objects"
        indexes_dir.mkdir(parents=True, exist_ok=True)
        objects_dir.mkdir(parents=True, exist_ok=True)

        index_file = indexes_dir / f"{manifest.assets}.json"
        try:
            result = self.http.download(
                manifest.asset_index_url, index_file,
                expected_sha256=None,  # Mojang даёт SHA-1
                expected_size=manifest.asset_index_size or None,
            )
        except HttpError as e:
            _log.error("Failed to download asset index", error=str(e))
            raise

        data = json.loads(index_file.read_text(encoding="utf-8"))
        objects = data.get("objects", {})

        tasks: List[DownloadTask] = []
        for name, info in objects.items():
            h = info["hash"]
            prefix = h[:2]
            dest = objects_dir / prefix / h
            tasks.append(DownloadTask(
                url=f"https://resources.download.minecraft.net/{prefix}/{h}",
                dest=dest,
                sha1=h,  # у Mojang SHA-1, но мы используем SHA-256 в http_client
                size=info.get("size", 0),
                name=name,
            ))

        self._run_batch(tasks, progress)

    # ---------- Libraries ----------
    def download_libraries(self, manifest: VersionManifest,
                           progress: Optional[ProgressCallback] = None) -> None:
        tasks: List[DownloadTask] = []
        for lib in manifest.libraries:
            if not lib.is_allowed(AppConfig.OS, AppConfig.ARCH):
                continue
            for dl in lib.downloads:
                if not dl.url:
                    continue
                dest = self.libraries_dir / dl.path.replace("/", os.sep)
                tasks.append(DownloadTask(
                    url=dl.url,
                    dest=dest,
                    size=dl.size,
                    name=dl.path.split("/")[-1],
                ))
        self._run_batch(tasks, progress)

    # ---------- Client jar ----------
    def download_client(self, manifest: VersionManifest, versions_dir: Path,
                        progress: Optional[ProgressCallback] = None) -> Path:
        versions_dir.mkdir(parents=True, exist_ok=True)
        dest = versions_dir / manifest.id / f"{manifest.id}.jar"
        dest.parent.mkdir(parents=True, exist_ok=True)
        task = DownloadTask(
            url=manifest.client_download_url,
            dest=dest,
            size=manifest.client_size,
            name=f"{manifest.id}.jar",
        )
        self._run_batch([task], progress)
        return dest

    # ---------- Batch ----------
    def _run_batch(self, tasks: List[DownloadTask],
                   progress: Optional[ProgressCallback]) -> None:
        if not tasks:
            return

        total_size = sum(t.size for t in tasks)
        downloaded_total = 0
        failed: List[Tuple[DownloadTask, str]] = []

        def _on_progress(down: int, tot: int, task: DownloadTask) -> None:
            nonlocal downloaded_total
            # Приблизительный общий прогресс
            if progress:
                progress(downloaded_total + down, max(total_size, 1), task.name)
            self.events.publish_async(DownloadProgress(
                task_id=str(task.dest),
                downloaded=downloaded_total + down,
                total=max(total_size, 1),
                file_name=task.name,
            ))

        with ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="dl") as ex:
            futures = {
                ex.submit(self._download_one, task, _on_progress): task
                for task in tasks
            }
            for fut in as_completed(futures):
                task = futures[fut]
                try:
                    size = fut.result()
                    downloaded_total += size
                except Exception as e:
                    _log.error("Task failed", path=str(task.dest), error=str(e))
                    failed.append((task, str(e)))

        if failed:
            msg = f"Failed {len(failed)} of {len(tasks)} files"
            _log.error(msg, failures=[str(t.dest) for t, _ in failed])
            raise HttpError(msg)

    def _download_one(self, task: DownloadTask,
                      progress: Callable[[int, int, DownloadTask], None]) -> int:
        # Пропускаем, если уже есть и правильный размер
        if task.dest.exists() and task.size > 0:
            if task.dest.stat().st_size == task.size:
                return task.size

        try:
            result = self.http.download(
                task.url, task.dest,
                expected_size=task.size or None,
                progress=lambda d, t: progress(d, t, task),
                use_etag=True,
            )
            return result.size
        except HttpError:
            # Retry один раз
            result = self.http.download(
                task.url, task.dest,
                expected_size=task.size or None,
                progress=lambda d, t: progress(d, t, task),
                use_etag=False,
            )
            return result.size
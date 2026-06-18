"""HTTP-клиент с поддержкой resumable downloads, ETag, SHA-256."""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from infrastructure.config import AppConfig
from infrastructure.logger import get_logger

_log = get_logger("http")

ProgressCallback = Callable[[int, int], None]


@dataclass
class DownloadResult:
    path: Path
    size: int
    cached: bool
    sha256: str


class HttpError(Exception):
    pass


class HttpClient:
    """Потокобезопасный HTTP-клиент с retry и кэшем метаданных."""

    def __init__(self, timeout: float = 30.0, max_retries: int = 3) -> None:
        self.timeout = timeout
        self.session = requests.Session()

        retry = Retry(
            total=max_retries,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=frozenset(("GET", "HEAD")),
            raise_on_status=False,
        )

        # УВЕЛИЧЕННЫЙ ПУЛ СОЕДИНЕНИЙ для параллельных загрузок
        adapter = HTTPAdapter(
            max_retries=retry,
            pool_connections=50,   # Было 20
            pool_maxsize=100,      # Было 40
        )
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)
        self.session.headers.update({
            "User-Agent": AppConfig.USER_AGENT,
            "Accept-Encoding": "gzip, deflate",
            "Connection": "keep-alive",
        })
        _log.info("HttpClient initialized", pool_connections=50, pool_maxsize=100)

    def close(self) -> None:
        self.session.close()

    # ---------- JSON ----------
    def get_json(self, url: str, params: Optional[dict] = None,
                 headers: Optional[dict] = None) -> Any:
        try:
            r = self.session.get(url, params=params, headers=headers, timeout=self.timeout)
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            _log.error("GET JSON failed", url=url, error=str(e))
            raise HttpError(f"Request failed: {url}") from e

    # ---------- Resumable download ----------
    def download(
        self,
        url: str,
        dest: Path,
        expected_sha256: Optional[str] = None,
        expected_size: Optional[int] = None,
        progress: Optional[ProgressCallback] = None,
        use_etag: bool = True,
    ) -> DownloadResult:
        dest.parent.mkdir(parents=True, exist_ok=True)
        etag_file = dest.with_suffix(dest.suffix + ".etag")

        if dest.exists() and expected_sha256:
            actual = self._sha256(dest)
            if actual.lower() == expected_sha256.lower():
                size = dest.stat().st_size
                if expected_size is None or size == expected_size:
                    _log.debug("Cache hit (sha256)", path=str(dest))
                    return DownloadResult(dest, size, cached=True, sha256=actual)
                _log.warning("Size mismatch, redownloading", path=str(dest))

        headers: dict[str, str] = {}
        if use_etag and etag_file.exists():
            try:
                etag = etag_file.read_text(encoding="utf-8").strip()
                if etag:
                    headers["If-None-Match"] = etag
            except OSError:
                pass

        existing_size = dest.stat().st_size if dest.exists() else 0
        if existing_size > 0 and not headers.get("If-None-Match"):
            headers["Range"] = f"bytes={existing_size}-"

        try:
            r = self.session.get(url, headers=headers, stream=True, timeout=self.timeout)

            if r.status_code == 304:
                _log.debug("Not modified (304)", path=str(dest))
                sha = self._sha256(dest) if dest.exists() else ""
                return DownloadResult(dest, dest.stat().st_size if dest.exists() else 0,
                                      cached=True, sha256=sha)

            if r.status_code == 416 or r.status_code == 200 and existing_size > 0:
                existing_size = 0
                if dest.exists():
                    dest.unlink()
                r.close()
                r = self.session.get(url, stream=True, timeout=self.timeout)

            r.raise_for_status()

            supports_range = r.status_code == 206
            total_header = r.headers.get("Content-Length")
            total = int(total_header) if total_header else 0
            if supports_range:
                total += existing_size
            elif not total and expected_size:
                total = expected_size

            mode = "ab" if (supports_range and existing_size > 0) else "wb"
            downloaded = existing_size if mode == "ab" else 0

            hasher = hashlib.sha256()
            if mode == "ab" and dest.exists():
                with dest.open("rb") as f:
                    for chunk in iter(lambda: f.read(1024 * 1024), b""):
                        hasher.update(chunk)

            with dest.open(mode) as f:
                for chunk in r.iter_content(chunk_size=256 * 1024):
                    if not chunk:
                        continue
                    f.write(chunk)
                    hasher.update(chunk)
                    downloaded += len(chunk)
                    if progress and total > 0:
                        progress(downloaded, total)

            if use_etag:
                etag = r.headers.get("ETag")
                if etag:
                    etag_file.write_text(etag, encoding="utf-8")

            final_sha = hasher.hexdigest()
            if expected_sha256 and final_sha.lower() != expected_sha256.lower():
                _log.error("SHA-256 mismatch", path=str(dest),
                           expected=expected_sha256, actual=final_sha)
                dest.unlink(missing_ok=True)
                raise HttpError(f"SHA-256 mismatch for {dest.name}")

            if expected_size is not None and downloaded != expected_size:
                _log.error("Size mismatch", path=str(dest),
                           expected=expected_size, actual=downloaded)
                dest.unlink(missing_ok=True)
                raise HttpError(f"Size mismatch for {dest.name}")

            _log.info("Downloaded", path=str(dest), size=downloaded, sha256=final_sha[:12])
            return DownloadResult(dest, downloaded, cached=False, sha256=final_sha)

        except requests.RequestException as e:
            _log.error("Download failed", url=url, error=str(e))
            raise HttpError(f"Download failed: {url}") from e

    @staticmethod
    def _sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
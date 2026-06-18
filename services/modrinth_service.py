"""Modrinth API v2 с кэшем и поддержкой разных типов контента."""
from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from infrastructure.config import AppConfig
from infrastructure.http_client import HttpClient, HttpError
from infrastructure.logger import get_logger

_log = get_logger("modrinth")


@dataclass
class ModrinthMod:
    project_id: str
    slug: str
    title: str
    description: str
    author: str
    downloads: int
    follows: int
    icon_url: str
    categories: List[str]
    versions: List[str]
    loaders: List[str]
    date_created: str
    date_modified: str
    client_side: str
    server_side: str
    license: str
    project_type: str = "mod"  # НОВОЕ: тип проекта

    @property
    def downloads_display(self) -> str:
        if self.downloads >= 1_000_000:
            return f"{self.downloads / 1_000_000:.1f}M"
        if self.downloads >= 1_000:
            return f"{self.downloads / 1_000:.1f}K"
        return str(self.downloads)


@dataclass
class ModrinthVersion:
    version_id: str
    project_id: str
    name: str
    version_number: str
    game_versions: List[str]
    loaders: List[str]
    date_published: str
    version_type: str
    files: List[Dict[str, Any]]
    dependencies: List[Dict[str, Any]]

    @property
    def primary_file(self) -> Optional[Dict[str, Any]]:
        for f in self.files:
            if f.get("primary"):
                return f
        return self.files[0] if self.files else None

    @property
    def file_size_display(self) -> str:
        f = self.primary_file
        if not f:
            return "?"
        size = f.get("size", 0)
        if size >= 1_048_576:
            return f"{size / 1_048_576:.1f} MB"
        return f"{size / 1024:.0f} KB"


class ModrinthService:
    CACHE_TTL_SECONDS = 300

    def __init__(self, http: HttpClient, cache_dir: Path) -> None:
        self.http = http
        self.cache_dir = cache_dir / "modrinth"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._mem_cache: Dict[str, tuple] = {}

    def search(
        self,
        query: str,
        limit: int = 30,
        index: str = "relevance",
        game_version: Optional[str] = None,
        loader: Optional[str] = None,
        categories: Optional[List[str]] = None,
        project_type: str = "mod",  # НОВОЕ: тип проекта
        offset: int = 0,
    ) -> List[ModrinthMod]:
        """Поиск. project_type: mod | resourcepack | shader | modpack"""
        facets: List[List[str]] = [[f"project_type:{project_type}"]]
        if game_version:
            facets.append([f"versions:{game_version}"])
        if loader and project_type == "mod":
            facets.append([f"categories:{loader.lower()}"])
        if categories:
            facets.append([f"categories:{c}" for c in categories])

        params = {
            "query": query,
            "limit": limit,
            "offset": offset,
            "index": index,
            "facets": json.dumps(facets),
        }
        data = self._get("/search", params)
        return [self._parse_hit(h) for h in data.get("hits", [])]

    def get_project(self, project_id: str) -> Optional[ModrinthMod]:
        try:
            data = self._get(f"/project/{project_id}")
            return self._parse_project(data)
        except HttpError:
            return None

    def get_versions(
        self,
        project_id: str,
        game_version: Optional[str] = None,
        loader: Optional[str] = None,
    ) -> List[ModrinthVersion]:
        params: Dict[str, Any] = {}
        if game_version:
            params["game_versions"] = json.dumps([game_version])
        if loader:
            params["loaders"] = json.dumps([loader.lower()])
        data = self._get(f"/project/{project_id}/version", params)
        return [self._parse_version(v) for v in data]

    def get_compatible_version(
        self, project_id: str, mc_version: str, loader
    ) -> Optional[ModrinthVersion]:
        loader_str = loader.value if hasattr(loader, 'value') else loader
        versions = self.get_versions(project_id, mc_version, loader_str)
        if not versions:
            # Фолбэк: ищем без фильтра загрузчика (для ресурспаков/шейдеров)
            versions = self.get_versions(project_id, mc_version, None)
        if not versions:
            # Фолбэк: вообще без фильтров
            versions = self.get_versions(project_id, None, None)
        if not versions:
            return None

        priority = {"release": 0, "beta": 1, "alpha": 2}
        versions.sort(key=lambda v: (priority.get(v.version_type, 3), v.date_published), reverse=False)
        versions.sort(key=lambda v: v.date_published, reverse=True)
        return versions[0]

    def get_categories(self, project_type: str = "mod") -> List[str]:
        data = self._get("/tag/category")
        return [c["name"] for c in data if c.get("project_type") == project_type]

    def get_game_versions(self) -> List[str]:
        data = self._get("/tag/game_version")
        return [v["version"] for v in data if v.get("major", False)]

    def get_loaders(self) -> List[str]:
        data = self._get("/tag/loader")
        return [l["name"] for l in data if l.get("supported_project_types")
                and "mod" in l["supported_project_types"]]

    def _get(self, path: str, params: Optional[Dict] = None) -> Any:
        url = AppConfig.MODRINTH_API + path
        cache_key = f"{url}:{json.dumps(params or {}, sort_keys=True)}"

        if cache_key in self._mem_cache:
            data, ts = self._mem_cache[cache_key]
            if time.time() - ts < self.CACHE_TTL_SECONDS:
                return data

        file_cache = self.cache_dir / f"{self._hash(cache_key)}.json"
        if file_cache.exists():
            try:
                meta = json.loads(file_cache.read_text(encoding="utf-8"))
                if time.time() - meta.get("ts", 0) < self.CACHE_TTL_SECONDS:
                    data = meta["data"]
                    self._mem_cache[cache_key] = (data, meta["ts"])
                    return data
            except Exception:
                pass

        try:
            data = self.http.get_json(url, params=params)
            ts = time.time()
            self._mem_cache[cache_key] = (data, ts)
            try:
                file_cache.write_text(
                    json.dumps({"ts": ts, "data": data}, ensure_ascii=False),
                    encoding="utf-8",
                )
            except Exception:
                pass
            return data
        except HttpError:
            if file_cache.exists():
                try:
                    meta = json.loads(file_cache.read_text(encoding="utf-8"))
                    return meta["data"]
                except Exception:
                    pass
            raise

    @staticmethod
    def _hash(s: str) -> str:
        import hashlib
        return hashlib.sha256(s.encode()).hexdigest()[:16]

    @staticmethod
    def _parse_hit(h: Dict[str, Any]) -> ModrinthMod:
        return ModrinthMod(
            project_id=h.get("project_id", ""),
            slug=h.get("slug", ""),
            title=h.get("title", ""),
            description=h.get("description", ""),
            author=h.get("author", ""),
            downloads=h.get("downloads", 0),
            follows=h.get("follows", 0),
            icon_url=h.get("icon_url", "") or "",
            categories=h.get("categories", []) or [],
            versions=h.get("versions", []) or [],
            loaders=h.get("display_categories", []) or [],
            date_created=h.get("date_created", ""),
            date_modified=h.get("date_modified", ""),
            client_side=(h.get("client_side") or ["unknown"])[0]
                if isinstance(h.get("client_side"), list)
                else (h.get("client_side") or "unknown"),
            server_side=(h.get("server_side") or ["unknown"])[0]
                if isinstance(h.get("server_side"), list)
                else (h.get("server_side") or "unknown"),
            license=h.get("license", "") or "",
            project_type=h.get("project_type", "mod"),
        )

    @staticmethod
    def _parse_project(p: Dict[str, Any]) -> ModrinthMod:
        return ModrinthMod(
            project_id=p.get("id", ""),
            slug=p.get("slug", ""),
            title=p.get("title", ""),
            description=p.get("description", ""),
            author=p.get("team") or "",
            downloads=p.get("downloads", 0),
            follows=p.get("followers", 0),
            icon_url=p.get("icon_url", "") or "",
            categories=p.get("categories", []) or [],
            versions=p.get("game_versions", []) or [],
            loaders=p.get("loaders", []) or [],
            date_created=p.get("published", ""),
            date_modified=p.get("updated", ""),
            client_side=p.get("client_side", "unknown"),
            server_side=p.get("server_side", "unknown"),
            license=(p.get("license") or {}).get("id", ""),
            project_type=p.get("project_type", "mod"),
        )

    @staticmethod
    def _parse_version(v: Dict[str, Any]) -> ModrinthVersion:
        return ModrinthVersion(
            version_id=v.get("id", ""),
            project_id=v.get("project_id", ""),
            name=v.get("name", ""),
            version_number=v.get("version_number", ""),
            game_versions=v.get("game_versions", []) or [],
            loaders=v.get("loaders", []) or [],
            date_published=v.get("date_published", ""),
            version_type=v.get("version_type", "release"),
            files=v.get("files", []) or [],
            dependencies=v.get("dependencies", []) or [],
        )
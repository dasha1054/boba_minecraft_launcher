"""Парсинг version manifest Mojang и отдельных version.json."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

from domain.models import Library, LibraryDownload, LibraryRule, VersionManifest
from infrastructure.config import AppConfig
from infrastructure.http_client import HttpClient, HttpError
from infrastructure.logger import get_logger

_log = get_logger("manifest")


@dataclass
class VersionInfo:
    """Краткое описание версии из глобального манифеста."""
    id: str
    type: str
    url: str
    release_time: str


class VersionManifestService:
    """Работа с piston-meta.mojang.com."""

    def __init__(self, http: HttpClient, cache_dir: Path) -> None:
        self.http = http
        self.cache_dir = cache_dir / "manifests"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._global_manifest: Optional[Dict[str, Any]] = None

    # ---------- Глобальный манифест ----------
    def refresh_global_manifest(self, force: bool = False) -> List[VersionInfo]:
        """Загрузить/обновить version_manifest_v2.json."""
        cache_file = self.cache_dir / "version_manifest_v2.json"

        if not force and cache_file.exists():
            try:
                import json
                data = json.loads(cache_file.read_text(encoding="utf-8"))
                self._global_manifest = data
                return self._parse_version_list(data)
            except Exception as e:
                _log.warning("Failed to read cached manifest", error=str(e))

        try:
            data = self.http.get_json(AppConfig.PISTON_META_MANIFEST)
            import json
            cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            self._global_manifest = data
            return self._parse_version_list(data)
        except HttpError as e:
            _log.error("Failed to fetch global manifest", error=str(e))
            if cache_file.exists():
                import json
                data = json.loads(cache_file.read_text(encoding="utf-8"))
                self._global_manifest = data
                return self._parse_version_list(data)
            raise

    def _parse_version_list(self, data: Dict[str, Any]) -> List[VersionInfo]:
        result: List[VersionInfo] = []
        for v in data.get("versions", []):
            result.append(VersionInfo(
                id=v["id"],
                type=v.get("type", "unknown"),
                url=v["url"],
                release_time=v.get("releaseTime", ""),
            ))
        return result

    def list_releases(self) -> List[str]:
        versions = self.refresh_global_manifest()
        return [v.id for v in versions if v.type == "release"]

    # ---------- Детальный version.json ----------
    def get_version_manifest(self, version_id: str) -> VersionManifest:
        """Получить полный version.json для конкретной версии."""
        if not self._global_manifest:
            self.refresh_global_manifest()

        version_url = self._find_version_url(version_id)
        if not version_url:
            raise HttpError(f"Version not found: {version_id}")

        cache_file = self.cache_dir / f"{version_id}.json"
        data: Dict[str, Any]
        if cache_file.exists():
            import json
            try:
                data = json.loads(cache_file.read_text(encoding="utf-8"))
            except Exception:
                data = self.http.get_json(version_url)
                cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        else:
            data = self.http.get_json(version_url)
            import json
            cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

        return self._parse_version_json(data)

    def _find_version_url(self, version_id: str) -> Optional[str]:
        if not self._global_manifest:
            return None
        for v in self._global_manifest.get("versions", []):
            if v["id"] == version_id:
                return v["url"]
        return None

    def _parse_version_json(self, data: Dict[str, Any]) -> VersionManifest:
        # Asset index
        asset_index = data.get("assetIndex", {})

        # Client download
        downloads = data.get("downloads", {})
        client = downloads.get("client", {})

        # Libraries
        libraries: List[Library] = []
        for lib_data in data.get("libraries", []):
            libraries.append(self._parse_library(lib_data))

        # Arguments — новый формат (1.13+) и старый (1.12-)
        args = data.get("arguments", {})
        game_args = args.get("game", [])
        jvm_args = args.get("jvm", [])

        # Fallback для старых версий
        if not game_args and "minecraftArguments" in data:
            game_args = data["minecraftArguments"].split()

        # Java version
        java_ver = data.get("javaVersion", {}).get("majorVersion", 8)

        return VersionManifest(
            id=data["id"],
            type=data.get("type", "release"),
            main_class=data.get("mainClass", ""),
            assets=data.get("assets", "legacy"),
            asset_index_url=asset_index.get("url", ""),
            asset_index_sha1=asset_index.get("sha1", ""),
            asset_index_size=asset_index.get("size", 0),
            libraries=libraries,
            client_download_url=client.get("url", ""),
            client_sha1=client.get("sha1", ""),
            client_size=client.get("size", 0),
            java_version_major=java_ver,
            arguments_game=game_args,
            arguments_jvm=jvm_args,
            release_time=data.get("releaseTime", ""),
            inherits_from=data.get("inheritsFrom"),
        )

    def _parse_library(self, data: Dict[str, Any]) -> Library:
        rules: List[LibraryRule] = []
        for r in data.get("rules", []):
            action = r.get("action", "allow")
            os_info = r.get("os", {})
            rules.append(LibraryRule(
                action=action,
                os_name=os_info.get("name"),
                os_version=os_info.get("version"),
                os_arch=os_info.get("arch"),
            ))

        # Downloads
        downloads: List[LibraryDownload] = []
        dl = data.get("downloads", {})
        if "artifact" in dl:
            a = dl["artifact"]
            downloads.append(LibraryDownload(
                url=a.get("url", ""),
                path=a.get("path", ""),
                sha1=a.get("sha1", ""),
                size=a.get("size", 0),
            ))
        for classifier, info in dl.get("classifiers", {}).items():
            downloads.append(LibraryDownload(
                url=info.get("url", ""),
                path=info.get("path", f"natives/{classifier}.jar"),
                sha1=info.get("sha1", ""),
                size=info.get("size", 0),
            ))

        # Natives
        natives = {k: v.replace("${arch}", self._arch_bits())
                   for k, v in data.get("natives", {}).items()}

        # Fallback: если downloads нет, но есть name — генерируем maven URL
        if not downloads and "name" in data:
            downloads = self._maven_to_downloads(data["name"], data.get("url"))

        return Library(
            name=data.get("name", ""),
            downloads=downloads,
            natives=natives,
            rules=rules,
            url=data.get("url"),
            extract_exclude=data.get("extract", {}).get("exclude", []),
        )

    @staticmethod
    def _arch_bits() -> str:
        import platform
        return "64" if platform.machine().endswith("64") else "32"

    @staticmethod
    def _maven_to_downloads(coord: str, base_url: Optional[str]) -> List[LibraryDownload]:
        """Преобразовать maven coordinate в путь и URL."""
        parts = coord.split(":")
        if len(parts) < 3:
            return []
        group, artifact, version = parts[0], parts[1], parts[2]
        classifier = parts[3] if len(parts) > 3 else None

        path_group = group.replace(".", "/")
        if classifier:
            filename = f"{artifact}-{version}-{classifier}.jar"
            rel_path = f"{path_group}/{artifact}/{version}/{filename}"
        else:
            filename = f"{artifact}-{version}.jar"
            rel_path = f"{path_group}/{artifact}/{version}/{filename}"

        base = (base_url or "https://libraries.minecraft.net/").rstrip("/") + "/"
        return [LibraryDownload(url=f"{base}{rel_path}", path=rel_path)]
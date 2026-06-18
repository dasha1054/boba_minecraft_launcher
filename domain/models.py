"""Доменные модели лаунчера."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, List, Optional


class LoaderType(str, Enum):
    VANILLA = "vanilla"
    FORGE = "forge"
    FABRIC = "fabric"
    QUILT = "quilt"
    NEOFORGE = "neoforge"


class InstanceState(str, Enum):
    IDLE = "idle"
    PREPARING = "preparing"
    DOWNLOADING = "downloading"
    LAUNCHING = "launching"
    RUNNING = "running"
    CRASHED = "crashed"
    STOPPED = "stopped"


class AccountType(str, Enum):
    MICROSOFT = "microsoft"
    OFFLINE = "offline"
    LEGACY = "legacy"


@dataclass
class Account:
    id: str
    username: str
    account_type: AccountType
    access_token: str = ""
    uuid: str = ""
    refresh_token: str = ""
    expires_at: int = 0
    skin_url: Optional[str] = None

    @property
    def is_expired(self) -> bool:
        # Offline-аккаунты никогда не истекают
        if self.account_type == AccountType.OFFLINE:
            return False
        # expires_at == 0 означает "нет информации об истечении"
        if self.expires_at == 0:
            return False
        import time
        return time.time() >= self.expires_at

    @property
    def display_name(self) -> str:
        prefix = {
            "microsoft": "🟢",
            "offline": "🔓",   # Иконка "разблокировано" для offline
            "legacy": "🔵"
        }[self.account_type.value]
        suffix = "" if self.account_type != AccountType.OFFLINE else " [offline]"
        return f"{prefix} {self.username}{suffix}"

    @property
    def is_offline(self) -> bool:
        """Быстрая проверка, является ли аккаунт автономным."""
        return self.account_type == AccountType.OFFLINE


# ... остальные модели (LibraryRule, LibraryDownload, Library, VersionManifest,
# InstanceConfig, GlobalSettings) остаются без изменений

@dataclass
class LibraryRule:
    """Правило из version.json — определяет, нужна ли библиотека на данной OS."""
    action: str  # "allow" | "disallow"
    os_name: Optional[str] = None
    os_version: Optional[str] = None
    os_arch: Optional[str] = None

    def matches(self, os_name: str, os_arch: str) -> bool:
        if self.os_name and self.os_name != os_name:
            return False
        if self.os_arch and self.os_arch != os_arch:
            return False
        return True


@dataclass
class LibraryDownload:
    url: str
    path: str  # относительный путь внутри libraries/
    sha1: str = ""
    size: int = 0


@dataclass
class Library:
    name: str  # maven coordinate: "group:artifact:version"
    downloads: list[LibraryDownload] = field(default_factory=list)
    natives: dict[str, str] = field(default_factory=dict)  # os -> classifier
    rules: list[LibraryRule] = field(default_factory=list)
    url: Optional[str] = None  # custom repo
    extract_exclude: list[str] = field(default_factory=list)

    def is_allowed(self, os_name: str, os_arch: str) -> bool:
        if not self.rules:
            return True
        allowed = False
        for rule in self.rules:
            if rule.matches(os_name, os_arch):
                allowed = (rule.action == "allow")
        return allowed


@dataclass
class VersionManifest:
    """Распарсенный version.json конкретной версии Minecraft."""
    id: str
    type: str  # release / snapshot / old_beta
    main_class: str
    assets: str  # asset index id
    asset_index_url: str
    asset_index_sha1: str = ""
    asset_index_size: int = 0
    libraries: list[Library] = field(default_factory=list)
    client_download_url: str = ""
    client_sha1: str = ""
    client_size: int = 0
    java_version_major: int = 8
    arguments_game: list[Any] = field(default_factory=list)
    arguments_jvm: list[Any] = field(default_factory=list)
    release_time: str = ""
    inherits_from: Optional[str] = None  # для Forge/Fabric


@dataclass
class InstanceConfig:
    name: str
    minecraft_version: str
    loader: LoaderType = LoaderType.VANILLA
    loader_version: str = ""
    min_ram_mb: int = 512
    max_ram_mb: int = 4096
    java_path: str = ""
    custom_jvm_args: list[str] = field(default_factory=list)
    resolution: tuple[int, int] = (854, 480)
    installed_mods: list[str] = field(default_factory=list)
    icon_path: str = ""  # pack.png
    last_played: int = 0

    @property
    def version_display(self) -> str:
        if self.loader == LoaderType.VANILLA:
            return self.minecraft_version
        return f"{self.minecraft_version} · {self.loader.value} {self.loader_version}"


@dataclass
class GlobalSettings:
    default_max_ram_mb: int = 4096
    default_java_path: str = ""
    theme: str = "dark"
    language: str = "ru"
    close_on_launch: bool = False
    telemetry_enabled: bool = False
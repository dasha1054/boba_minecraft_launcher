"""Глобальная конфигурация и пути."""
from __future__ import annotations

import os
import platform
from dataclasses import dataclass
from pathlib import Path


def _detect_os() -> str:
    s = platform.system().lower()
    if s == "darwin":
        return "macos"
    if s == "windows":
        return "windows"
    return "linux"


def _detect_arch() -> str:
    m = platform.machine().lower()
    if m in ("amd64", "x86_64"):
        return "x86_64"
    if m in ("arm64", "aarch64"):
        return "arm64"
    if m in ("x86", "i386", "i686"):
        return "x86"
    return m


@dataclass(frozen=True)
class AppConfig:
    """Неизменяемая конфигурация приложения."""

    APP_NAME: str = "BobaLauncher"
    VERSION: str = "3.0.0"
    USER_AGENT: str = "BobaLauncher/3.0 (+https://github.com/bobalauncher)"

    # Remote URLs
    PISTON_META_MANIFEST: str = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
    MODRINTH_API: str = "https://api.modrinth.com/v2"
    LAUNCHER_UPDATE_URL: str = "https://api.bobalauncher.app/v1/update"

    # Microsoft OAuth
    # Используем Client ID от minecraft-launcher-lib (работает без регистрации)
    MS_CLIENT_ID: str = os.getenv("BOBA_MS_CLIENT_ID", "00000000-0000-0000-0000-000000000000")
    MS_REDIRECT_URI: str = "http://127.0.0.1:17458/auth"
    MS_SCOPES: str = "XboxLive.signin offline_access"

    # Paths
    @staticmethod
    def _data_root() -> Path:
        s = platform.system()
        if s == "Windows":
            base = Path(os.getenv("APPDATA", Path.home() / "AppData" / "Roaming"))
        elif s == "Darwin":
            base = Path.home() / "Library" / "Application Support"
        else:
            base = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        return base / "BobaLauncher"

    @staticmethod
    def data_dir() -> Path:
        p = AppConfig._data_root()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @staticmethod
    def instances_dir() -> Path:
        p = AppConfig.data_dir() / "instances"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @staticmethod
    def cache_dir() -> Path:
        p = AppConfig.data_dir() / "cache"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @staticmethod
    def assets_dir() -> Path:
        p = AppConfig.data_dir() / "assets"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @staticmethod
    def libraries_dir() -> Path:
        p = AppConfig.data_dir() / "libraries"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @staticmethod
    def logs_dir() -> Path:
        p = AppConfig.data_dir() / "logs"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @staticmethod
    def config_file() -> Path:
        return AppConfig.data_dir() / "config.json"

    @staticmethod
    def accounts_file() -> Path:
        return AppConfig.data_dir() / "accounts.json"

    # Runtime detection
    OS: str = _detect_os()
    ARCH: str = _detect_arch()

    # JVM defaults
    DEFAULT_MIN_RAM_MB: int = 512
    DEFAULT_MAX_RAM_MB: int = 4096
    DEFAULT_JVM_ARGS: tuple = (
        "-XX:+UseG1GC",
        "-XX:+UnlockExperimentalVMOptions",
        "-XX:G1NewSizePercent=20",
        "-XX:G1ReservePercent=20",
        "-XX:MaxGCPauseMillis=50",
        "-XX:G1HeapRegionSize=32M",
        "-XX:+IgnoreUnrecognizedVMOptions",
    )
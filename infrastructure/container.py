"""DI-контейнер."""
from __future__ import annotations

from typing import Optional

from domain.events import EventBus
from infrastructure.config import AppConfig
from infrastructure.http_client import HttpClient
from services.auth_service import AuthService
from services.download_service import DownloadService
from services.instance_service import InstanceService
from services.java_service import JavaService
from services.launcher_service import LauncherService
from services.modrinth_service import ModrinthService
from services.updater_service import UpdaterService
from services.version_manifest_service import VersionManifestService


class Container:
    def __init__(self) -> None:
        self.config = AppConfig()
        self._http: Optional[HttpClient] = None
        self._event_bus: Optional[EventBus] = None
        self._manifest_service: Optional[VersionManifestService] = None
        self._download_service: Optional[DownloadService] = None
        self._instance_service: Optional[InstanceService] = None
        self._auth_service: Optional[AuthService] = None
        self._modrinth_service: Optional[ModrinthService] = None
        self._updater_service: Optional[UpdaterService] = None
        self._java_service: Optional[JavaService] = None
        self._launcher_service: Optional[LauncherService] = None

    def bootstrap(self) -> None:
        for p in (AppConfig.data_dir(), AppConfig.instances_dir(),
                  AppConfig.cache_dir(), AppConfig.assets_dir(),
                  AppConfig.libraries_dir(), AppConfig.logs_dir()):
            p.mkdir(parents=True, exist_ok=True)

        # Подавляем warnings от minecraft_launcher_lib (у него свой Session с маленьким пулом)
        import logging
        logging.getLogger("urllib3.connectionpool").setLevel(logging.ERROR)

    @property
    def http(self) -> HttpClient:
        if self._http is None:
            self._http = HttpClient(timeout=30.0, max_retries=3)
        return self._http

    @property
    def event_bus(self) -> EventBus:
        if self._event_bus is None:
            self._event_bus = EventBus()
        return self._event_bus

    @property
    def java_service(self) -> JavaService:
        if self._java_service is None:
            self._java_service = JavaService(cache_dir=AppConfig.cache_dir())
        return self._java_service

    @property
    def manifest_service(self) -> VersionManifestService:
        if self._manifest_service is None:
            self._manifest_service = VersionManifestService(
                http=self.http, cache_dir=AppConfig.cache_dir()
            )
        return self._manifest_service

    @property
    def download_service(self) -> DownloadService:
        if self._download_service is None:
            self._download_service = DownloadService(
                http=self.http, assets_dir=AppConfig.assets_dir(),
                libraries_dir=AppConfig.libraries_dir(),
                event_bus=self.event_bus, max_workers=8,
            )
        return self._download_service

    @property
    def instance_service(self) -> InstanceService:
        if self._instance_service is None:
            self._instance_service = InstanceService(
                instances_dir=AppConfig.instances_dir(),
                config_file=AppConfig.config_file(),
            )
        return self._instance_service

    @property
    def launcher_service(self) -> LauncherService:
        if self._launcher_service is None:
            self._launcher_service = LauncherService(
                event_bus=self.event_bus, java_service=self.java_service,
            )
        return self._launcher_service

    @property
    def auth_service(self) -> AuthService:
        if self._auth_service is None:
            self._auth_service = AuthService(
                config=self.config, accounts_file=AppConfig.accounts_file(),
                event_bus=self.event_bus,
            )
        return self._auth_service

    @property
    def modrinth_service(self) -> ModrinthService:
        if self._modrinth_service is None:
            self._modrinth_service = ModrinthService(
                http=self.http, cache_dir=AppConfig.cache_dir(),
            )
        return self._modrinth_service

    @property
    def updater_service(self) -> UpdaterService:
        if self._updater_service is None:
            self._updater_service = UpdaterService(
                http=self.http, cache_dir=AppConfig.cache_dir(),
            )
        return self._updater_service

    def shutdown(self) -> None:
        if self._http:
            self._http.close()
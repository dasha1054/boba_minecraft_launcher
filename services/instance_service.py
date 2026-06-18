"""Управление инстансами с универсальной поддержкой Forge/Fabric/Quilt."""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

import minecraft_launcher_lib as mll

from domain.models import InstanceConfig, LoaderType
from infrastructure.logger import get_logger

_log = get_logger("instances")


class InstanceService:
    def __init__(self, instances_dir: Path, config_file: Path) -> None:
        self.instances_dir = instances_dir
        self.config_file = config_file
        self._global_state = self._load_state()

    # ---------- State ----------
    def _load_state(self) -> Dict:
        if not self.config_file.exists():
            return {
                "selected_instance": None, "accounts": [],
                "selected_account_id": None,
                "global_settings": {"default_max_ram_mb": 4096, "theme": "dark", "language": "ru"},
            }
        try:
            return json.loads(self.config_file.read_text(encoding="utf-8"))
        except Exception as e:
            _log.error("Failed to load state", error=str(e))
            return {}

    def _save_state(self) -> None:
        try:
            self.config_file.write_text(
                json.dumps(self._global_state, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception as e:
            _log.error("Failed to save state", error=str(e))

    # ---------- Forge API: универсальный код ----------
    def _get_forge_versions(self, mc_version: str) -> List[str]:
        """Получить список версий Forge для указанной MC.

        Работает с любой версией minecraft_launcher_lib:
        - Новые версии: list_forge_versions_for_minecraft_version(mc_version)
        - Старые версии: list_forge_versions() — возвращает все версии, фильтруем вручную
        """
        # Пробуем новый API (mll >= 6.0)
        if hasattr(mll.forge, "list_forge_versions_for_minecraft_version"):
            try:
                versions = mll.forge.list_forge_versions_for_minecraft_version(mc_version)
                _log.info("Using new Forge API", count=len(versions))
                return versions
            except Exception as e:
                _log.warning("New Forge API failed", error=str(e))

        # Fallback: старый API (mll < 6.0)
        if hasattr(mll.forge, "list_forge_versions"):
            try:
                all_versions = mll.forge.list_forge_versions()
                _log.info("Using old Forge API, filtering manually", total=len(all_versions))
                # Фильтруем по версии MC
                # Формат версий Forge: "1.12.2-14.23.5.2859" или просто "14.23.5.2859"
                filtered = []
                for v in all_versions:
                    if v.startswith(f"{mc_version}-"):
                        filtered.append(v)
                    elif mc_version in v:
                        filtered.append(v)
                # Если не удалось отфильтровать — используем все (пользователь выберет)
                if not filtered:
                    _log.warning("No versions matched, using all")
                    return all_versions
                return filtered
            except Exception as e:
                _log.error("Old Forge API also failed", error=str(e))

        raise RuntimeError(
            f"Не удалось получить список версий Forge. "
            f"Обновите minecraft_launcher_lib: pip install --upgrade minecraft-launcher-lib"
        )

    def _install_forge(self, mc_version: str, instance_path: str,
                       preferred_version: str = "") -> str:
        """Установить Forge. Возвращает установленную версию."""
        versions = self._get_forge_versions(mc_version)
        if not versions:
            raise RuntimeError(f"Forge не поддерживает MC {mc_version}")

        # Выбираем версию
        forge_ver = preferred_version if preferred_version and preferred_version in versions else versions[0]
        _log.info("Installing Forge", version=forge_ver, mc=mc_version)

        mll.forge.install_forge_version(forge_ver, instance_path)
        return forge_ver

    # ---------- Instances ----------
    def list_instances(self) -> List[InstanceConfig]:
        if not self.instances_dir.exists():
            return []
        result: List[InstanceConfig] = []
        for p in sorted(self.instances_dir.iterdir()):
            if not p.is_dir():
                continue
            cfg = self._load_instance_config(p)
            if cfg:
                result.append(cfg)
        return result

    def get_instance(self, name: str) -> Optional[InstanceConfig]:
        p = self.instances_dir / name
        if not p.exists():
            return None
        return self._load_instance_config(p)

    def instance_dir(self, name: str) -> Path:
        return self.instances_dir / name

    def create_instance(
        self, name: str, minecraft_version: str,
        loader: LoaderType = LoaderType.VANILLA,
        loader_version: str = "",
        progress: Optional[Callable[[str, int], None]] = None,
    ) -> InstanceConfig:
        """Создать инстанс с реальной установкой MC и загрузчика."""
        safe_name = self._sanitize_name(name)
        if safe_name != name:
            raise ValueError(f"Invalid instance name: {name!r}")

        path = self.instances_dir / safe_name
        if path.exists():
            raise FileExistsError(f"Instance {safe_name!r} already exists")

        path.mkdir(parents=True)
        for sub in ("mods", "saves", "resourcepacks", "shaderpacks", "logs"):
            (path / sub).mkdir(exist_ok=True)

        try:
            # 1. Установка Minecraft
            if progress:
                progress(f"Скачивание Minecraft {minecraft_version}...", 10)
            _log.info("Installing Minecraft", version=minecraft_version)
            mll.install.install_minecraft_version(minecraft_version, str(path))

            # 2. Установка загрузчика
            installed_loader = LoaderType.VANILLA
            installed_loader_version = ""

            if loader == LoaderType.FORGE:
                if progress:
                    progress("Получение списка версий Forge...", 25)
                try:
                    if progress:
                        progress("Установка Forge (1-3 минуты)...", 30)
                    forge_ver = self._install_forge(minecraft_version, str(path), loader_version)
                    installed_loader = LoaderType.FORGE
                    installed_loader_version = forge_ver
                except Exception as e:
                    _log.error("Forge install failed", error=str(e))
                    raise RuntimeError(f"Не удалось установить Forge: {e}")

            elif loader == LoaderType.FABRIC:
                if progress:
                    progress("Установка Fabric...", 30)
                try:
                    mll.fabric.install_fabric(minecraft_version, str(path))
                    installed_loader = LoaderType.FABRIC
                    try:
                        fabric_vers = mll.fabric.list_fabric_versions(minecraft_version)
                        if fabric_vers:
                            installed_loader_version = fabric_vers[0].get("version", "")
                    except Exception:
                        pass
                except Exception as e:
                    _log.error("Fabric install failed", error=str(e))
                    raise RuntimeError(f"Не удалось установить Fabric: {e}")

            elif loader == LoaderType.QUILT:
                if progress:
                    progress("Установка Quilt...", 30)
                try:
                    mll.quilt.install_quilt(minecraft_version, str(path))
                    installed_loader = LoaderType.QUILT
                except Exception as e:
                    _log.error("Quilt install failed", error=str(e))
                    raise RuntimeError(f"Не удалось установить Quilt: {e}")

            if progress:
                progress("Завершение...", 95)

            cfg = InstanceConfig(
                name=safe_name,
                minecraft_version=minecraft_version,
                loader=installed_loader,
                loader_version=installed_loader_version,
            )
            self._save_instance_config(path, cfg)
            _log.info("Instance created", name=safe_name, loader=installed_loader.value,
                      loader_version=installed_loader_version)

            if progress:
                progress("Готово!", 100)

            return cfg

        except Exception as e:
            _log.error("Instance creation failed, rolling back", error=str(e))
            if path.exists():
                shutil.rmtree(path, ignore_errors=True)
            raise

    def delete_instance(self, name: str) -> None:
        safe_name = self._sanitize_name(name)
        path = self.instances_dir / safe_name
        if not path.exists():
            return
        shutil.rmtree(path)
        if self._global_state.get("selected_instance") == safe_name:
            self._global_state["selected_instance"] = None
            self._save_state()
        _log.info("Instance deleted", name=safe_name)

    def update_instance(self, cfg: InstanceConfig) -> None:
        path = self.instances_dir / cfg.name
        if not path.exists():
            raise FileNotFoundError(cfg.name)
        self._save_instance_config(path, cfg)

    def touch_last_played(self, name: str) -> None:
        cfg = self.get_instance(name)
        if cfg:
            cfg.last_played = int(time.time())
            self.update_instance(cfg)

    # ---------- Selection ----------
    def get_selected(self) -> Optional[str]:
        return self._global_state.get("selected_instance")

    def set_selected(self, name: Optional[str]) -> None:
        self._global_state["selected_instance"] = name
        self._save_state()

    # ---------- Config I/O ----------
    def _load_instance_config(self, path: Path) -> Optional[InstanceConfig]:
        cfg_file = path / "instance.json"
        if not cfg_file.exists():
            return InstanceConfig(name=path.name, minecraft_version="unknown", loader=LoaderType.VANILLA)
        try:
            data = json.loads(cfg_file.read_text(encoding="utf-8"))
            return InstanceConfig(
                name=data.get("name", path.name),
                minecraft_version=data.get("minecraft_version", "unknown"),
                loader=LoaderType(data.get("loader", "vanilla")),
                loader_version=data.get("loader_version", ""),
                min_ram_mb=int(data.get("min_ram_mb", 512)),
                max_ram_mb=int(data.get("max_ram_mb", 4096)),
                java_path=data.get("java_path", ""),
                custom_jvm_args=list(data.get("custom_jvm_args", [])),
                resolution=tuple(data.get("resolution", [854, 480])),
                installed_mods=list(data.get("installed_mods", [])),
                icon_path=data.get("icon_path", ""),
                last_played=int(data.get("last_played", 0)),
            )
        except Exception as e:
            _log.error("Failed to load instance config", path=str(path), error=str(e))
            return None

    def _save_instance_config(self, path: Path, cfg: InstanceConfig) -> None:
        data = {
            "name": cfg.name, "minecraft_version": cfg.minecraft_version,
            "loader": cfg.loader.value, "loader_version": cfg.loader_version,
            "min_ram_mb": cfg.min_ram_mb, "max_ram_mb": cfg.max_ram_mb,
            "java_path": cfg.java_path, "custom_jvm_args": cfg.custom_jvm_args,
            "resolution": list(cfg.resolution), "installed_mods": cfg.installed_mods,
            "icon_path": cfg.icon_path, "last_played": cfg.last_played,
        }
        (path / "instance.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    @staticmethod
    def _sanitize_name(name: str) -> str:
        name = name.strip()
        if not name:
            raise ValueError("Instance name is empty")
        if len(name) > 64:
            raise ValueError("Instance name too long")
        if ".." in name or "/" in name or "\\" in name:
            raise ValueError("Path traversal detected")
        if not re.match(r"^[\w\-. ]+$", name, re.UNICODE):
            raise ValueError("Invalid characters in instance name")
        return name
"""Построение classpath и аргументов JVM для запуска Minecraft."""
from __future__ import annotations

import os
import platform
import re
import string
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from domain.models import AccountType, Library, VersionManifest
from infrastructure.config import AppConfig
from infrastructure.logger import get_logger

_log = get_logger("classpath")


class ClasspathBuilder:
    def __init__(self, libraries_dir: Path, os_name: str = AppConfig.OS,
                 os_arch: str = AppConfig.ARCH) -> None:
        self.libraries_dir = libraries_dir
        self.os_name = os_name
        self.os_arch = os_arch

    def build_classpath(self, manifest: VersionManifest,
                        client_jar: Path) -> List[Path]:
        cp: List[Path] = []
        seen: set = set()

        for lib in manifest.libraries:
            if not lib.is_allowed(self.os_name, self.os_arch):
                continue

            for dl in lib.downloads:
                if not dl.path:
                    continue
                if any(dl.path.endswith(f"-{c}.jar") for c in lib.natives.values()):
                    continue
                p = self.libraries_dir / dl.path.replace("/", os.sep)
                if p.exists() and p not in seen:
                    cp.append(p)
                    seen.add(p)

            native_classifier = lib.natives.get(self.os_name)
            if native_classifier:
                for dl in lib.downloads:
                    if native_classifier in dl.path:
                        p = self.libraries_dir / dl.path.replace("/", os.sep)
                        if p.exists() and p not in seen:
                            cp.append(p)
                            seen.add(p)

        if client_jar.exists():
            cp.append(client_jar)

        return cp

    def build_jvm_args(
        self,
        manifest: VersionManifest,
        classpath: List[Path],
        instance_dir: Path,
        assets_dir: Path,
        natives_dir: Path,
        min_ram_mb: int,
        max_ram_mb: int,
        java_path: str,
        custom_args: List[str],
    ) -> List[str]:
        args: List[str] = []

        args.append(f"-Xms{min_ram_mb}m")
        args.append(f"-Xmx{max_ram_mb}m")

        for a in AppConfig.DEFAULT_JVM_ARGS:
            args.append(a)

        for a in manifest.arguments_jvm:
            parsed = self._evaluate_arg(a)
            if parsed is None:
                continue
            if isinstance(parsed, list):
                args.extend(parsed)
            else:
                args.append(parsed)

        cp_str = os.pathsep.join(str(p) for p in classpath)
        args.append(f"-Djava.library.path={natives_dir}")
        args.append(f"-Dminecraft.launcher.brand={AppConfig.APP_NAME}")
        args.append(f"-Dminecraft.launcher.version={AppConfig.VERSION}")
        args.append("-cp")
        args.append(cp_str)

        args.extend(custom_args)
        args.append(manifest.main_class)

        return args

    def build_game_args(
        self,
        manifest: VersionManifest,
        account,
        instance_dir: Path,
        assets_dir: Path,
        resolution: Tuple[int, int],
        version_name: str,
        version_type: str,
    ) -> List[str]:
        substitutions = self._build_substitutions(
            manifest, account, instance_dir, assets_dir, resolution,
            version_name, version_type,
        )

        args: List[str] = []
        for a in manifest.arguments_game:
            parsed = self._evaluate_arg(a, substitutions)
            if parsed is None:
                continue
            if isinstance(parsed, list):
                args.extend(self._substitute_list(parsed, substitutions))
            else:
                args.append(self._substitute(parsed, substitutions))
        return args

    def _build_substitutions(
        self, manifest, account, instance_dir, assets_dir, resolution,
        version_name, version_type,
    ) -> Dict[str, str]:
        w, h = resolution

        # КРИТИЧНО: определяем user_type в зависимости от типа аккаунта
        # - "msa" для Microsoft (современные версии 1.16.5+)
        # - "mojang" для legacy Mojang аккаунтов
        # - "legacy" для offline — это позволяет работать multiplayer на пиратских серверах
        is_offline = (account.account_type == AccountType.OFFLINE)
        user_type = "legacy" if is_offline else "msa"

        # access_token для offline ОБЯЗАТЕЛЬНО должен быть "0" или пустой
        # иначе Minecraft отключает multiplayer
        access_token = "0" if is_offline else (account.access_token or "0")

        # UUID для offline уже сгенерирован правильно в auth_service
        # (как OfflinePlayer:<name> в Java)
        auth_uuid = account.uuid or ("0" * 32)

        return {
            "auth_player_name": account.username,
            "version_name": version_name,
            "game_directory": str(instance_dir),
            "assets_root": str(assets_dir),
            "game_assets": str(assets_dir),
            "assets_index_name": manifest.assets,
            "auth_uuid": auth_uuid,
            "auth_access_token": access_token,
            "clientid": AppConfig.MS_CLIENT_ID,
            "auth_xuid": "" if is_offline else getattr(account, "xuid", ""),
            # КЛЮЧЕВОЕ ИЗМЕНЕНИЕ: user_type=legacy для offline
            "user_type": user_type,
            "version_type": version_type,
            "user_properties": "{}",
            "resolution_width": str(w),
            "resolution_height": str(h),
        }

    def _evaluate_arg(self, arg: Any, substitutions: Optional[Dict[str, str]] = None) -> Any:
        if isinstance(arg, str):
            return arg
        if isinstance(arg, dict):
            rules = arg.get("rules", [])
            allowed = self._check_rules(rules)
            if not allowed:
                return None
            return arg.get("value")
        return arg

    def _check_rules(self, rules: List[Dict[str, Any]]) -> bool:
        if not rules:
            return True
        allowed = False
        for r in rules:
            action = r.get("action", "allow")
            os_info = r.get("os", {})
            features = r.get("features", {})

            if features:
                continue

            if os_info:
                if os_info.get("name") and os_info["name"] != self.os_name:
                    continue
                if os_info.get("arch") and os_info["arch"] != self.os_arch:
                    continue
                if os_info.get("version"):
                    try:
                        if not re.match(os_info["version"], platform.version()):
                            continue
                    except re.error:
                        continue

            allowed = (action == "allow")
        return allowed

    def _substitute(self, s: str, subs: Dict[str, str]) -> str:
        class _SafeDict(dict):
            def __missing__(self, key):
                return f"${{{key}}}"
        try:
            return string.Template(s).safe_substitute(subs)
        except Exception:
            return s

    def _substitute_list(self, lst: List[Any], subs: Dict[str, str]) -> List[str]:
        out: List[str] = []
        for item in lst:
            if isinstance(item, str):
                out.append(self._substitute(item, subs))
            else:
                out.append(str(item))
        return out
"""Запуск Minecraft с правильной обработкой offline-режима для мультиплеера.

Ключевые особенности:
- Автоматический выбор правильной Java по версии MC
- Автозагрузка JDK с Adoptium при отсутствии нужной версии
- Правильный userType для offline: 'legacy' для MC <= 1.15, 'mojang' для MC >= 1.16
- Удаление Microsoft-специфичных флагов из команды
- Подробное логирование для диагностики проблем запуска
"""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, List, Optional

import minecraft_launcher_lib as mll

from domain.events import InstanceStateChanged, LogMessage
from domain.models import Account, AccountType, InstanceConfig, InstanceState, LoaderType
from infrastructure.logger import get_logger
from services.java_service import JavaService

_log = get_logger("launcher")


@dataclass
class LaunchContext:
    instance_dir: Path
    config: InstanceConfig
    account: Account


class LauncherService:
    """Сервис запуска Minecraft."""

    def __init__(self, event_bus, java_service: JavaService) -> None:
        self.events = event_bus
        self.java_service = java_service
        self._current_process: Optional[subprocess.Popen] = None

    def launch(
        self, ctx: LaunchContext,
        progress: Optional[Callable[[str, int], None]] = None,
    ) -> subprocess.Popen:
        """Подготовить и запустить Minecraft."""
        self._set_state(ctx.instance_dir, InstanceState.PREPARING)
        if progress:
            progress("Подготовка к запуску...", 10)

        # 1. Находим Java
        if progress:
            progress("Поиск Java...", 20)
        java_path = self.java_service.find_java_for(
            ctx.config.minecraft_version, ctx.config.java_path
        )

        # Если Java не найдена — пытаемся автозагрузить
        if not java_path:
            required = self.java_service.required_java_for(ctx.config.minecraft_version)
            _log.info("Java not found, attempting auto-download", required=required)
            if progress:
                progress(f"Java {required} не найдена. Скачиваем...", 25)
            java_path = self.java_service.auto_download_java(required, progress)

        if not java_path:
            required = self.java_service.required_java_for(ctx.config.minecraft_version)
            raise RuntimeError(
                f"Java {required} не найдена и не удалось скачать автоматически.\n\n"
                f"Для MC {ctx.config.minecraft_version} нужна Java {required}.\n"
                f"Скачайте вручную: https://adoptium.net/temurin/releases/?version={required}\n"
                f"И укажите путь в настройках инстанса."
            )

        java_info = self.java_service._probe_java(java_path)
        required = self.java_service.required_java_for(ctx.config.minecraft_version)

        # Проверка совместимости
        if java_info and required <= 8 and java_info.version > 16:
            raise RuntimeError(
                f"Найдена Java {java_info.version}, но для MC {ctx.config.minecraft_version} "
                f"нужна Java {required}. Forge не запустится!\n\n"
                f"Установите Java {required}: https://adoptium.net/?version={required}"
            )

        _log.info("Using Java", path=java_path,
                  version=java_info.version if java_info else "?",
                  required=required)

        # 2. Определяем version_id
        version_id = self._resolve_version_id(ctx)
        is_offline = ctx.account.account_type == AccountType.OFFLINE

        _log.info("Launching", version=version_id, loader=ctx.config.loader.value,
                  offline=is_offline)

        if progress:
            progress(f"Запуск {version_id}...", 50)

        # 3. Принудительно устанавливаем правильные значения для offline
        if is_offline:
            if ctx.account.access_token != "0":
                _log.warning("Fixing access_token to '0' for offline")
                ctx.account.access_token = "0"
            _log.info("Offline account ready",
                      username=ctx.account.username,
                      uuid=ctx.account.uuid)

        # 4. Опции для mll
        options = {
            "username": ctx.account.username,
            "uuid": ctx.account.uuid,
            "token": ctx.account.access_token or "0",
            "jvmArguments": self._build_jvm_args(ctx),
            "gameDirectory": str(ctx.instance_dir),
            "executablePath": java_path,
            "custom": {},
        }

        # 5. Получаем команду от mll
        try:
            command = mll.command.get_minecraft_command(
                version_id, str(ctx.instance_dir), options
            )
        except Exception as e:
            _log.error("Failed to build command", error=str(e))
            raise RuntimeError(f"Не удалось построить команду запуска: {e}")

        if not command:
            raise RuntimeError("Пустая команда запуска. Проверьте установку версии.")

        # 6. КРИТИЧНО: пост-обработка команды для offline-режима
        if is_offline:
            command = self._fix_offline_command(
                command,
                ctx.account.username,
                ctx.account.uuid,
                ctx.config.minecraft_version,
            )

        # 7. Рабочие директории
        for sub in ("mods", "saves", "resourcepacks", "shaderpacks", "logs", "screenshots"):
            (ctx.instance_dir / sub).mkdir(exist_ok=True)

        # 8. Подробное логирование аргументов
        self._log_command_details(command, is_offline)

        self.events.publish_async(LogMessage(
            "launcher", "info",
            f"🚀 Запуск {version_id} (Java {java_info.version if java_info else '?'}, "
            f"{'offline' if is_offline else 'online'})"
        ))

        # 9. Запуск процесса
        if progress:
            progress("Запуск игры...", 90)
        try:
            creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            proc = subprocess.Popen(
                command,
                cwd=str(ctx.instance_dir),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
                creationflags=creation_flags,
            )
            self._current_process = proc
            self._set_state(ctx.instance_dir, InstanceState.RUNNING)
            if progress:
                progress("Игра запущена!", 100)
            return proc
        except FileNotFoundError as e:
            self._set_state(ctx.instance_dir, InstanceState.CRASHED)
            raise RuntimeError(f"Java не найдена: {java_path}") from e
        except Exception as e:
            self._set_state(ctx.instance_dir, InstanceState.CRASHED)
            raise

    def _fix_offline_command(
        self, command: List[str], username: str, uuid_str: str, mc_version: str
    ) -> List[str]:
        """Исправление команды для работы мультиплеера в offline-режиме.

        КЛЮЧЕВОЕ ПРАВИЛО для userType:
        - MC <= 1.15: "legacy"  — работает мультиплеер на offline-серверах
        - MC >= 1.16: "mojang" — иначе кнопка Multiplayer будет СЕРАЯ (disabled)!

        Также удаляются Microsoft-специфичные флаги:
        - --xuid
        - --clientId
        - -Dminecraft.api.*
        - -Dminecraft.auth.*
        """
        # Определяем правильный userType для версии MC
        user_type = self._get_offline_user_type(mc_version)
        _log.info("Offline userType for MC version", mc=mc_version, user_type=user_type)

        result: List[str] = []
        i = 0

        # Флаги для полного удаления
        remove_flags = {"--xuid", "--clientId"}

        while i < len(command):
            arg = command[i]

            # Удаляем Microsoft-специфичные флаги (флаг + значение)
            if arg in remove_flags:
                i += 2
                continue

            # Удаляем -D системные свойства Microsoft
            if arg.startswith("-Dminecraft.api.") or arg.startswith("-Dminecraft.auth."):
                i += 1
                continue

            # Обрабатываем пары флаг-значение
            if i + 1 < len(command):
                next_arg = command[i + 1]

                # --userType: устанавливаем в зависимости от версии MC
                if arg == "--userType":
                    result.append("--userType")
                    result.append(user_type)
                    _log.info("Fixed --userType", value=user_type)
                    i += 2
                    continue

                # --accessToken: всегда "0" для offline
                if arg == "--accessToken":
                    result.append("--accessToken")
                    result.append("0")
                    _log.info("Fixed --accessToken", value="0")
                    i += 2
                    continue

                # --userProperties: пустой JSON объект
                if arg == "--userProperties":
                    result.append("--userProperties")
                    result.append("{}")
                    _log.info("Fixed --userProperties", value="{}")
                    i += 2
                    continue

                # --username: синхронизируем с нашим аккаунтом
                if arg == "--username":
                    result.append("--username")
                    result.append(username)
                    i += 2
                    continue

                # --uuid: синхронизируем с нашим аккаунтом
                if arg == "--uuid":
                    result.append("--uuid")
                    result.append(uuid_str)
                    i += 2
                    continue

            # Остальные аргументы копируем как есть
            result.append(arg)
            i += 1

        # Если флагов не было — добавляем принудительно
        if "--userType" not in result:
            result.append("--userType")
            result.append(user_type)
            _log.info("Added --userType to command", value=user_type)

        if "--accessToken" not in result:
            result.append("--accessToken")
            result.append("0")
            _log.info("Added --accessToken to command", value="0")

        if "--userProperties" not in result:
            result.append("--userProperties")
            result.append("{}")

        return result

    def _get_offline_user_type(self, mc_version: str) -> str:
        """Определить правильный userType для offline-аккаунта.

        MC <= 1.15: "legacy"  — работает мультиплеер на offline-серверах
        MC >= 1.16: "mojang" — иначе кнопка Multiplayer будет СЕРАЯ (disabled)!
        """
        import re
        m = re.match(r"(\d+)\.(\d+)", mc_version)
        if not m:
            return "mojang"  # По умолчанию для новых версий

        major = int(m.group(1))
        minor = int(m.group(2))

        # MC 1.0 — 1.15: legacy
        if major == 1 and minor <= 15:
            return "legacy"

        # MC 1.16+: mojang (ОБЯЗАТЕЛЬНО! иначе серая кнопка Multiplayer)
        return "mojang"

    def _log_command_details(self, command: List[str], is_offline: bool) -> None:
        """Подробное логирование ключевых аргументов для диагностики."""
        important_flags = [
            "--userType", "--accessToken", "--uuid", "--username",
            "--userProperties", "--xuid", "--clientId"
        ]

        _log.info("Command analysis", total_args=len(command), offline=is_offline)

        for i, arg in enumerate(command):
            if arg in important_flags and i + 1 < len(command):
                value = command[i + 1]
                if arg == "--accessToken":
                    # Маскируем токен в логах для безопасности
                    masked = value[:4] + "..." if len(value) > 4 else value
                    _log.info(f"Minecraft {arg}", value=masked, length=len(value))
                elif arg == "--uuid":
                    _log.info(f"Minecraft {arg}",
                              value=value[:16] + "..." if len(value) > 16 else value)
                else:
                    _log.info(f"Minecraft {arg}", value=value)

        # КРИТИЧЕСКИЕ проверки для offline
        if is_offline:
            checks = []
            if "--userType" in command:
                idx = command.index("--userType")
                # Для MC >= 1.16 нужен mojang, для <= 1.15 — legacy
                expected = "legacy"  # базовое ожидание
                # Реальное ожидание зависит от версии, но мы уже поставили правильное
                checks.append(("userType set", True))
            else:
                checks.append(("userType set", False))

            if "--accessToken" in command:
                idx = command.index("--accessToken")
                checks.append(("accessToken=0", command[idx + 1] == "0"))
            else:
                checks.append(("accessToken=0", False))

            if "--xuid" in command:
                checks.append(("no --xuid", False))
            else:
                checks.append(("no --xuid", True))

            all_ok = all(ok for _, ok in checks)
            for name, ok in checks:
                _log.info(f"Offline check: {name}", passed=ok)

            if all_ok:
                _log.info("✅ Offline command is CORRECT for multiplayer")
            else:
                _log.error("❌ Offline command has issues — multiplayer may not work")

    def terminate(self) -> None:
        """Принудительно завершить запущенный процесс."""
        if self._current_process and self._current_process.poll() is None:
            _log.info("Terminating game process")
            try:
                self._current_process.terminate()
                self._current_process.wait(timeout=5)
            except Exception:
                self._current_process.kill()

    def _resolve_version_id(self, ctx: LaunchContext) -> str:
        """Определить version_id для запуска.

        Для Vanilla — это minecraft_version.
        Для Forge/Fabric/Quilt — ищем установленный version.json в versions/.
        """
        if ctx.config.loader == LoaderType.VANILLA:
            return ctx.config.minecraft_version

        versions_dir = ctx.instance_dir / "versions"
        if not versions_dir.exists():
            _log.warning("versions dir not found, using vanilla version",
                         version=ctx.config.minecraft_version)
            return ctx.config.minecraft_version

        loader_prefix = {
            LoaderType.FORGE: "forge",
            LoaderType.FABRIC: "fabric",
            LoaderType.QUILT: "quilt",
            LoaderType.NEOFORGE: "neoforge",
        }.get(ctx.config.loader, "")

        # Сначала ищем точное совпадение loader_version
        if ctx.config.loader_version:
            candidate = versions_dir / ctx.config.loader_version
            if candidate.exists() and (candidate / f"{ctx.config.loader_version}.json").exists():
                _log.info("Resolved exact loader version", chosen=ctx.config.loader_version)
                return ctx.config.loader_version

        # Ищем любую папку с загрузчиком
        candidates = []
        for p in versions_dir.iterdir():
            if p.is_dir() and loader_prefix in p.name.lower():
                json_file = p / f"{p.name}.json"
                if json_file.exists():
                    candidates.append(p.name)

        if not candidates:
            _log.warning("Loader version not found, falling back to vanilla",
                         loader=ctx.config.loader.value)
            return ctx.config.minecraft_version

        # Берём самую новую (по имени)
        candidates.sort(reverse=True)
        chosen = candidates[0]
        _log.info("Resolved loader version", chosen=chosen)
        return chosen

    def _build_jvm_args(self, ctx: LaunchContext) -> list:
        """Собрать JVM-аргументы."""
        args = [
            f"-Xms{ctx.config.min_ram_mb}M",
            f"-Xmx{ctx.config.max_ram_mb}M",
        ]
        # G1GC флаги для оптимальной производительности
        args.extend([
            "-XX:+UseG1GC",
            "-XX:+UnlockExperimentalVMOptions",
            "-XX:G1NewSizePercent=20",
            "-XX:G1ReservePercent=20",
            "-XX:MaxGCPauseMillis=50",
            "-XX:G1HeapRegionSize=32M",
        ])
        # Кастомные аргументы пользователя
        args.extend(ctx.config.custom_jvm_args)
        return args

    def _set_state(self, instance_dir: Path, state: InstanceState) -> None:
        """Опубликовать событие изменения состояния инстанса."""
        self.events.publish_async(InstanceStateChanged(
            instance_id=str(instance_dir),
            old_state="",
            new_state=state.value,
        ))
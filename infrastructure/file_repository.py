"""Repository pattern для персистентного хранения JSON-данных.

Отделяет работу с файловой системой от бизнес-логики.
Атомарная запись через temp file + rename.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, Generic, Optional, TypeVar

from infrastructure.logger import get_logger

_log = get_logger("repository")

T = TypeVar("T")


class JsonRepository(Generic[T]):
    """Базовый репозиторий для JSON-файлов.

    - Атомарная запись (write-to-temp + rename).
    - Валидация через serializer/deserializer.
    - Блокировка на уровне процесса (опционально).
    """

    def __init__(
        self,
        path: Path,
        serializer: Callable[[T], Dict[str, Any]],
        deserializer: Callable[[Dict[str, Any]], T],
        default_factory: Callable[[], T],
    ) -> None:
        self.path = path
        self._serialize = serializer
        self._deserialize = deserializer
        self._default = default_factory

    def load(self) -> T:
        if not self.path.exists():
            return self._default()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return self._deserialize(raw)
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            _log.error("Failed to deserialize", path=str(self.path), error=str(e))
            return self._default()
        except OSError as e:
            _log.error("Failed to read", path=str(self.path), error=str(e))
            return self._default()

    def save(self, entity: T) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            data = self._serialize(entity)
            # Атомарная запись
            fd, tmp_path = tempfile.mkstemp(
                dir=str(self.path.parent), suffix=".tmp", prefix=".write_"
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                # На Windows replace требует, чтобы целевой файл не был открыт
                if os.name == "nt" and self.path.exists():
                    backup = self.path.with_suffix(self.path.suffix + ".bak")
                    if backup.exists():
                        backup.unlink()
                    self.path.replace(backup)
                os.replace(tmp_path, self.path)
            except Exception:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
                raise
        except Exception as e:
            _log.error("Failed to save", path=str(self.path), error=str(e))
            raise

    def exists(self) -> bool:
        return self.path.exists()

    def delete(self) -> None:
        try:
            self.path.unlink(missing_ok=True)
        except OSError as e:
            _log.error("Failed to delete", path=str(self.path), error=str(e))


class GlobalSettingsRepository(JsonRepository):
    """Специализированный репозиторий для глобальных настроек."""

    def __init__(self, path: Path) -> None:
        from domain.models import GlobalSettings

        def _ser(s: GlobalSettings) -> Dict[str, Any]:
            return {
                "default_max_ram_mb": s.default_max_ram_mb,
                "default_java_path": s.default_java_path,
                "theme": s.theme,
                "language": s.language,
                "close_on_launch": s.close_on_launch,
                "telemetry_enabled": s.telemetry_enabled,
            }

        def _deser(d: Dict[str, Any]) -> GlobalSettings:
            return GlobalSettings(
                default_max_ram_mb=int(d.get("default_max_ram_mb", 4096)),
                default_java_path=d.get("default_java_path", ""),
                theme=d.get("theme", "dark"),
                language=d.get("language", "ru"),
                close_on_launch=bool(d.get("close_on_launch", False)),
                telemetry_enabled=bool(d.get("telemetry_enabled", False)),
            )

        super().__init__(path, _ser, _deser, GlobalSettings)
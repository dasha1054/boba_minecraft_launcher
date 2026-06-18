"""Поиск Java и автоматическая загрузка нужной версии с Adoptium."""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
import tarfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Callable

import requests

from infrastructure.logger import get_logger

_log = get_logger("java")


@dataclass
class JavaInstallation:
    path: str
    version: int
    full_version: str
    is_64bit: bool

    @property
    def display_name(self) -> str:
        bit = "64-bit" if self.is_64bit else "32-bit"
        return f"Java {self.version} ({bit}) — {self.path}"


class JavaService:
    """Находит Java и автоматически скачивает нужную версию."""

    # Для какой версии MC какая Java нужна
    JAVA_FOR_MC = {
        (1, 0): 8, (1, 1): 8, (1, 2): 8, (1, 3): 8, (1, 4): 8,
        (1, 5): 8, (1, 6): 8, (1, 7): 8, (1, 8): 8, (1, 9): 8,
        (1, 10): 8, (1, 11): 8, (1, 12): 8, (1, 13): 8, (1, 14): 8,
        (1, 15): 8, (1, 16): 8,
        (1, 17): 16,
        (1, 18): 17, (1, 19): 17, (1, 20): 17,
        (1, 21): 21,
    }

    # Adoptium API
    ADOPTIUM_API = "https://api.adoptium.net/v3"

    def __init__(self, cache_dir: Path) -> None:
        self.java_cache_dir = cache_dir / "java"
        self.java_cache_dir.mkdir(parents=True, exist_ok=True)
        self._cache: Optional[List[JavaInstallation]] = None

    def required_java_for(self, mc_version: str) -> int:
        m = re.match(r"(\d+)\.(\d+)", mc_version)
        if not m:
            return 17
        major, minor = int(m.group(1)), int(m.group(2))
        return self.JAVA_FOR_MC.get((major, minor), 17)

    def _detect_arch(self) -> str:
        """Определить архитектуру для Adoptium API."""
        m = platform.machine().lower()
        if m in ("amd64", "x86_64"):
            return "x64"
        if m in ("arm64", "aarch64"):
            return "aarch64"
        if m in ("x86", "i386", "i686"):
            return "x32"
        # Fallback для Windows
        if os.name == "nt" and "PROGRAMFILES(X86)" in os.environ:
            return "x64"
        return "x64"

    def _detect_os(self) -> str:
        """Определить ОС для Adoptium API."""
        s = platform.system()
        if s == "Windows":
            return "windows"
        if s == "Darwin":
            return "mac"
        return "linux"

    def find_all_java(self) -> List[JavaInstallation]:
        if self._cache is not None:
            return self._cache

        found: List[JavaInstallation] = []
        seen_paths = set()

        def _add(path: str) -> None:
            p = str(Path(path).resolve())
            if p in seen_paths:
                return
            seen_paths.add(p)
            inst = self._probe_java(p)
            if inst:
                found.append(inst)

        # 1. Java из PATH
        for name in ("java", "java.exe", "javaw", "javaw.exe"):
            p = shutil.which(name)
            if p:
                _add(p)

        # 2. Стандартные пути Windows
        if os.name == "nt":
            search_dirs = [
                Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Java",
                Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Java",
                Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Eclipse Adoptium",
                Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "AdoptOpenJDK",
                Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Zulu",
                Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "BellSoft",
                Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "AdoptOpenJDK",
                Path(os.environ.get("USERPROFILE", "")) / ".jdks",
            ]
            for base in search_dirs:
                if not base.exists():
                    continue
                try:
                    for jd in base.iterdir():
                        if not jd.is_dir():
                            continue
                        candidate = jd / "bin" / "java.exe"
                        if candidate.exists():
                            _add(str(candidate))
                except Exception:
                    pass

        # 3. Наш кэш автозагруженных JDK
        if self.java_cache_dir.exists():
            for jd in self.java_cache_dir.iterdir():
                if jd.is_dir():
                    candidate = jd / "bin" / "java.exe" if os.name == "nt" else jd / "bin" / "java"
                    if candidate.exists():
                        _add(str(candidate))

        # 4. macOS / Linux
        for base in [Path("/Library/Java/JavaVirtualMachines"),
                     Path("/usr/lib/jvm"), Path("/usr/java")]:
            if not base.exists():
                continue
            try:
                for jd in base.iterdir():
                    if platform.system() == "Darwin":
                        candidate = jd / "Contents" / "Home" / "bin" / "java"
                    else:
                        candidate = jd / "bin" / "java"
                    if candidate.exists():
                        _add(str(candidate))
            except Exception:
                pass

        found.sort(key=lambda j: (j.version, j.is_64bit), reverse=True)
        self._cache = found
        _log.info("Found Java installations", count=len(found),
                  versions=[j.version for j in found])
        return found

    def find_java_for(self, mc_version: str, preferred_path: str = "") -> Optional[str]:
        """Найти подходящую Java. Возвращает путь или None."""
        required = self.required_java_for(mc_version)

        # Если пользователь указал путь — проверяем его
        if preferred_path and Path(preferred_path).exists():
            inst = self._probe_java(preferred_path)
            if inst and inst.version == required:
                return preferred_path

        all_java = self.find_all_java()

        # 1. Точное совпадение версии (64-bit приоритет)
        for j in all_java:
            if j.version == required and j.is_64bit:
                _log.info("Found exact Java match", version=required, path=j.path)
                return j.path

        # 2. Точное совпадение (любая разрядность)
        for j in all_java:
            if j.version == required:
                return j.path

        # 3. Для MC <= 1.16 НЕ используем Java выше 16 (Forge не запустится)
        if required <= 8:
            _log.warning("Required Java 8 not found, will offer download")
            return None

        # 4. Для новых MC можно использовать более новую Java
        for j in all_java:
            if j.version >= required and j.is_64bit:
                return j.path

        return None

    def auto_download_java(self, version: int,
                           progress: Optional[Callable[[str, int], None]] = None) -> Optional[str]:
        """Автоматически скачать JDK нужной версии с Adoptium."""
        if progress:
            progress(f"Скачивание Java {version}...", 10)

        arch = self._detect_arch()
        os_name = self._detect_os()
        # Для Forge 1.12.2 нужен JDK (не JRE)
        image_type = "jdk"

        try:
            # ИСПРАВЛЕНО: правильный URL Adoptium API
            url = (f"{self.ADOPTIUM_API}/assets/latest/{version}/hotspot"
                   f"?architecture={arch}&image_type={image_type}"
                   f"&os={os_name}&vendor=eclipse")

            _log.info("Requesting Adoptium API", url=url)

            if progress:
                progress(f"Получение ссылки на Java {version}...", 20)

            resp = requests.get(url, timeout=30)

            # Подробная диагностика
            if resp.status_code != 200:
                _log.error("Adoptium API failed",
                           status=resp.status_code,
                           body=resp.text[:200])
                raise RuntimeError(
                    f"Adoptium API вернул статус {resp.status_code}. "
                    f"Возможно Java {version} недоступна для {os_name}/{arch}"
                )

            data = resp.json()
            _log.info("Adoptium response", type=type(data).__name__,
                      length=len(data) if isinstance(data, list) else "N/A")

            # ИСПРАВЛЕНО: API возвращает МАССИВ, а не объект
            if not data or not isinstance(data, list):
                raise RuntimeError(
                    f"Adoptium не вернул данные для Java {version}. "
                    f"Архитектура: {arch}, ОС: {os_name}"
                )

            # Берём первый элемент массива
            asset = data[0]
            binary = asset.get("binary", {})

            # Приоритет: package (ZIP) > installer (MSI/EXE)
            pkg = binary.get("package") or binary.get("installer")
            if not pkg:
                raise RuntimeError("В ответе Adoptium нет пакета для скачивания")

            download_url = pkg["link"]
            file_name = pkg.get("name", f"java-{version}.zip")
            file_size = pkg.get("size", 0)

            _log.info("Downloading Java", version=version,
                      url=download_url, size=file_size)

            if progress:
                size_mb = file_size // 1024 // 1024 if file_size else 0
                progress(f"Загрузка Java {version} ({size_mb} MB)...", 30)

            dl_resp = requests.get(download_url, stream=True, timeout=120)
            dl_resp.raise_for_status()

            ext = ".zip" if file_name.endswith(".zip") else (".tar.gz" if file_name.endswith(".tar.gz") else ".zip")
            temp_file = self.java_cache_dir / f"java-{version}{ext}"

            downloaded = 0
            with open(temp_file, "wb") as f:
                for chunk in dl_resp.iter_content(chunk_size=512 * 1024):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if progress and file_size > 0:
                            pct = 30 + int(50 * downloaded / file_size)
                            progress(f"Загрузка Java {version}...", min(pct, 80))

            if progress:
                progress(f"Распаковка Java {version}...", 85)

            # Распаковываем
            target_dir = self.java_cache_dir / f"jdk-{version}"
            if target_dir.exists():
                shutil.rmtree(target_dir)
            target_dir.mkdir()

            _log.info("Extracting Java", src=str(temp_file), dst=str(target_dir))

            try:
                if ext == ".zip" or file_name.endswith(".zip"):
                    with zipfile.ZipFile(temp_file) as zf:
                        zf.extractall(target_dir)
                elif ext == ".tar.gz" or file_name.endswith(".tar.gz"):
                    with tarfile.open(temp_file) as tf:
                        tf.extractall(target_dir)
                elif file_name.endswith(".msi") or file_name.endswith(".exe"):
                    # Для установщиков нужно их запускать — это сложнее
                    # Используем ZIP версию
                    raise RuntimeError(
                        "Получен установщик вместо архива. Попробуйте другой источник."
                    )
                else:
                    raise RuntimeError(f"Неизвестный тип архива: {file_name}")
            except (zipfile.BadZipFile, tarfile.TarError) as e:
                _log.error("Failed to extract Java archive", error=str(e))
                raise RuntimeError(f"Повреждён архив Java: {e}")

            temp_file.unlink(missing_ok=True)

            # Находим java.exe в распакованной папке
            java_exe = None
            exe_name = "java.exe" if os.name == "nt" else "java"
            for root, dirs, files in os.walk(target_dir):
                if exe_name in files:
                    java_exe = str(Path(root) / exe_name)
                    break

            if not java_exe:
                _log.error("java.exe not found after extraction", dir=str(target_dir))
                raise RuntimeError("Не удалось найти java.exe после распаковки")

            # Делаем исполняемым на Unix
            if os.name != "nt":
                os.chmod(java_exe, 0o755)

            _log.info("Java downloaded and extracted", path=java_exe)
            self._cache = None  # Сбрасываем кэш

            if progress:
                progress("Java установлена!", 100)

            return java_exe

        except requests.RequestException as e:
            _log.error("Network error during Java download", error=str(e))
            # Fallback: показываем пользователю ссылку
            raise RuntimeError(
                f"Не удалось скачать Java {version} из-за ошибки сети: {e}\n\n"
                f"Скачайте вручную: https://adoptium.net/temurin/releases/?version={version}\n"
                f"И укажите путь в настройках инстанса."
            )
        except RuntimeError:
            raise
        except Exception as e:
            _log.exception("Unexpected error during Java download")
            raise RuntimeError(
                f"Неожиданная ошибка при скачивании Java: {e}\n\n"
                f"Скачайте вручную: https://adoptium.net/temurin/releases/?version={version}\n"
                f"И укажите путь в настройках инстанса."
            )

    def _probe_java(self, path: str) -> Optional[JavaInstallation]:
        try:
            creation_flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            result = subprocess.run(
                [path, "-version"],
                capture_output=True, text=True, timeout=5,
                creationflags=creation_flags,
            )
            output = result.stderr or result.stdout
            m = re.search(r'version "(\d+)(?:\.(\d+))?', output)
            if not m:
                return None
            major = int(m.group(1))
            if major == 1 and m.group(2):
                major = int(m.group(2))

            full_version = m.group(0).split('"')[1] if '"' in output else str(major)
            is_64bit = "64-Bit" in output or "64-bit" in output

            return JavaInstallation(
                path=path, version=major,
                full_version=full_version, is_64bit=is_64bit
            )
        except Exception as e:
            _log.debug("Failed to probe Java", path=path, error=str(e))
            return None

    def clear_cache(self) -> None:
        self._cache = None
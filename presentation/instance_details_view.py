"""Экран деталей инстанса: обзор, моды, ресурспаки, шейдеры."""
from __future__ import annotations

import tkinter.filedialog as fd
import tkinter.messagebox as mb
import subprocess
import platform as plat
from pathlib import Path
from typing import List, Optional, Callable

import customtkinter as ctk

from domain.events import EventBus, ToastRequest
from domain.models import InstanceConfig
from infrastructure.container import Container
from presentation.design_system import DesignSystem as DS
from presentation.widgets import AnimatedButton, GlassCard


class InstanceDetailsView(ctk.CTkFrame):
    def __init__(self, parent, container: Container, instance: InstanceConfig,
                 on_back: Callable, on_open_mods: Callable[[str], None]) -> None:
        super().__init__(parent, fg_color=DS.COLORS.BG_PRIMARY, corner_radius=0)
        self.container = container
        self.events: EventBus = container.event_bus
        self.instance = instance
        self.on_back = on_back
        self.on_open_mods = on_open_mods

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        self.font_h1 = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY_DISPLAY, size=DS.TYPO.SIZE_H1, weight="bold")
        self.font_h3 = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY_DISPLAY, size=DS.TYPO.SIZE_H3, weight="bold")
        self.font_body = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_BODY)
        self.font_small = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_SMALL)

        self._cards: List[ctk.CTkFrame] = []

        self._build_header()
        self._build_tabs()
        self._build_content()

        # Начальная вкладка
        self._switch_tab("overview")

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, DS.SPACE.LG))
        header.grid_columnconfigure(1, weight=1)

        AnimatedButton(
            header, text="← Назад",
            variant="secondary",
            command=self.on_back
        ).grid(row=0, column=0, sticky="w")

        # Название инстанса
        title_frame = ctk.CTkFrame(header, fg_color="transparent")
        title_frame.grid(row=0, column=1, sticky="w", padx=DS.SPACE.LG)

        ctk.CTkLabel(
            title_frame, text=self.instance.name,
            font=self.font_h1, text_color=DS.COLORS.TEXT_PRIMARY
        ).pack(anchor="w")

        version_text = self.instance.version_display
        ctk.CTkLabel(
            title_frame, text=version_text,
            font=self.font_small, text_color=DS.COLORS.ACCENT_PRIMARY
        ).pack(anchor="w")

        # Кнопка Play справа
        AnimatedButton(
            header, text="▶ Играть", icon="",
            variant="primary", size="lg",
            command=self._play_instance
        ).grid(row=0, column=2, sticky="e")

    def _build_tabs(self) -> None:
        tabs_frame = ctk.CTkFrame(self, fg_color=DS.COLORS.BG_SECONDARY, corner_radius=DS.RADIUS.MD)
        tabs_frame.grid(row=1, column=0, sticky="ew", pady=(0, DS.SPACE.MD))

        self.tab_buttons = {}
        tabs = [
            ("overview", "📋 Обзор"),
            ("mods", "🧩 Моды"),
            ("resourcepacks", "🎨 Ресурспаки"),
            ("shaders", "✨ Шейдеры"),
            ("settings", "⚙️ Настройки"),
        ]

        for i, (key, label) in enumerate(tabs):
            btn = ctk.CTkButton(
                tabs_frame, text=label,
                height=40, width=140,
                corner_radius=DS.RADIUS.SM,
                font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_BODY, weight="bold"),
                command=lambda k=key: self._switch_tab(k)
            )
            btn.grid(row=0, column=i, padx=DS.SPACE.XS, pady=DS.SPACE.XS)
            self.tab_buttons[key] = btn

    def _build_content(self) -> None:
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        self.scroll.grid(row=2, column=0, sticky="nsew")
        self.scroll.grid_columnconfigure(0, weight=1)

    def _switch_tab(self, tab_key: str) -> None:
        # Обновляем стили
        for key, btn in self.tab_buttons.items():
            if key == tab_key:
                btn.configure(
                    fg_color=DS.COLORS.ACCENT_PRIMARY,
                    hover_color=DS.COLORS.ACCENT_HOVER,
                    text_color=DS.COLORS.TEXT_ON_ACCENT
                )
            else:
                btn.configure(
                    fg_color=DS.COLORS.BG_TERTIARY,
                    hover_color=DS.COLORS.BG_HOVER,
                    text_color=DS.COLORS.TEXT_SECONDARY
                )

        # Очищаем
        for card in self._cards:
            card.destroy()
        self._cards.clear()

        if tab_key == "overview":
            self._build_overview()
        elif tab_key == "mods":
            self._build_items_list("mods", "🧩", "mods")
        elif tab_key == "resourcepacks":
            self._build_items_list("resourcepacks", "🎨", "resourcepack")
        elif tab_key == "shaders":
            self._build_items_list("shaderpacks", "✨", "shader")
        elif tab_key == "settings":
            self._build_settings()

    def _build_overview(self) -> None:
        card = ctk.CTkFrame(
            self.scroll, fg_color=DS.COLORS.BG_TERTIARY,
            corner_radius=DS.RADIUS.LG
        )
        card.grid(row=0, column=0, sticky="ew", pady=DS.SPACE.SM)
        card.grid_columnconfigure(1, weight=1)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=DS.SPACE.XL, pady=DS.SPACE.XL)

        # Заголовок
        ctk.CTkLabel(
            inner, text="Информация об инстансе",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=20, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, DS.SPACE.LG))

        # Информация
        info_items = [
            ("Название", self.instance.name),
            ("Версия Minecraft", self.instance.minecraft_version),
            ("Загрузчик", self.instance.loader.value.capitalize()),
            ("Версия загрузчика", self.instance.loader_version or "—"),
            ("Память", f"{self.instance.min_ram_mb}M - {self.instance.max_ram_mb}M"),
            ("Разрешение", f"{self.instance.resolution[0]}×{self.instance.resolution[1]}"),
            ("Java путь", self.instance.java_path or "Авто (из PATH)"),
        ]

        for label, value in info_items:
            row = ctk.CTkFrame(inner, fg_color="transparent")
            row.pack(fill="x", pady=DS.SPACE.XS)

            ctk.CTkLabel(
                row, text=label + ":",
                font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=14),
                text_color=DS.COLORS.TEXT_SECONDARY,
                width=200, anchor="w"
            ).pack(side="left")

            ctk.CTkLabel(
                row, text=value,
                font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=14, weight="bold"),
                text_color=DS.COLORS.TEXT_PRIMARY,
                anchor="w"
            ).pack(side="left")

        self._cards.append(card)

        # Статистика установленных
        inst_dir = self.container.config.instances_dir() / self.instance.name
        mods_dir = inst_dir / "mods"
        rp_dir = inst_dir / "resourcepacks"
        shaders_dir = inst_dir / "shaderpacks"

        mods_count = len(list(mods_dir.glob("*.jar"))) if mods_dir.exists() else 0
        rp_count = len(list(rp_dir.iterdir())) if rp_dir.exists() else 0
        shaders_count = len(list(shaders_dir.iterdir())) if shaders_dir.exists() else 0

        stats_card = ctk.CTkFrame(
            self.scroll, fg_color=DS.COLORS.BG_TERTIARY,
            corner_radius=DS.RADIUS.LG
        )
        stats_card.grid(row=1, column=0, sticky="ew", pady=DS.SPACE.SM)

        inner = ctk.CTkFrame(stats_card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=DS.SPACE.XL, pady=DS.SPACE.XL)

        ctk.CTkLabel(
            inner, text="Установленный контент",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=20, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, DS.SPACE.LG))

        stats_grid = ctk.CTkFrame(inner, fg_color="transparent")
        stats_grid.pack(fill="x")
        for i in range(3):
            stats_grid.grid_columnconfigure(i, weight=1)

        stats = [
            ("🧩 Модов", mods_count, "mods"),
            ("🎨 Ресурспаков", rp_count, "resourcepacks"),
            ("✨ Шейдеров", shaders_count, "shaders"),
        ]

        for i, (label, count, tab_key) in enumerate(stats):
            stat_card = ctk.CTkFrame(
                stats_grid, fg_color=DS.COLORS.BG_ELEVATED,
                corner_radius=DS.RADIUS.MD, height=100
            )
            stat_card.grid(row=0, column=i, sticky="ew", padx=DS.SPACE.XS)
            stat_card.grid_propagate(False)

            ctk.CTkLabel(
                stat_card, text=label,
                font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=13),
                text_color=DS.COLORS.TEXT_SECONDARY
            ).pack(pady=(DS.SPACE.MD, DS.SPACE.XS))

            ctk.CTkLabel(
                stat_card, text=str(count),
                font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=32, weight="bold"),
                text_color=DS.COLORS.ACCENT_PRIMARY
            ).pack()

            AnimatedButton(
                stat_card, text="Просмотреть",
                variant="secondary", size="sm",
                command=lambda k=tab_key: self._switch_tab(k)
            ).pack(pady=DS.SPACE.MD)

        self._cards.append(stats_card)

    def _build_items_list(self, dir_name: str, icon: str, content_type: str) -> None:
        """Список установленных предметов (моды/ресурспаки/шейдеры)."""
        inst_dir = self.container.config.instances_dir() / self.instance.name
        target_dir = inst_dir / dir_name
        target_dir.mkdir(parents=True, exist_ok=True)

        # Header с кнопкой "Скачать"
        header_card = ctk.CTkFrame(
            self.scroll, fg_color=DS.COLORS.BG_TERTIARY,
            corner_radius=DS.RADIUS.LG, height=80
        )
        header_card.grid(row=0, column=0, sticky="ew", pady=(0, DS.SPACE.MD))
        header_card.grid_propagate(False)

        ctk.CTkLabel(
            header_card, text=f"{icon} Установленные",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=18, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY
        ).place(x=DS.SPACE.LG, rely=0.5, anchor="w")

        AnimatedButton(
            header_card, text=f"⬇ Скачать новый",
            variant="primary",
            command=lambda: self.on_open_mods(content_type)
        ).place(relx=1.0, x=-DS.SPACE.LG, rely=0.5, anchor="e")

        AnimatedButton(
            header_card, text="📁 Добавить файл",
            variant="secondary",
            command=lambda: self._add_local_file(target_dir, content_type)
        ).place(relx=1.0, x=-DS.SPACE.LG - 160, rely=0.5, anchor="e")

        self._cards.append(header_card)

        # Список файлов
        files = []
        if target_dir.exists():
            for f in sorted(target_dir.iterdir()):
                if f.suffix.lower() in [".jar", ".zip"]:
                    files.append(f)

        if not files:
            empty = GlassCard(self.scroll, height=120)
            empty.grid(row=1, column=0, sticky="ew", pady=DS.SPACE.MD)
            ctk.CTkLabel(
                empty, text=f"Нет установленных {dir_name}",
                font=self.font_h3, text_color=DS.COLORS.TEXT_TERTIARY,
            ).place(relx=0.5, rely=0.5, anchor="center")
            self._cards.append(empty)
            return

        for i, file_path in enumerate(files):
            card = self._make_file_card(file_path, icon, content_type, row=i+1)
            self._cards.append(card)

    def _make_file_card(self, file_path: Path, icon: str, content_type: str, row: int) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(
            self.scroll, fg_color=DS.COLORS.BG_TERTIARY,
            corner_radius=DS.RADIUS.LG, height=90,
        )
        frame.grid(row=row, column=0, sticky="ew", pady=DS.SPACE.XS)
        frame.grid_propagate(False)
        frame.bind("<Enter>", lambda e, f=frame: f.configure(fg_color=DS.COLORS.BG_HOVER))
        frame.bind("<Leave>", lambda e, f=frame: f.configure(fg_color=DS.COLORS.BG_TERTIARY))

        # Иконка
        icon_frame = ctk.CTkFrame(
            frame, width=60, height=60, corner_radius=DS.RADIUS.MD,
            fg_color=DS.COLORS.BG_ELEVATED,
        )
        icon_frame.place(x=DS.SPACE.LG, rely=0.5, anchor="w")
        ctk.CTkLabel(
            icon_frame, text=icon, font=ctk.CTkFont(size=28)
        ).place(relx=0.5, rely=0.5, anchor="center")

        # Название
        text_x = DS.SPACE.LG * 2 + 60
        ctk.CTkLabel(
            frame, text=file_path.name,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=16, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY, anchor="w",
        ).place(x=text_x, y=DS.SPACE.MD + 4)

        # Размер
        size_mb = file_path.stat().st_size / 1_048_576
        ctk.CTkLabel(
            frame, text=f"{size_mb:.2f} MB",
            font=self.font_small, text_color=DS.COLORS.TEXT_TERTIARY, anchor="w",
        ).place(x=text_x, y=DS.SPACE.MD + 30)

        # Кнопки
        AnimatedButton(
            frame, text="🗑 Удалить", width=120,
            variant="danger", size="sm",
            command=lambda p=file_path: self._delete_file(p)
        ).place(relx=1.0, x=-DS.SPACE.LG, rely=0.5, anchor="e")

        AnimatedButton(
            frame, text="📂 Открыть папку", width=130,
            variant="ghost", size="sm",
            command=lambda p=file_path.parent: self._open_folder(p)
        ).place(relx=1.0, x=-DS.SPACE.LG - 130, rely=0.5, anchor="e")

        return frame

    def _delete_file(self, path: Path) -> None:
        if not mb.askyesno("Удалить?", f"Удалить {path.name}?"):
            return
        try:
            path.unlink()
            self.events.publish_async(ToastRequest(f"Удалён: {path.name}", kind="success"))
            # Перерисовываем текущую вкладку
            current_tab = next((k for k, btn in self.tab_buttons.items()
                               if btn.cget("fg_color") == DS.COLORS.ACCENT_PRIMARY), "overview")
            self._switch_tab(current_tab)
        except Exception as e:
            self.events.publish_async(ToastRequest(f"Ошибка: {e}", kind="error"))

    def _open_folder(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)
        try:
            s = plat.system()
            if s == "Windows":
                import os
                os.startfile(str(path))
            elif s == "Darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as e:
            self.events.publish_async(ToastRequest(f"Не удалось открыть: {e}", kind="error"))

    def _add_local_file(self, target_dir: Path, content_type: str) -> None:
        paths = fd.askopenfilenames(
            title=f"Выберите {content_type}",
            filetypes=[("JAR/ZIP", "*.jar *.zip"), ("All", "*.*")]
        )
        if not paths:
            return
        try:
            import shutil
            for p in paths:
                shutil.copy(p, target_dir / Path(p).name)
            self.events.publish_async(ToastRequest(
                f"Добавлено {len(paths)} файлов", kind="success"
            ))
            current_tab = next((k for k, btn in self.tab_buttons.items()
                               if btn.cget("fg_color") == DS.COLORS.ACCENT_PRIMARY), "overview")
            self._switch_tab(current_tab)
        except Exception as e:
            self.events.publish_async(ToastRequest(f"Ошибка: {e}", kind="error"))

    def _build_settings(self) -> None:
        card = ctk.CTkFrame(
            self.scroll, fg_color=DS.COLORS.BG_TERTIARY,
            corner_radius=DS.RADIUS.LG
        )
        card.grid(row=0, column=0, sticky="ew", pady=DS.SPACE.SM)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=DS.SPACE.XL, pady=DS.SPACE.XL)

        ctk.CTkLabel(
            inner, text="Настройки инстанса",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=20, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY
        ).pack(anchor="w", pady=(0, DS.SPACE.LG))

        # Память
        ctk.CTkLabel(inner, text="Минимальная RAM (MB)", font=self.font_small,
                     text_color=DS.COLORS.TEXT_SECONDARY).pack(anchor="w")
        self.min_ram_var = ctk.StringVar(value=str(self.instance.min_ram_mb))
        ctk.CTkEntry(inner, textvariable=self.min_ram_var, height=40,
                     fg_color=DS.COLORS.BG_ELEVATED, font=self.font_body,
                     corner_radius=DS.RADIUS.SM).pack(fill="x", pady=(DS.SPACE.XS, DS.SPACE.MD))

        ctk.CTkLabel(inner, text="Максимальная RAM (MB)", font=self.font_small,
                     text_color=DS.COLORS.TEXT_SECONDARY).pack(anchor="w")
        self.max_ram_var = ctk.StringVar(value=str(self.instance.max_ram_mb))
        ctk.CTkEntry(inner, textvariable=self.max_ram_var, height=40,
                     fg_color=DS.COLORS.BG_ELEVATED, font=self.font_body,
                     corner_radius=DS.RADIUS.SM).pack(fill="x", pady=(DS.SPACE.XS, DS.SPACE.MD))

        # Java path
        ctk.CTkLabel(inner, text="Путь к Java (пусто = авто)", font=self.font_small,
                     text_color=DS.COLORS.TEXT_SECONDARY).pack(anchor="w")
        self.java_var = ctk.StringVar(value=self.instance.java_path)
        ctk.CTkEntry(inner, textvariable=self.java_var, height=40,
                     fg_color=DS.COLORS.BG_ELEVATED, font=self.font_body,
                     corner_radius=DS.RADIUS.SM).pack(fill="x", pady=(DS.SPACE.XS, DS.SPACE.LG))

        AnimatedButton(
            inner, text="💾 Сохранить",
            variant="primary",
            command=self._save_settings
        ).pack(anchor="e")

        self._cards.append(card)

    def _save_settings(self) -> None:
        try:
            self.instance.min_ram_mb = int(self.min_ram_var.get())
            self.instance.max_ram_mb = int(self.max_ram_var.get())
            self.instance.java_path = self.java_var.get().strip()
            if self.instance.min_ram_mb > self.instance.max_ram_mb:
                raise ValueError("Мин. RAM > макс. RAM")
            self.container.instance_service.update_instance(self.instance)
            self.events.publish_async(ToastRequest("Настройки сохранены", kind="success"))
        except ValueError as e:
            self.events.publish_async(ToastRequest(f"Ошибка: {e}", kind="error"))

    def _play_instance(self) -> None:
        # Генерируем событие для MainWindow, который запустит игру
        self.event_generate("<<PlayInstance>>")
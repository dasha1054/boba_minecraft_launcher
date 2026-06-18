"""Браузер модов, ресурспаков и шейдеров Modrinth."""
from __future__ import annotations

import io
import threading
from pathlib import Path
from typing import List, Optional, Dict

import customtkinter as ctk
from PIL import Image

from domain.events import EventBus, ToastRequest
from domain.models import InstanceConfig
from infrastructure.container import Container
from presentation.design_system import DesignSystem as DS
from presentation.widgets import AnimatedButton, GlassCard
from services.modrinth_service import ModrinthMod


class ModBrowserView(ctk.CTkFrame):
    def __init__(self, parent, container: Container, initial_type: str = "mods") -> None:
        super().__init__(parent, fg_color=DS.COLORS.BG_PRIMARY, corner_radius=0)
        self.container = container
        self.modrinth = container.modrinth_service
        self.events: EventBus = container.event_bus
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)  # Растягиваем контент на весь экран

        self.font_h1 = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY_DISPLAY, size=DS.TYPO.SIZE_H1, weight="bold")
        self.font_h3 = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY_DISPLAY, size=DS.TYPO.SIZE_H3, weight="bold")
        self.font_body = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_BODY)
        self.font_small = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_SMALL)
        self.font_tiny = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_TINY)

        self._current_instance: Optional[InstanceConfig] = None
        self._cards: List[ctk.CTkFrame] = []
        self._icon_cache: Dict[str, ctk.CTkImage] = {}

        self._content_type = initial_type

        self._build_header()
        self._build_tabs()
        self._build_filters()
        self._build_content()

        self.after(50, self._load_instances)
        self.after(100, lambda: self._switch_tab(self._content_type))

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, DS.SPACE.MD))
        header.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            header, text="🧩 Контент",
            font=self.font_h1, text_color=DS.COLORS.TEXT_PRIMARY,
        ).grid(row=0, column=0, sticky="w")

        self.search_var = ctk.StringVar()
        self.search_entry = ctk.CTkEntry(
            header, textvariable=self.search_var,
            placeholder_text="🔍  Поиск...",
            height=DS.INPUT_HEIGHT,
            fg_color=DS.COLORS.BG_TERTIARY, border_color=DS.COLORS.BORDER_SUBTLE,
            text_color=DS.COLORS.TEXT_PRIMARY, font=self.font_body,
            corner_radius=DS.RADIUS.MD,
        )
        self.search_entry.grid(row=0, column=1, sticky="ew", padx=DS.SPACE.LG)
        self.search_entry.bind("<Return>", lambda e: self._do_search())

        self.instance_var = ctk.StringVar(value="Выберите инстанс")
        self.instance_menu = ctk.CTkOptionMenu(
            header, variable=self.instance_var, values=["Загрузка..."],
            height=DS.INPUT_HEIGHT, width=200,
            fg_color=DS.COLORS.BG_TERTIARY, button_color=DS.COLORS.ACCENT_PRIMARY,
            button_hover_color=DS.COLORS.ACCENT_HOVER,
            corner_radius=DS.RADIUS.MD,
            command=self._on_instance_change,
        )
        self.instance_menu.grid(row=0, column=2, padx=(0, DS.SPACE.SM))

        AnimatedButton(header, text="Найти", command=self._do_search, variant="primary").grid(row=0, column=3)

    def _build_tabs(self) -> None:
        tabs_frame = ctk.CTkFrame(self, fg_color=DS.COLORS.BG_SECONDARY, corner_radius=DS.RADIUS.MD)
        tabs_frame.grid(row=1, column=0, sticky="ew", pady=(0, DS.SPACE.MD))

        self.tab_buttons = {}
        tabs = [
            ("mods", "🧩 Моды"),
            ("resourcepacks", "🎨 Ресурспаки"),
            ("shaders", "✨ Шейдеры"),
            ("installed", "📦 Установленные"),
        ]

        for i, (key, label) in enumerate(tabs):
            btn = ctk.CTkButton(
                tabs_frame, text=label,
                height=40, width=160,
                corner_radius=DS.RADIUS.SM,
                font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_BODY, weight="bold"),
                command=lambda k=key: self._switch_tab(k)
            )
            btn.grid(row=0, column=i, padx=DS.SPACE.XS, pady=DS.SPACE.XS, sticky="ew")
            tabs_frame.grid_columnconfigure(i, weight=1)
            self.tab_buttons[key] = btn

        self._update_tab_styles()

    def _build_filters(self) -> None:
        self.filters_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.filters_frame.grid(row=2, column=0, sticky="ew", pady=(0, DS.SPACE.SM))

        ctk.CTkLabel(self.filters_frame, text="Сортировка:", font=self.font_small,
                     text_color=DS.COLORS.TEXT_SECONDARY).pack(side="left")
        self.sort_var = ctk.StringVar(value="Релевантность")
        ctk.CTkOptionMenu(
            self.filters_frame, variable=self.sort_var,
            values=["Релевантность", "Скачивания", "Обновления", "Новые"],
            height=34, width=160,
            fg_color=DS.COLORS.BG_TERTIARY, button_color=DS.COLORS.ACCENT_PRIMARY,
            button_hover_color=DS.COLORS.ACCENT_HOVER,
            corner_radius=DS.RADIUS.SM, font=self.font_small,
        ).pack(side="left", padx=DS.SPACE.SM)

    def _build_content(self) -> None:
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        self.scroll.grid(row=3, column=0, sticky="nsew")
        self.scroll.grid_columnconfigure(0, weight=1)

    def _switch_tab(self, tab_key: str) -> None:
        self._content_type = tab_key
        self._update_tab_styles()

        # Скрываем фильтры для "Установленные"
        if tab_key == "installed":
            self.filters_frame.grid_remove()
        else:
            self.filters_frame.grid()

        for card in self._cards:
            card.destroy()
        self._cards.clear()

        if tab_key == "installed":
            self._show_installed_mods()
        else:
            # Обновляем placeholder
            placeholders = {
                "mods": "🔍  Поиск модов (например: Sodium, JEI...)",
                "resourcepacks": "🔍  Поиск ресурспаков...",
                "shaders": "🔍  Поиск шейдеров...",
            }
            self.search_entry.configure(placeholder_text=placeholders.get(tab_key, "🔍  Поиск..."))

            if self._current_instance:
                self._do_search()

    def _update_tab_styles(self) -> None:
        for key, btn in self.tab_buttons.items():
            if key == self._content_type:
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

    def _show_installed_mods(self) -> None:
        if not self._current_instance:
            empty = GlassCard(self.scroll, height=120)
            empty.grid(row=0, column=0, sticky="ew", pady=DS.SPACE.XL)
            ctk.CTkLabel(
                empty, text="Выберите инстанс для просмотра установленных модов",
                font=self.font_h3, text_color=DS.COLORS.TEXT_TERTIARY,
            ).place(relx=0.5, rely=0.5, anchor="center")
            self._cards.append(empty)
            return

        inst_dir = self.container.config.instances_dir() / self._current_instance.name
        mods_dir = inst_dir / "mods"
        resourcepacks_dir = inst_dir / "resourcepacks"
        shaderpacks_dir = inst_dir / "shaderpacks"

        items = []

        if mods_dir.exists():
            for jar in sorted(mods_dir.glob("*.jar")):
                items.append(("mod", jar.name, jar))
        if resourcepacks_dir.exists():
            for pack in sorted(resourcepacks_dir.iterdir()):
                if pack.suffix.lower() in [".zip", ".jar"]:
                    items.append(("resourcepack", pack.name, pack))
        if shaderpacks_dir.exists():
            for shader in sorted(shaderpacks_dir.iterdir()):
                if shader.suffix.lower() in [".zip", ".jar"]:
                    items.append(("shader", shader.name, shader))

        if not items:
            empty = GlassCard(self.scroll, height=120)
            empty.grid(row=0, column=0, sticky="ew", pady=DS.SPACE.XL)
            ctk.CTkLabel(
                empty, text="Нет установленных модов/ресурспаков/шейдеров",
                font=self.font_h3, text_color=DS.COLORS.TEXT_TERTIARY,
            ).place(relx=0.5, rely=0.5, anchor="center")
            self._cards.append(empty)
            return

        for i, (item_type, name, path) in enumerate(items):
            card = self._make_installed_item_card(item_type, name, path)
            card.grid(row=i, column=0, sticky="ew", pady=DS.SPACE.SM)
            self._cards.append(card)

    def _make_installed_item_card(self, item_type: str, name: str, path: Path) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(
            self.scroll, fg_color=DS.COLORS.BG_TERTIARY,
            corner_radius=DS.RADIUS.LG, height=80,
        )
        frame.grid_propagate(False)
        frame.bind("<Enter>", lambda e, f=frame: f.configure(fg_color=DS.COLORS.BG_HOVER))
        frame.bind("<Leave>", lambda e, f=frame: f.configure(fg_color=DS.COLORS.BG_TERTIARY))

        icon_frame = ctk.CTkFrame(
            frame, width=60, height=60, corner_radius=DS.RADIUS.MD,
            fg_color=DS.COLORS.BG_ELEVATED,
        )
        icon_frame.place(x=DS.SPACE.LG, rely=0.5, anchor="w")

        icon_text = {"mod": "🧩", "resourcepack": "🎨", "shader": "✨"}.get(item_type, "📦")
        ctk.CTkLabel(icon_frame, text=icon_text, font=ctk.CTkFont(size=28)).place(relx=0.5, rely=0.5, anchor="center")

        text_x = DS.SPACE.LG * 2 + 60
        ctk.CTkLabel(
            frame, text=name,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=16, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY, anchor="w",
        ).place(x=text_x, y=DS.SPACE.MD)

        size_mb = path.stat().st_size / 1_048_576
        ctk.CTkLabel(
            frame, text=f"{size_mb:.1f} MB",
            font=self.font_tiny, text_color=DS.COLORS.TEXT_TERTIARY, anchor="w",
        ).place(x=text_x, y=DS.SPACE.MD + 26)

        AnimatedButton(
            frame, text="🗑 Удалить", width=120,
            variant="danger", size="sm",
            command=lambda p=path: self._delete_installed_item(p),
        ).place(relx=1.0, x=-DS.SPACE.LG, rely=0.5, anchor="e")

        return frame

    def _delete_installed_item(self, path: Path) -> None:
        import tkinter.messagebox as mb
        if not mb.askyesno("Удалить?", f"Удалить {path.name}?"):
            return
        try:
            path.unlink()
            self.events.publish_async(ToastRequest(f"Удалён: {path.name}", kind="success"))
            self._show_installed_mods()
        except Exception as e:
            self.events.publish_async(ToastRequest(f"Ошибка: {e}", kind="error"))

    def _load_instances(self) -> None:
        instances = self.container.instance_service.list_instances()
        names = [i.name for i in instances]
        if not names:
            self.instance_menu.configure(values=["Нет инстансов"])
            return
        self.instance_menu.configure(values=names)
        selected = self.container.instance_service.get_selected()
        if selected and selected in names:
            self.instance_var.set(selected)
            self._on_instance_change(selected)

    def _on_instance_change(self, name: str) -> None:
        cfg = self.container.instance_service.get_instance(name)
        self._current_instance = cfg
        if cfg and self._content_type == "installed":
            self._show_installed_mods()

    def _do_search(self) -> None:
        query = self.search_var.get().strip()
        if not self._current_instance:
            self.events.publish_async(ToastRequest("Сначала выберите инстанс", kind="warning"))
            return

        sort_map = {
            "Релевантность": "relevance",
            "Скачивания": "downloads",
            "Обновления": "updated",
            "Новые": "newest",
        }
        index = sort_map.get(self.sort_var.get(), "relevance")

        # Маппинг типов вкладок на project_type в Modrinth API
        project_type_map = {
            "mods": "mod",
            "resourcepacks": "resourcepack",
            "shaders": "shader",
        }
        project_type = project_type_map.get(self._content_type, "mod")

        def _worker():
            try:
                if self._content_type == "mods":
                    loader = self._current_instance.loader.value
                    game_version = self._current_instance.minecraft_version
                elif self._content_type == "resourcepacks":
                    loader = None
                    game_version = self._current_instance.minecraft_version
                elif self._content_type == "shaders":
                    loader = None
                    game_version = None
                else:
                    return

                results = self.modrinth.search(
                    query=query, limit=30, index=index,
                    game_version=game_version,
                    loader=loader,
                    project_type=project_type,  # ИСПРАВЛЕНО: передаём правильный тип
                )
                self.after(0, lambda: self._render_results(results))
            except Exception as e:
                err_msg = str(e)
                # ИСПРАВЛЕНО: захватываем err_msg через default аргумент
                self.after(0, lambda msg=err_msg: self.events.publish_async(ToastRequest(
                    f"Ошибка поиска: {msg}", kind="error"
                )))

        threading.Thread(target=_worker, daemon=True).start()

    def _render_results(self, results: List[ModrinthMod]) -> None:
        for c in self._cards:
            c.destroy()
        self._cards.clear()

        if not results:
            empty = GlassCard(self.scroll, height=120)
            empty.grid(row=0, column=0, sticky="ew", pady=DS.SPACE.XL)
            ctk.CTkLabel(
                empty, text="Ничего не найдено",
                font=self.font_h3, text_color=DS.COLORS.TEXT_TERTIARY,
            ).place(relx=0.5, rely=0.5, anchor="center")
            self._cards.append(empty)
            return

        for i, mod in enumerate(results):
            card = self._make_mod_card(mod)
            card.grid(row=i, column=0, sticky="ew", pady=DS.SPACE.SM)
            self._cards.append(card)

    def _make_mod_card(self, mod: ModrinthMod) -> ctk.CTkFrame:
        frame = ctk.CTkFrame(
            self.scroll, fg_color=DS.COLORS.BG_TERTIARY,
            corner_radius=DS.RADIUS.LG, height=130,
        )
        frame.grid_propagate(False)
        frame.bind("<Enter>", lambda e, f=frame: f.configure(fg_color=DS.COLORS.BG_HOVER))
        frame.bind("<Leave>", lambda e, f=frame: f.configure(fg_color=DS.COLORS.BG_TERTIARY))

        icon_frame = ctk.CTkFrame(
            frame, width=96, height=96, corner_radius=DS.RADIUS.MD,
            fg_color=DS.COLORS.BG_ELEVATED,
        )
        icon_frame.place(x=DS.SPACE.LG, rely=0.5, anchor="w")
        icon_frame.grid_propagate(False)

        placeholder = ctk.CTkLabel(
            icon_frame, text=mod.title[0].upper() if mod.title else "?",
            font=ctk.CTkFont(size=40, weight="bold"),
            text_color=DS.COLORS.ACCENT_PRIMARY,
        )
        placeholder.place(relx=0.5, rely=0.5, anchor="center")

        if mod.icon_url:
            self._load_mod_icon(mod.icon_url, icon_frame, placeholder)

        text_x = DS.SPACE.LG * 2 + 96
        ctk.CTkLabel(
            frame, text=mod.title,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=18, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY, anchor="w",
        ).place(x=text_x, y=DS.SPACE.LG)

        desc = mod.description[:100] + ("..." if len(mod.description) > 100 else "")
        ctk.CTkLabel(
            frame, text=desc,
            font=self.font_small, text_color=DS.COLORS.TEXT_SECONDARY,
            anchor="w", wraplength=500, justify="left",
        ).place(x=text_x, y=DS.SPACE.LG + 28)

        meta = f"⬇ {mod.downloads_display}   ❤ {mod.follows}   👤 {mod.author}"
        ctk.CTkLabel(
            frame, text=meta,
            font=self.font_tiny, text_color=DS.COLORS.TEXT_TERTIARY, anchor="w",
        ).place(x=text_x, y=DS.SPACE.LG + 60)

        install_btn = AnimatedButton(
            frame, text="⬇ Установить",
            width=140,
            variant="primary", size="sm",
            command=lambda m=mod: self._install_mod(m),
        )
        install_btn.place(relx=1.0, x=-DS.SPACE.LG, rely=0.5, anchor="e")

        return frame

    def _load_mod_icon(self, url: str, frame: ctk.CTkFrame, placeholder: ctk.CTkLabel) -> None:
        if url in self._icon_cache:
            self._apply_icon(frame, placeholder, self._icon_cache[url])
            return

        def _download():
            try:
                import requests
                resp = requests.get(url, timeout=10, stream=True)
                resp.raise_for_status()
                img_data = resp.content
                img = Image.open(io.BytesIO(img_data))
                img = img.convert("RGBA").resize((96, 96), Image.Resampling.LANCZOS)
                ctk_image = ctk.CTkImage(light_image=img, dark_image=img, size=(96, 96))
                self._icon_cache[url] = ctk_image
                self.after(0, lambda: self._apply_icon(frame, placeholder, ctk_image))
            except Exception:
                pass

        threading.Thread(target=_download, daemon=True).start()

    def _apply_icon(self, frame: ctk.CTkFrame, placeholder: ctk.CTkLabel, ctk_image: ctk.CTkImage) -> None:
        try:
            placeholder.destroy()
            icon_label = ctk.CTkLabel(frame, text="", image=ctk_image)
            icon_label.place(relx=0.5, rely=0.5, anchor="center")
        except Exception:
            pass

    def _install_mod(self, mod: ModrinthMod) -> None:
        if not self._current_instance:
            self.events.publish_async(ToastRequest("Выберите инстанс", kind="error"))
            return

        self.events.publish_async(ToastRequest(f"Установка {mod.title}...", kind="info"))

        def _worker():
            try:
                inst = self._current_instance

                if self._content_type == "mods":
                    target_dir = self.container.config.instances_dir() / inst.name / "mods"
                    loader = inst.loader
                    game_version = inst.minecraft_version
                elif self._content_type == "resourcepacks":
                    target_dir = self.container.config.instances_dir() / inst.name / "resourcepacks"
                    loader = None
                    game_version = inst.minecraft_version
                elif self._content_type == "shaders":
                    target_dir = self.container.config.instances_dir() / inst.name / "shaderpacks"
                    loader = None
                    game_version = None
                else:
                    return

                target_dir.mkdir(parents=True, exist_ok=True)

                # Для шейдеров и ресурспаков loader=None
                version = self.modrinth.get_compatible_version(
                    mod.project_id,
                    game_version if game_version else "",
                    loader
                )

                if not version or not version.primary_file:
                    self.after(0, lambda: self.events.publish_async(ToastRequest(
                        f"Нет совместимой версии", kind="error"
                    )))
                    return

                from services.download_service import DownloadTask
                downloader = self.container.download_service
                dest = target_dir / version.primary_file["filename"]

                task = DownloadTask(
                    url=version.primary_file["url"],
                    dest=dest,
                    size=version.primary_file.get("size", 0),
                    name=version.primary_file["filename"],
                )

                downloader._download_one(task, lambda d, t, task: None)

                if dest.exists() and dest.stat().st_size > 0:
                    title = mod.title
                    self.after(0, lambda t=title: self.events.publish_async(ToastRequest(
                        f"✓ Установлен: {t}", kind="success"
                    )))
                else:
                    self.after(0, lambda: self.events.publish_async(ToastRequest(
                        f"Ошибка: файл не скачался", kind="error"
                    )))
            except Exception as e:
                err_msg = str(e)
                # ИСПРАВЛЕНО: захватываем err_msg через default аргумент
                self.after(0, lambda msg=err_msg: self.events.publish_async(ToastRequest(
                    f"Ошибка установки: {msg}", kind="error"
                )))

        threading.Thread(target=_worker, daemon=True).start()
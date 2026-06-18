"""Экран инстансов."""
from __future__ import annotations

import threading
import subprocess
from typing import List, Optional, Callable

import customtkinter as ctk

from domain.events import ToastRequest, DownloadProgress
from domain.models import InstanceConfig, LoaderType
from infrastructure.container import Container
from infrastructure.config import AppConfig
from presentation.design_system import DesignSystem as DS
from presentation.widgets import AnimatedButton, GlassCard, ModernProgressBar
from services.launcher_service import LauncherService, LaunchContext


class InstancesView(ctk.CTkFrame):
    def __init__(self, parent, container: Container,
                 on_open_details: Optional[Callable[[InstanceConfig], None]] = None) -> None:
        super().__init__(parent, fg_color=DS.COLORS.BG_PRIMARY, corner_radius=0)
        self.container = container
        self.on_open_details = on_open_details
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self.grid_rowconfigure(2, weight=0)

        self.font_h1 = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY_DISPLAY, size=DS.TYPO.SIZE_H1, weight="bold")
        self.font_h3 = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY_DISPLAY, size=DS.TYPO.SIZE_H3, weight="bold")
        self.font_body = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_BODY)
        self.font_small = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_SMALL)
        self.font_tiny = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_TINY)

        self._current_process: Optional[subprocess.Popen] = None
        self._build_header()
        self._build_content()
        self._build_progress_bar()

        self.container.event_bus.subscribe(DownloadProgress, self._on_download_progress)
        self.after(50, self._refresh_async)

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent", height=64)
        header.grid(row=0, column=0, sticky="ew", pady=(0, DS.SPACE.LG))
        header.grid_propagate(False)
        header.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(header, text="📦 Инстансы", font=self.font_h1,
                     text_color=DS.COLORS.TEXT_PRIMARY).grid(row=0, column=0, sticky="w")

        self.search_var = ctk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._apply_filter())
        search = ctk.CTkEntry(
            header, textvariable=self.search_var,
            placeholder_text="🔍  Поиск...",
            height=DS.INPUT_HEIGHT,
            fg_color=DS.COLORS.BG_TERTIARY, border_color=DS.COLORS.BORDER_SUBTLE,
            text_color=DS.COLORS.TEXT_PRIMARY, font=self.font_body,
            corner_radius=DS.RADIUS.MD,
        )
        search.grid(row=0, column=1, sticky="ew", padx=DS.SPACE.LG)

        AnimatedButton(
            header, text="✨ Создать", icon="",
            command=self._show_create_dialog, variant="primary"
        ).grid(row=0, column=2)

    def _build_content(self) -> None:
        self.scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        self.scroll.grid(row=1, column=0, sticky="nsew")
        self.scroll.grid_columnconfigure(0, weight=1)
        self.cards: List[ctk.CTkFrame] = []
        self.all_instances: List[InstanceConfig] = []

    def _build_progress_bar(self) -> None:
        self.progress_frame = ctk.CTkFrame(
            self, fg_color=DS.COLORS.BG_TERTIARY,
            corner_radius=DS.RADIUS.LG, height=90
        )
        self.progress_frame.grid(row=2, column=0, sticky="ew", pady=(DS.SPACE.SM, 0))
        self.progress_frame.grid_propagate(False)
        self.progress_frame.grid_remove()

        self.progress_title = ctk.CTkLabel(
            self.progress_frame, text="⏳ Подготовка...",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=14, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY, anchor="w"
        )
        self.progress_title.pack(fill="x", padx=DS.SPACE.LG, pady=(DS.SPACE.MD, DS.SPACE.XS))

        self.progress_bar = ModernProgressBar(self.progress_frame, width=400)
        self.progress_bar.pack(fill="x", padx=DS.SPACE.LG)

        self.progress_details = ctk.CTkLabel(
            self.progress_frame, text="0%",
            font=self.font_small, text_color=DS.COLORS.TEXT_SECONDARY, anchor="w"
        )
        self.progress_details.pack(fill="x", padx=DS.SPACE.LG, pady=(DS.SPACE.XS, DS.SPACE.MD))

    def _refresh_async(self) -> None:
        def _load():
            instances = self.container.instance_service.list_instances()
            self.after(0, lambda: self._render(instances))
        threading.Thread(target=_load, daemon=True).start()

    def _render(self, instances: List[InstanceConfig]) -> None:
        for c in self.cards:
            c.destroy()
        self.cards.clear()
        self.all_instances = instances
        selected = self.container.instance_service.get_selected()

        if not instances:
            self._render_empty()
            return

        for i, inst in enumerate(instances):
            card = self._make_instance_card(inst, inst.name == selected)
            card.grid(row=i, column=0, sticky="ew", pady=DS.SPACE.SM)
            self.cards.append(card)

    def _make_instance_card(self, inst: InstanceConfig, is_selected: bool) -> ctk.CTkFrame:
        # ИСПРАВЛЕНО: убираем border_color="transparent" (Tkinter не разрешает)
        border_color = DS.COLORS.ACCENT_PRIMARY if is_selected else DS.COLORS.BORDER_SUBTLE
        border_width = 2 if is_selected else 1

        frame = ctk.CTkFrame(
            self.scroll, fg_color=DS.COLORS.BG_TERTIARY,
            corner_radius=DS.RADIUS.LG, height=100,
            border_width=border_width,
            border_color=border_color
        )
        frame.grid_propagate(False)
        frame.bind("<Enter>", lambda e, f=frame: f.configure(fg_color=DS.COLORS.BG_HOVER))
        frame.bind("<Leave>", lambda e, f=frame: f.configure(fg_color=DS.COLORS.BG_TERTIARY))

        # Иконка
        icon_frame = ctk.CTkFrame(
            frame, width=72, height=72, corner_radius=DS.RADIUS.MD,
            fg_color=DS.COLORS.BG_ELEVATED
        )
        icon_frame.place(x=DS.SPACE.LG, rely=0.5, anchor="w")
        icon_frame.grid_propagate(False)

        initial = inst.name[0].upper() if inst.name else "?"
        ctk.CTkLabel(
            icon_frame, text=initial,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=30, weight="bold"),
            text_color=DS.COLORS.ACCENT_PRIMARY
        ).place(relx=0.5, rely=0.5, anchor="center")

        # Текст
        text_x = DS.SPACE.LG * 2 + 72
        ctk.CTkLabel(
            frame, text=inst.name,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=18, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY, anchor="w"
        ).place(x=text_x, y=DS.SPACE.LG)

        # Версия
        version_text = inst.version_display
        loader_color = {
            "vanilla": DS.COLORS.TEXT_TERTIARY,
            "forge": "#F97316",
            "fabric": "#EAB308",
            "quilt": "#A855F7",
            "neoforge": "#F97316"
        }.get(inst.loader.value, DS.COLORS.TEXT_TERTIARY)

        ctk.CTkLabel(
            frame, text=version_text,
            font=self.font_small, text_color=loader_color, anchor="w"
        ).place(x=text_x, y=DS.SPACE.LG + 26)

        # Бейдж "Выбран"
        if is_selected:
            badge = ctk.CTkFrame(
                frame, fg_color=DS.COLORS.SUCCESS_BG,
                corner_radius=DS.RADIUS.SM, height=24, width=90
            )
            badge.place(x=text_x, y=DS.SPACE.LG + 52)
            ctk.CTkLabel(
                badge, text="✓ Выбран",
                font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=11, weight="bold"),
                text_color=DS.COLORS.SUCCESS
            ).place(relx=0.5, rely=0.5, anchor="center")

        # Кнопки справа
        btn_y_center = 50

        AnimatedButton(
            frame, text="▶ Играть", width=120,
            variant="primary", size="sm",
            command=lambda n=inst.name: self._play(n)
        ).place(relx=1.0, x=-DS.SPACE.LG, y=btn_y_center, anchor="e")

        AnimatedButton(
            frame, text="📋 Детали", width=110,
            variant="secondary", size="sm",
            command=lambda i=inst: self._open_details(i)
        ).place(relx=1.0, x=-DS.SPACE.LG - 130, y=btn_y_center, anchor="e")

        AnimatedButton(
            frame, text="🗑", width=40,
            variant="ghost", size="sm",
            command=lambda n=inst.name: self._delete(n)
        ).place(relx=1.0, x=-DS.SPACE.LG - 250, y=btn_y_center, anchor="e")

        return frame

    def _render_empty(self) -> None:
        empty = GlassCard(self.scroll, height=280)
        empty.grid(row=0, column=0, sticky="ew", pady=DS.SPACE.XL)
        empty.grid_propagate(False)

        ctk.CTkLabel(empty, text="📦", font=ctk.CTkFont(size=64)).place(relx=0.5, rely=0.3, anchor="center")
        ctk.CTkLabel(
            empty, text="Нет инстансов",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=22, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY
        ).place(relx=0.5, rely=0.5, anchor="center")
        ctk.CTkLabel(
            empty, text="Создайте первый инстанс, чтобы начать играть",
            font=self.font_body, text_color=DS.COLORS.TEXT_SECONDARY
        ).place(relx=0.5, rely=0.62, anchor="center")

        AnimatedButton(
            empty, text="✨ Создать инстанс",
            variant="primary",
            command=self._show_create_dialog
        ).place(relx=0.5, rely=0.8, anchor="center")

        self.cards.append(empty)

    def _open_details(self, inst: InstanceConfig) -> None:
        if self.on_open_details:
            self.on_open_details(inst)

    def _play(self, name: str) -> None:
        instance = self.container.instance_service.get_instance(name)
        if not instance:
            self.container.event_bus.publish_async(ToastRequest("Инстанс не найден", kind="error"))
            return

        account = self.container.auth_service.get_selected()
        if not account:
            self.container.event_bus.publish_async(ToastRequest("Выберите аккаунт", kind="warning"))
            return

        if not self.progress_frame.winfo_ismapped():
            self.progress_frame.grid()
        self.progress_title.configure(text=f"🚀 Запуск {name}...")
        self.progress_bar.set(0)
        self.progress_details.configure(text="0%")

        def progress_callback(stage: str, pct: int):
            self.progress_title.configure(text=stage)
            self.progress_bar.animate_to(pct / 100)
            self.progress_details.configure(text=f"{pct}%")

        def launch_worker():
            try:
                launcher = LauncherService(
                    manifest_service=self.container.manifest_service,
                    download_service=self.container.download_service,
                    classpath_builder=self.container.classpath_builder,
                    event_bus=self.container.event_bus,
                    assets_dir=AppConfig.assets_dir(),
                    libraries_dir=AppConfig.libraries_dir(),
                )

                ctx = LaunchContext(
                    instance_dir=self.container.instance_service.instance_dir(name),
                    config=instance,
                    account=account
                )

                launcher.prepare(ctx, progress_callback)
                process = launcher.launch(ctx, progress_callback)
                self._current_process = process

                self.after(0, lambda: self.container.event_bus.publish_async(
                    ToastRequest("✓ Minecraft запущен!", kind="success")
                ))

                process.wait()
                self._current_process = None
                self.after(0, self._hide_progress)

            except Exception as e:
                # ИСПРАВЛЕНО: захватываем e через default аргумент
                error_msg = str(e)
                self.after(0, lambda msg=error_msg: self.container.event_bus.publish_async(
                    ToastRequest(f"Ошибка: {msg}", kind="error")
                ))
                self.after(0, self._hide_progress)

        threading.Thread(target=launch_worker, daemon=True).start()

    def _delete(self, name: str) -> None:
        import tkinter.messagebox as mb
        if not mb.askyesno("Удалить инстанс?", f"Инстанс {name!r} будет удалён безвозвратно."):
            return
        try:
            self.container.instance_service.delete_instance(name)
            self.container.event_bus.publish_async(ToastRequest(f"Удалён: {name}", kind="success"))
            self._refresh_async()
        except Exception as e:
            self.container.event_bus.publish_async(ToastRequest(f"Ошибка: {e}", kind="error"))

    def _apply_filter(self) -> None:
        q = self.search_var.get().lower().strip()
        for card in self.cards:
            if not isinstance(card, ctk.CTkFrame):
                continue
            visible = True
            if q:
                found = False
                for child in card.winfo_children():
                    if isinstance(child, ctk.CTkLabel):
                        try:
                            if q in str(child.cget("text")).lower():
                                found = True
                                break
                        except Exception:
                            pass
                visible = found
            if visible:
                card.grid()
            else:
                card.grid_remove()

    def _on_download_progress(self, event: DownloadProgress) -> None:
        if not self.progress_frame.winfo_ismapped():
            self.progress_frame.grid()

        pct = event.downloaded / max(event.total, 1)
        self.progress_title.configure(text=f"⬇ {event.file_name}")
        self.progress_bar.animate_to(pct)
        self.progress_details.configure(text=f"{int(pct * 100)}%")

        if pct >= 0.99:
            self.after(2000, self._hide_progress)

    def _hide_progress(self) -> None:
        if self.progress_frame.winfo_ismapped():
            self.progress_frame.grid_remove()
            self.progress_bar.set(0)

    def _play(self, name: str) -> None:
        """Запуск инстанса через LauncherService."""
        instance = self.container.instance_service.get_instance(name)
        if not instance:
            self.container.event_bus.publish_async(ToastRequest("Инстанс не найден", kind="error"))
            return

        account = self.container.auth_service.get_selected()
        if not account:
            self.container.event_bus.publish_async(ToastRequest("Выберите аккаунт", kind="warning"))
            return

        if not self.progress_frame.winfo_ismapped():
            self.progress_frame.grid()
        self.progress_title.configure(text=f"🚀 Запуск {name}...")
        self.progress_bar.set(0)
        self.progress_details.configure(text="0%")

        def progress_callback(stage: str, pct: int):
            self.progress_title.configure(text=stage)
            self.progress_bar.animate_to(pct / 100)
            self.progress_details.configure(text=f"{pct}%")

        def launch_worker():
            try:
                from services.launcher_service import LaunchContext
                launcher = self.container.launcher_service

                ctx = LaunchContext(
                    instance_dir=self.container.instance_service.instance_dir(name),
                    config=instance,
                    account=account,
                )

                process = launcher.launch(ctx, progress_callback)
                self._current_process = process

                self.after(0, lambda: self.container.event_bus.publish_async(
                    ToastRequest("✓ Minecraft запущен!", kind="success")
                ))

                process.wait()
                self._current_process = None
                self.after(0, self._hide_progress)
                self.after(0, lambda: self.container.event_bus.publish_async(
                    ToastRequest("Игра завершена", kind="info")
                ))

            except Exception as e:
                err_msg = str(e)
                self.after(0, lambda msg=err_msg: self.container.event_bus.publish_async(
                    ToastRequest(f"Ошибка: {msg}", kind="error")
                ))
                self.after(0, self._hide_progress)

        threading.Thread(target=launch_worker, daemon=True).start()

    def _show_create_dialog(self) -> None:
        dialog = ctk.CTkToplevel(self)
        dialog.title("Создать инстанс")
        dialog.geometry("520x560")
        dialog.transient(self.winfo_toplevel())
        dialog.grab_set()
        dialog.configure(fg_color=DS.COLORS.BG_SECONDARY)

        ctk.CTkLabel(
            dialog, text="✨ Новый инстанс",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY_DISPLAY, size=DS.TYPO.SIZE_H2, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY
        ).pack(pady=(DS.SPACE.XL, DS.SPACE.LG))

        form = ctk.CTkFrame(dialog, fg_color="transparent")
        form.pack(fill="x", padx=DS.SPACE.XL)

        # Название
        ctk.CTkLabel(form, text="Название",
                     font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=13, weight="bold"),
                     text_color=DS.COLORS.TEXT_SECONDARY).pack(anchor="w", pady=(0, DS.SPACE.XS))
        name_var = ctk.StringVar()
        ctk.CTkEntry(form, textvariable=name_var, placeholder_text="My Modpack",
                     height=DS.INPUT_HEIGHT, fg_color=DS.COLORS.BG_TERTIARY,
                     border_color=DS.COLORS.BORDER_SUBTLE, text_color=DS.COLORS.TEXT_PRIMARY,
                     font=self.font_body, corner_radius=DS.RADIUS.MD).pack(fill="x", pady=(0, DS.SPACE.LG))

        # Версия MC
        ctk.CTkLabel(form, text="Версия Minecraft",
                     font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=13, weight="bold"),
                     text_color=DS.COLORS.TEXT_SECONDARY).pack(anchor="w", pady=(0, DS.SPACE.XS))
        version_var = ctk.StringVar(value="Загрузка...")
        version_menu = ctk.CTkOptionMenu(form, variable=version_var, values=["Загрузка..."],
                                         height=DS.INPUT_HEIGHT, fg_color=DS.COLORS.BG_TERTIARY,
                                         button_color=DS.COLORS.ACCENT_PRIMARY,
                                         button_hover_color=DS.COLORS.ACCENT_HOVER,
                                         corner_radius=DS.RADIUS.MD)
        version_menu.pack(fill="x", pady=(0, DS.SPACE.LG))

        # Загрузчик
        ctk.CTkLabel(form, text="Загрузчик",
                     font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=13, weight="bold"),
                     text_color=DS.COLORS.TEXT_SECONDARY).pack(anchor="w", pady=(0, DS.SPACE.XS))
        loader_var = ctk.StringVar(value="Vanilla")
        ctk.CTkOptionMenu(form, variable=loader_var,
                          values=["Vanilla", "Forge", "Fabric", "Quilt"],
                          height=DS.INPUT_HEIGHT, fg_color=DS.COLORS.BG_TERTIARY,
                          button_color=DS.COLORS.ACCENT_PRIMARY,
                          button_hover_color=DS.COLORS.ACCENT_HOVER,
                          corner_radius=DS.RADIUS.MD).pack(fill="x", pady=(0, DS.SPACE.LG))

        # Предупреждение о Forge
        warning_label = ctk.CTkLabel(
            form,
            text="⚠️ Установка Forge/Fabric может занять 1-3 минуты.\nНе закрывайте лаунчер!",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=12),
            text_color=DS.COLORS.WARNING, wraplength=400, justify="left"
        )
        warning_label.pack(anchor="w", pady=(0, DS.SPACE.LG))
        warning_label.pack_forget()  # Скрываем по умолчанию

        def on_loader_change(*_):
            if loader_var.get() in ("Forge", "Fabric", "Quilt"):
                warning_label.pack(anchor="w", pady=(0, DS.SPACE.LG))
            else:
                warning_label.pack_forget()
        loader_var.trace_add("write", on_loader_change)

        # Загрузка версий MC
        def _load_versions():
            try:
                versions = self.container.manifest_service.list_releases()[:50]
                if not versions:
                    versions = ["1.21.4", "1.20.4", "1.20.1", "1.12.2"]
                dialog.after(0, lambda: version_menu.configure(values=versions))
                dialog.after(0, lambda: version_var.set(versions[0]))
            except Exception:
                dialog.after(0, lambda: version_var.set("1.12.2"))
        threading.Thread(target=_load_versions, daemon=True).start()

        # Кнопки
        btns = ctk.CTkFrame(dialog, fg_color="transparent")
        btns.pack(fill="x", padx=DS.SPACE.XL, pady=(0, DS.SPACE.XL))

        AnimatedButton(btns, text="Отмена", variant="secondary",
                       command=dialog.destroy).pack(side="right", padx=(DS.SPACE.SM, 0))

        def create():
            name = name_var.get().strip()
            version = version_var.get().strip()
            loader_str = loader_var.get().strip()
            if not name or not version:
                self.container.event_bus.publish_async(ToastRequest("Заполните все поля", kind="error"))
                return
            loader_map = {"Vanilla": LoaderType.VANILLA, "Forge": LoaderType.FORGE,
                          "Fabric": LoaderType.FABRIC, "Quilt": LoaderType.QUILT}
            loader = loader_map.get(loader_str, LoaderType.VANILLA)
            dialog.destroy()

            # Показываем прогресс
            if not self.progress_frame.winfo_ismapped():
                self.progress_frame.grid()
            self.progress_title.configure(text=f"Создание {name}...")
            self.progress_bar.set(0)

            def progress_cb(stage: str, pct: int):
                self.progress_title.configure(text=stage)
                self.progress_bar.animate_to(pct / 100)
                self.progress_details.configure(text=f"{pct}%")

            def worker():
                try:
                    self.container.instance_service.create_instance(
                        name, version, loader, progress=progress_cb
                    )
                    self.after(0, lambda: self.container.event_bus.publish_async(
                        ToastRequest(f"✓ Создан: {name}", kind="success")
                    ))
                    self.after(0, self._refresh_async)
                    self.after(1500, self._hide_progress)
                except Exception as e:
                    err_msg = str(e)
                    self.after(0, lambda msg=err_msg: self.container.event_bus.publish_async(
                        ToastRequest(f"Ошибка: {msg}", kind="error")
                    ))
                    self.after(0, self._hide_progress)

            threading.Thread(target=worker, daemon=True).start()

        AnimatedButton(btns, text="Создать", variant="primary",
                       command=create).pack(side="right")
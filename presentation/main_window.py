"""Главное окно с навигацией к деталям инстанса."""
from __future__ import annotations

import customtkinter as ctk
from typing import Optional
from presentation.design_system import DesignSystem as DS
from presentation.widgets import AnimatedButton, TabButton, ToastManager
from presentation.instance_details_view import InstanceDetailsView
from presentation.instances_view import InstancesView
from presentation.mod_browser import ModBrowserView
from presentation.settings_view import SettingsView
from infrastructure.container import Container
from domain.events import ToastRequest


class MainWindow(ctk.CTk):
    def __init__(self, container: Container):
        super().__init__()
        self.container = container
        self.title("Boba Launcher")
        self.geometry("1400x900")
        self.minsize(1200, 700)
        self.configure(fg_color=DS.COLORS.BG_PRIMARY)

        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self.font_display = ctk.CTkFont(
            family=DS.TYPO.FONT_FAMILY_DISPLAY,
            size=DS.TYPO.SIZE_DISPLAY, weight="bold"
        )
        self.font_h1 = ctk.CTkFont(
            family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_H1, weight="bold"
        )
        self.font_body = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_BODY)

        self.toast_manager = ToastManager(self)
        self.container.event_bus.subscribe(ToastRequest, self._on_toast)

        self._views = {}
        self._current_view = None
        self._current_nav = "instances"

        self._build_sidebar()
        self._build_content()
        self._show_view("instances")

        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_sidebar(self):
        self.sidebar = ctk.CTkFrame(
            self, width=DS.SIDEBAR_WIDTH, corner_radius=0,
            fg_color=DS.COLORS.BG_SECONDARY
        )
        self.sidebar.grid(row=0, column=0, sticky="nsew")
        self.sidebar.grid_propagate(False)

        logo_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent", height=100)
        logo_frame.pack(fill="x", padx=DS.SPACE.XL, pady=(DS.SPACE.XXL, DS.SPACE.LG))
        logo_frame.pack_propagate(False)

        ctk.CTkLabel(logo_frame, text="⬡", font=ctk.CTkFont(size=48),
                     text_color=DS.COLORS.ACCENT_PRIMARY).pack(anchor="w")
        ctk.CTkLabel(logo_frame, text="Boba Launcher",
                     font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY_DISPLAY, size=24, weight="bold"),
                     text_color=DS.COLORS.TEXT_PRIMARY).pack(anchor="w", pady=(0, DS.SPACE.XS))
        ctk.CTkLabel(logo_frame, text=f"v{self.container.config.VERSION}",
                     font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_SMALL),
                     text_color=DS.COLORS.TEXT_TERTIARY).pack(anchor="w")

        ctk.CTkFrame(self.sidebar, height=1, fg_color=DS.COLORS.BORDER_SUBTLE).pack(
            fill="x", padx=DS.SPACE.XL, pady=DS.SPACE.LG)

        nav_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        nav_frame.pack(fill="x", padx=DS.SPACE.LG, pady=DS.SPACE.SM)

        self.nav_buttons = {}
        nav_items = [
            ("instances", "📦", "Инстансы"),
            ("mods", "🧩", "Контент"),
            ("settings", "⚙️", "Настройки")
        ]

        for key, icon, label in nav_items:
            btn = TabButton(
                nav_frame, text=label, icon=icon,
                command=lambda k=key: self._show_view(k)
            )
            btn.pack(fill="x", pady=DS.SPACE.XS)
            self.nav_buttons[key] = btn

        ctk.CTkFrame(self.sidebar, height=1, fg_color=DS.COLORS.BORDER_SUBTLE).pack(
            fill="x", padx=DS.SPACE.XL, pady=DS.SPACE.LG)

        account_section = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        account_section.pack(fill="x", padx=DS.SPACE.XL, pady=DS.SPACE.LG)

        ctk.CTkLabel(
            account_section, text="АККАУНТ",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_TINY, weight="bold"),
            text_color=DS.COLORS.TEXT_TERTIARY
        ).pack(anchor="w", pady=(0, DS.SPACE.SM))

        self.account_menu = ctk.CTkOptionMenu(
            account_section, values=["Нет аккаунтов"],
            fg_color=DS.COLORS.BG_TERTIARY,
            button_color=DS.COLORS.BG_ELEVATED,
            button_hover_color=DS.COLORS.BG_HOVER,
            text_color=DS.COLORS.TEXT_PRIMARY,
            font=self.font_body, height=44,
            corner_radius=DS.RADIUS.MD,
            command=self._on_account_change
        )
        self.account_menu.pack(fill="x", pady=DS.SPACE.SM)

        auth_buttons = ctk.CTkFrame(account_section, fg_color="transparent")
        auth_buttons.pack(fill="x", pady=DS.SPACE.SM)

        AnimatedButton(auth_buttons, text="Microsoft",
                       command=self._login_microsoft, variant="primary", size="sm").pack(
            side="left", fill="x", expand=True, padx=(0, DS.SPACE.XS))
        AnimatedButton(auth_buttons, text="Offline",
                       command=self._login_offline, variant="secondary", size="sm").pack(
            side="left", fill="x", expand=True)

        ctk.CTkLabel(self.sidebar, text="Made with ❤️",
                     font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_TINY),
                     text_color=DS.COLORS.TEXT_MUTED).pack(side="bottom", pady=DS.SPACE.XL)

    def _build_content(self):
        self.content_frame = ctk.CTkFrame(self, fg_color=DS.COLORS.BG_PRIMARY, corner_radius=0)
        self.content_frame.grid(row=0, column=1, sticky="nsew")
        self.content_frame.grid_columnconfigure(0, weight=1)
        self.content_frame.grid_rowconfigure(0, weight=1)

    def _show_view(self, key: str):
        """Навигация между основными экранами."""
        self._current_nav = key

        for k, btn in self.nav_buttons.items():
            btn.set_active(k == key)

        if self._current_view:
            self._current_view.grid_forget()

        # Ленивая инициализация
        if key == "instances":
            if "instances" not in self._views:
                self._views["instances"] = InstancesView(
                    self.content_frame, self.container,
                    on_open_details=self.open_instance_details
                )
            view = self._views["instances"]
        elif key == "mods":
            if "mods" not in self._views:
                self._views["mods"] = ModBrowserView(
                    self.content_frame, self.container, initial_type="mods"
                )
            view = self._views["mods"]
        elif key == "settings":
            if "settings" not in self._views:
                self._views["settings"] = SettingsView(self.content_frame, self.container)
            view = self._views["settings"]
        else:
            return

        view.grid(row=0, column=0, sticky="nsew", padx=DS.SPACE.XXL, pady=DS.SPACE.XXL)
        self._current_view = view

    def open_instance_details(self, instance):
        """Открыть экран деталей инстанса."""
        # Удаляем старый view деталей если был
        if "details" in self._views:
            self._views["details"].destroy()

        def on_back():
            self._show_view("instances")

        def on_open_mods(content_type: str):
            # Переходим в ModBrowser с нужным типом
            if "mods" in self._views:
                self._views["mods"].destroy()
            self._views["mods"] = ModBrowserView(
                self.content_frame, self.container, initial_type=content_type
            )
            # Снимаем выделение с nav
            for btn in self.nav_buttons.values():
                btn.set_active(False)
            self._show_view("mods")

        details_view = InstanceDetailsView(
            self.content_frame, self.container, instance,
            on_back=on_back,
            on_open_mods=on_open_mods
        )
        details_view.bind("<<PlayInstance>>", lambda e: self._play_from_details(instance))

        self._views["details"] = details_view

        if self._current_view:
            self._current_view.grid_forget()
        details_view.grid(row=0, column=0, sticky="nsew", padx=DS.SPACE.XXL, pady=DS.SPACE.XXL)
        self._current_view = details_view

    def _play_from_details(self, instance):
        """Запуск игры из экрана деталей."""
        # Переключаемся на instances и запускаем
        self._show_view("instances")
        if "instances" in self._views:
            self._views["instances"]._play(instance.name)

    def _on_account_change(self, choice):
        auth = self.container.auth_service
        accounts = auth.get_accounts()
        for acc in accounts:
            if acc.display_name == choice:
                auth.set_selected(acc.id)
                self.toast_manager.show(f"Выбран: {acc.username}", "success")
                break

    def _login_microsoft(self):
        self.toast_manager.show("Открытие браузера...", "info")

        def on_success(account):
            self.after(0, lambda: self.toast_manager.show(f"✓ {account.username}", "success"))
            self.after(0, self._refresh_accounts)

        def on_error(msg):
            self.after(0, lambda: self.toast_manager.show(f"Ошибка: {msg}", "error"))

        self.container.auth_service.start_ms_login_async(on_success, on_error)

    def _login_offline(self):
        """Создание offline-аккаунта — надёжное модальное окно."""
        dialog = ctk.CTkToplevel(self)
        dialog.title("Автономный аккаунт")
        dialog.geometry("520x380")
        dialog.resizable(False, False)
        dialog.transient(self)
        dialog.attributes("-topmost", True)  # Поверх всех окон
        dialog.grab_set()
        dialog.configure(fg_color=DS.COLORS.BG_SECONDARY)

        # Заголовок
        ctk.CTkLabel(
            dialog, text="🔓 Автономный аккаунт",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY_DISPLAY, size=22, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY,
        ).pack(pady=(DS.SPACE.XL, DS.SPACE.SM))

        # Предупреждение
        warning_frame = ctk.CTkFrame(
            dialog, fg_color=DS.COLORS.WARNING_BG, corner_radius=DS.RADIUS.MD
        )
        warning_frame.pack(fill="x", padx=DS.SPACE.XL, pady=(0, DS.SPACE.MD))
        ctk.CTkLabel(
            warning_frame,
            text="⚠️ Работает только на пиратских серверах (online-mode=false)\n"
                 "и по локальной сети. Для Hypixel/CubeCraft нужна лицензия.",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=12),
            text_color=DS.COLORS.WARNING, wraplength=460, justify="left",
        ).pack(padx=DS.SPACE.MD, pady=DS.SPACE.MD)

        # Подпись к полю
        ctk.CTkLabel(
            dialog, text="Введите никнейм (2-16 символов, только буквы/цифры/_):",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=13),
            text_color=DS.COLORS.TEXT_SECONDARY,
        ).pack(anchor="w", padx=DS.SPACE.XL, pady=(0, DS.SPACE.XS))

        # Поле ввода
        username_var = ctk.StringVar()
        entry = ctk.CTkEntry(
            dialog,
            textvariable=username_var,
            placeholder_text="Steve",
            height=48,
            fg_color=DS.COLORS.BG_TERTIARY,
            border_color=DS.COLORS.BORDER_SUBTLE,
            border_width=2,
            text_color=DS.COLORS.TEXT_PRIMARY,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=16),
            corner_radius=DS.RADIUS.MD,
        )
        entry.pack(fill="x", padx=DS.SPACE.XL, pady=(0, DS.SPACE.LG))

        # Сообщение об ошибке (скрытое по умолчанию)
        error_label = ctk.CTkLabel(
            dialog, text="",
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=12),
            text_color=DS.COLORS.ERROR,
        )
        error_label.pack(anchor="w", padx=DS.SPACE.XL, pady=(0, DS.SPACE.SM))

        # Кнопки
        btns = ctk.CTkFrame(dialog, fg_color="transparent")
        btns.pack(fill="x", padx=DS.SPACE.XL, pady=(DS.SPACE.MD, DS.SPACE.XL))

        def _submit():
            username = username_var.get().strip()
            if not username:
                error_label.configure(text="⚠ Никнейм не может быть пустым")
                return
            if len(username) < 2 or len(username) > 16:
                error_label.configure(text="⚠ Никнейм должен быть от 2 до 16 символов")
                return
            if not all(c.isalnum() or c == "_" for c in username):
                error_label.configure(text="⚠ Только буквы, цифры и _")
                return
            try:
                acc = self.container.auth_service.add_offline(username)
                self._refresh_accounts()
                dialog.destroy()
                self.toast_manager.show(
                    f"✓ Добавлен: {acc.username} [offline]", "success"
                )
            except Exception as e:
                error_label.configure(text=f"⚠ Ошибка: {e}")

        # Отмена
        ctk.CTkButton(
            btns, text="Отмена", height=44, width=120,
            fg_color=DS.COLORS.BG_TERTIARY,
            hover_color=DS.COLORS.BG_ELEVATED,
            text_color=DS.COLORS.TEXT_PRIMARY,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=14, weight="bold"),
            corner_radius=DS.RADIUS.MD,
            command=dialog.destroy,
        ).pack(side="right", padx=(DS.SPACE.SM, 0))

        # Войти
        ctk.CTkButton(
            btns, text="🔓 Войти", height=44, width=140,
            fg_color=DS.COLORS.ACCENT_PRIMARY,
            hover_color=DS.COLORS.ACCENT_HOVER,
            text_color=DS.COLORS.TEXT_ON_ACCENT,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=14, weight="bold"),
            corner_radius=DS.RADIUS.MD,
            command=_submit,
        ).pack(side="right")

        # Enter = войти
        entry.bind("<Return>", lambda e: _submit())

        # Гарантируем фокус и видимость окна
        dialog.after(50, lambda: entry.focus_force())
        dialog.after(100, lambda: dialog.attributes("-topmost", False))
        dialog.after(100, lambda: dialog.lift())

    def _refresh_accounts(self):
        auth = self.container.auth_service
        accounts = auth.get_accounts()
        if not accounts:
            self.account_menu.configure(values=["Нет аккаунтов"])
            return

        names = [a.display_name for a in accounts]
        self.account_menu.configure(values=names)

        selected = auth.get_selected()
        if selected:
            self.account_menu.set(selected.display_name)

    def _on_toast(self, event: ToastRequest):
        self.toast_manager.show(event.message, event.kind, event.duration_ms)

    def _on_close(self):
        self.container.shutdown()
        self.destroy()
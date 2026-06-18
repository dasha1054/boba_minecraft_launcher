"""Экран настроек: RAM, Java path, тема."""
from __future__ import annotations

import tkinter.filedialog as fd
from pathlib import Path

import customtkinter as ctk

from domain.events import EventBus, ToastRequest
from infrastructure.config import AppConfig
from infrastructure.container import Container
from infrastructure.file_repository import GlobalSettingsRepository
from presentation.design_system import DesignSystem as DS
from presentation.widgets import AnimatedButton, PrimaryButton, SecondaryButton


class SettingsView(ctk.CTkFrame):
    def __init__(self, parent, container: Container) -> None:
        super().__init__(parent, fg_color=DS.COLORS.BG_PRIMARY, corner_radius=0)
        self.container = container
        self.events: EventBus = container.event_bus
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.font_h1 = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY_DISPLAY, size=DS.TYPO.SIZE_H1, weight="bold")
        self.font_h3 = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY_DISPLAY, size=DS.TYPO.SIZE_H3, weight="bold")
        self.font_body = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_BODY)
        self.font_small = ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_SMALL)

        self.repo = GlobalSettingsRepository(AppConfig.data_dir() / "settings.json")
        self.settings = self.repo.load()

        self._build_header()
        self._build_content()

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent", height=64)
        header.grid(row=0, column=0, sticky="ew", pady=(0, DS.SPACE.LG))
        header.grid_propagate(False)

        ctk.CTkLabel(header, text="⚙️ Настройки", font=self.font_h1, text_color=DS.COLORS.TEXT_PRIMARY).pack(
            anchor="w", side="left")

    def _build_content(self) -> None:
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", corner_radius=0)
        scroll.grid(row=1, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)
        scroll.grid_columnconfigure(1, weight=1)

        row = 0

        # --- Секция: Память ---
        self._section(scroll, "💾 ОЗУ (RAM)", row=row, col=0)
        self._ram_card(scroll, row=row+1, col=0)

        # --- Секция: Java ---
        self._section(scroll, "☕ Java", row=row, col=1)
        self._java_card(scroll, row=row+1, col=1)

        # --- Секция: Внешний вид ---
        self._section(scroll, "🎨 Внешний вид", row=row+2, col=0)
        self._ui_card(scroll, row=row+3, col=0)

        # --- Секция: Поведение ---
        self._section(scroll, "⚡ Поведение", row=row+2, col=1)
        self._behavior_card(scroll, row=row+3, col=1)

        # Кнопка сохранения
        btn_frame = ctk.CTkFrame(scroll, fg_color="transparent")
        btn_frame.grid(row=row+4, column=0, columnspan=2, sticky="e", pady=(DS.SPACE.XL, DS.SPACE.XL))
        AnimatedButton(btn_frame, text="💾 Сохранить настройки", width=200,
                       command=self._save_and_toast, variant="primary").pack()

    def _section(self, parent, title: str, row: int, col: int) -> None:
        ctk.CTkLabel(parent, text=title, font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=16, weight="bold"),
                     text_color=DS.COLORS.TEXT_PRIMARY).grid(
            row=row, column=col, sticky="w", pady=(DS.SPACE.LG, DS.SPACE.SM), padx=DS.SPACE.SM)

    def _ram_card(self, parent, row: int, col: int) -> ctk.CTkFrame:
        card = ctk.CTkFrame(parent, fg_color=DS.COLORS.BG_TERTIARY, corner_radius=DS.RADIUS.LG)
        card.grid(row=row, column=col, sticky="nsew", padx=DS.SPACE.SM, pady=(0, DS.SPACE.LG))
        card.grid_propagate(False)
        card.configure(height=220)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=DS.SPACE.LG, pady=DS.SPACE.LG)

        ctk.CTkLabel(inner, text="Максимум ОЗУ (МБ)", font=self.font_body,
                     text_color=DS.COLORS.TEXT_PRIMARY, anchor="w").pack(fill="x", pady=(0, DS.SPACE.SM))

        self.ram_var = ctk.IntVar(value=self.settings.default_max_ram_mb)
        self.ram_label = ctk.CTkLabel(inner, text=f"{self.ram_var.get()} МБ",
                                      font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=28, weight="bold"),
                                      text_color=DS.COLORS.ACCENT_PRIMARY, anchor="w")
        self.ram_label.pack(fill="x", pady=(0, DS.SPACE.SM))

        ctk.CTkSlider(inner, from_=512, to=16384, number_of_steps=31, variable=self.ram_var,
                      button_color=DS.COLORS.ACCENT_PRIMARY, button_hover_color=DS.COLORS.ACCENT_HOVER,
                      progress_color=DS.COLORS.ACCENT_PRIMARY, height=20, command=self._on_ram_change).pack(
            fill="x", pady=(0, DS.SPACE.SM))

        ctk.CTkLabel(inner, text="Рекомендуется: 4096 МБ для vanilla, 6144+ для модпаков",
                     font=self.font_small, text_color=DS.COLORS.TEXT_TERTIARY, anchor="w", wraplength=300).pack(fill="x")
        return card

    def _java_card(self, parent, row: int, col: int) -> ctk.CTkFrame:
        card = ctk.CTkFrame(parent, fg_color=DS.COLORS.BG_TERTIARY, corner_radius=DS.RADIUS.LG)
        card.grid(row=row, column=col, sticky="nsew", padx=DS.SPACE.SM, pady=(0, DS.SPACE.LG))
        card.grid_propagate(False)
        card.configure(height=220)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=DS.SPACE.LG, pady=DS.SPACE.LG)

        ctk.CTkLabel(inner, text="Путь к Java", font=self.font_body,
                     text_color=DS.COLORS.TEXT_PRIMARY, anchor="w").pack(fill="x", pady=(0, DS.SPACE.SM))

        ctk.CTkLabel(inner, text="Оставьте пустым для автопоиска",
                     font=self.font_small, text_color=DS.COLORS.TEXT_TERTIARY, anchor="w").pack(fill="x", pady=(0, DS.SPACE.MD))

        self.java_var = ctk.StringVar(value=self.settings.default_java_path)
        ctk.CTkEntry(inner, textvariable=self.java_var, placeholder_text="C:\\Program Files\\Java\\jdk-17\\bin\\java.exe",
                     height=DS.INPUT_HEIGHT, fg_color=DS.COLORS.BG_ELEVATED, border_color=DS.COLORS.BORDER_SUBTLE,
                     text_color=DS.COLORS.TEXT_PRIMARY, font=self.font_body, corner_radius=DS.RADIUS.MD).pack(
            fill="x", pady=(0, DS.SPACE.SM))

        AnimatedButton(inner, text="📁 Выбрать файл", command=self._browse_java, variant="secondary").pack(anchor="w")
        return card

    def _ui_card(self, parent, row: int, col: int) -> ctk.CTkFrame:
        card = ctk.CTkFrame(parent, fg_color=DS.COLORS.BG_TERTIARY, corner_radius=DS.RADIUS.LG)
        card.grid(row=row, column=col, sticky="nsew", padx=DS.SPACE.SM, pady=(0, DS.SPACE.LG))
        card.grid_propagate(False)
        card.configure(height=220)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=DS.SPACE.LG, pady=DS.SPACE.LG)

        ctk.CTkLabel(inner, text="Тема оформления", font=self.font_body,
                     text_color=DS.COLORS.TEXT_PRIMARY, anchor="w").pack(fill="x", pady=(0, DS.SPACE.SM))

        self.theme_var = ctk.StringVar(value=self.settings.theme.capitalize())
        ctk.CTkSegmentedButton(inner, values=["Dark", "Light", "System"], variable=self.theme_var,
                               fg_color=DS.COLORS.BG_ELEVATED, selected_color=DS.COLORS.ACCENT_PRIMARY,
                               selected_hover_color=DS.COLORS.ACCENT_HOVER, text_color=DS.COLORS.TEXT_ON_ACCENT,
                               font=self.font_body, corner_radius=DS.RADIUS.MD,
                               command=self._on_theme_change).pack(fill="x", pady=(DS.SPACE.MD, 0))
        return card

    def _behavior_card(self, parent, row: int, col: int) -> ctk.CTkFrame:
        card = ctk.CTkFrame(parent, fg_color=DS.COLORS.BG_TERTIARY, corner_radius=DS.RADIUS.LG)
        card.grid(row=row, column=col, sticky="nsew", padx=DS.SPACE.SM, pady=(0, DS.SPACE.LG))
        card.grid_propagate(False)
        card.configure(height=220)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=DS.SPACE.LG, pady=DS.SPACE.LG)

        self.close_on_launch_var = ctk.BooleanVar(value=self.settings.close_on_launch)
        ctk.CTkCheckBox(inner, text="Сворачивать лаунчер при запуске игры",
                        variable=self.close_on_launch_var,
                        fg_color=DS.COLORS.BG_ELEVATED, hover_color=DS.COLORS.BG_HOVER,
                        border_color=DS.COLORS.BORDER_SUBTLE,
                        checkmark_color=DS.COLORS.TEXT_ON_ACCENT,
                        text_color=DS.COLORS.TEXT_PRIMARY, font=self.font_body,
                        command=self._save).pack(fill="x", pady=(DS.SPACE.SM, 0))
        return card

    def _on_ram_change(self, value: float) -> None:
        self.ram_label.configure(text=f"{int(value)} МБ")

    def _on_theme_change(self, value: str) -> None:
        import customtkinter as ctk
        ctk.set_appearance_mode(value.lower())

    def _browse_java(self) -> None:
        path = fd.askopenfilename(title="Выберите исполняемый файл Java",
                                  filetypes=[("Java", "java java.exe javaw javaw.exe"), ("All", "*.*")])
        if path:
            self.java_var.set(path)

    def _save(self) -> None:
        self.settings.default_max_ram_mb = int(self.ram_var.get())
        self.settings.default_java_path = self.java_var.get().strip()
        self.settings.theme = self.theme_var.get().lower()
        self.settings.close_on_launch = self.close_on_launch_var.get()
        self.repo.save(self.settings)

    def _save_and_toast(self) -> None:
        self._save()
        self.events.publish_async(ToastRequest("✅ Настройки сохранены", kind="success"))
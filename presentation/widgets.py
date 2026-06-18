"""UI-компоненты."""
from __future__ import annotations

import customtkinter as ctk
from typing import Callable, Optional
from presentation.design_system import DesignSystem as DS


class AnimatedButton(ctk.CTkButton):
    def __init__(
        self,
        master,
        text: str = "",
        command: Optional[Callable] = None,
        variant: str = "primary",
        size: str = "md",
        icon: str = "",
        **kwargs
    ):
        if variant == "primary":
            fg_color = DS.COLORS.ACCENT_PRIMARY
            hover_color = DS.COLORS.ACCENT_HOVER
            text_color = DS.COLORS.TEXT_ON_ACCENT
        elif variant == "secondary":
            fg_color = DS.COLORS.BG_ELEVATED
            hover_color = DS.COLORS.BG_HOVER
            text_color = DS.COLORS.TEXT_PRIMARY
        elif variant == "ghost":
            fg_color = "transparent"
            hover_color = DS.COLORS.BG_HOVER
            text_color = DS.COLORS.TEXT_SECONDARY
        elif variant == "danger":
            fg_color = DS.COLORS.ERROR
            hover_color = "#DC2626"
            text_color = DS.COLORS.TEXT_PRIMARY
        else:
            fg_color = DS.COLORS.BG_ELEVATED
            hover_color = DS.COLORS.BG_HOVER
            text_color = DS.COLORS.TEXT_PRIMARY

        if size == "sm":
            height = 36
            font_size = DS.TYPO.SIZE_SMALL
        elif size == "lg":
            height = 52
            font_size = DS.TYPO.SIZE_BODY
        else:
            height = DS.BUTTON_HEIGHT
            font_size = DS.TYPO.SIZE_BODY

        if icon:
            text = f"{icon}  {text}" if text else icon

        # Убираем конфликтующие kwargs
        kwargs.pop('height', None)
        kwargs.pop('font', None)
        kwargs.pop('fg_color', None)
        kwargs.pop('hover_color', None)
        kwargs.pop('text_color', None)

        super().__init__(
            master,
            text=text,
            command=command,
            fg_color=fg_color,
            hover_color=hover_color,
            text_color=text_color,
            font=ctk.CTkFont(
                family=DS.TYPO.FONT_FAMILY,
                size=font_size,
                weight="bold" if variant == "primary" else "normal"
            ),
            height=height,
            corner_radius=DS.RADIUS.MD,
            **kwargs
        )

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _on_enter(self, event=None):
        self.configure(height=self.cget("height") + 2)

    def _on_leave(self, event=None):
        self.configure(height=self.cget("height") - 2)


class PrimaryButton(AnimatedButton):
    def __init__(self, master, **kwargs):
        kwargs.setdefault("variant", "primary")
        super().__init__(master, **kwargs)


class SecondaryButton(AnimatedButton):
    def __init__(self, master, **kwargs):
        kwargs.setdefault("variant", "secondary")
        super().__init__(master, **kwargs)


class IconButton(AnimatedButton):
    def __init__(self, master, **kwargs):
        kwargs.setdefault("variant", "ghost")
        kwargs.setdefault("size", "sm")
        kwargs.setdefault("width", 36)
        kwargs.setdefault("height", 36)
        super().__init__(master, **kwargs)


class GlassCard(ctk.CTkFrame):
    def __init__(self, master, **kwargs):
        super().__init__(
            master,
            fg_color=DS.COLORS.GLASS_BG,
            corner_radius=DS.RADIUS.LG,
            border_width=1,
            border_color=DS.COLORS.GLASS_BORDER,
            **kwargs
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self._original_color = DS.COLORS.GLASS_BG

    def _on_enter(self, event=None):
        self.configure(fg_color=DS.COLORS.BG_HOVER)

    def _on_leave(self, event=None):
        self.configure(fg_color=self._original_color)


class InstanceCard(ctk.CTkFrame):
    def __init__(
        self,
        master,
        instance,
        is_selected: bool,
        on_select: Callable,
        on_play: Callable,
        on_delete: Callable,
        **kwargs
    ):
        super().__init__(
            master,
            fg_color=DS.COLORS.BG_TERTIARY,
            corner_radius=DS.RADIUS.LG,
            height=DS.CARD_HEIGHT,
            **kwargs
        )
        self.instance = instance
        self.grid_propagate(False)

        gradient_frame = ctk.CTkFrame(
            self, width=4, corner_radius=0,
            fg_color=DS.COLORS.ACCENT_PRIMARY if is_selected else "transparent"
        )
        gradient_frame.place(x=0, y=0, relheight=1.0)

        icon_frame = ctk.CTkFrame(
            self, width=80, height=80, corner_radius=DS.RADIUS.MD,
            fg_color=DS.COLORS.BG_ELEVATED
        )
        icon_frame.place(x=DS.SPACE.LG, rely=0.5, anchor="w")

        initial = instance.name[0].upper() if instance.name else "?"
        ctk.CTkLabel(
            icon_frame, text=initial,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=32, weight="bold"),
            text_color=DS.COLORS.ACCENT_PRIMARY
        ).place(relx=0.5, rely=0.5, anchor="center")

        text_x = DS.SPACE.XL + 80
        ctk.CTkLabel(
            self, text=instance.name,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=18, weight="bold"),
            text_color=DS.COLORS.TEXT_PRIMARY, anchor="w"
        ).place(x=text_x, y=DS.SPACE.LG)

        version_text = instance.version_display
        loader_color = {
            "vanilla": DS.COLORS.TEXT_TERTIARY,
            "forge": "#F97316",
            "fabric": "#EAB308",
            "quilt": "#A855F7",
            "neoforge": "#F97316"
        }.get(instance.loader.value if hasattr(instance.loader, 'value') else instance.loader, DS.COLORS.TEXT_TERTIARY)

        ctk.CTkLabel(
            self, text=version_text,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=13),
            text_color=loader_color, anchor="w"
        ).place(x=text_x, y=DS.SPACE.LG + 28)

        btn_y = DS.SPACE.LG + 10
        btn_x_offset = -DS.SPACE.LG

        if is_selected:
            selected_badge = ctk.CTkFrame(
                self, fg_color=DS.COLORS.SUCCESS_BG, corner_radius=DS.RADIUS.SM,
                height=32, width=100
            )
            selected_badge.place(relx=1.0, x=btn_x_offset - 220, y=btn_y, anchor="e")
            ctk.CTkLabel(
                selected_badge, text="✓ Выбран",
                font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=12, weight="bold"),
                text_color=DS.COLORS.SUCCESS
            ).place(relx=0.5, rely=0.5, anchor="center")
        else:
            SecondaryButton(
                self, text="Выбрать", command=on_select, size="sm", width=100
            ).place(relx=1.0, x=btn_x_offset - 220, y=btn_y, anchor="e")

        PrimaryButton(
            self, text="▶ Играть", command=on_play, size="sm", width=110
        ).place(relx=1.0, x=btn_x_offset - 110, y=btn_y, anchor="e")

        IconButton(
            self, text="🗑", command=on_delete
        ).place(relx=1.0, x=btn_x_offset, y=btn_y, anchor="e")

        self.bind("<Enter>", lambda e: self.configure(fg_color=DS.COLORS.BG_HOVER))
        self.bind("<Leave>", lambda e: self.configure(fg_color=DS.COLORS.BG_TERTIARY))


class ModernProgressBar(ctk.CTkProgressBar):
    def __init__(self, master, **kwargs):
        super().__init__(
            master, height=8, corner_radius=DS.RADIUS.FULL,
            fg_color=DS.COLORS.BG_ELEVATED, progress_color=DS.COLORS.ACCENT_PRIMARY,
            **kwargs
        )

    def animate_to(self, target_value: float, duration: int = 300):
        current = self.get()
        steps = 20
        delay = duration // steps
        increment = (target_value - current) / steps

        def step(i):
            if i >= steps:
                return
            self.set(current + increment * (i + 1))
            self.after(delay, lambda: step(i + 1))

        step(0)


class Toast(ctk.CTkFrame):
    def __init__(self, parent, message: str, kind: str = "info"):
        colors = {
            "info": (DS.COLORS.INFO, DS.COLORS.INFO_BG, "ℹ"),
            "success": (DS.COLORS.SUCCESS, DS.COLORS.SUCCESS_BG, "✓"),
            "error": (DS.COLORS.ERROR, DS.COLORS.ERROR_BG, "✗"),
            "warning": (DS.COLORS.WARNING, DS.COLORS.WARNING_BG, "⚠")
        }

        accent_color, bg_color, icon = colors.get(kind, colors["info"])

        super().__init__(
            parent, fg_color=bg_color, corner_radius=DS.RADIUS.MD,
            height=DS.TOAST_HEIGHT, border_width=1, border_color=accent_color
        )

        icon_frame = ctk.CTkFrame(self, width=48, fg_color="transparent")
        icon_frame.pack(side="left", fill="y")
        ctk.CTkLabel(
            icon_frame, text=icon,
            font=ctk.CTkFont(size=24, weight="bold"),
            text_color=accent_color
        ).place(relx=0.5, rely=0.5, anchor="center")

        ctk.CTkLabel(
            self, text=message,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=14),
            text_color=DS.COLORS.TEXT_PRIMARY, anchor="w"
        ).pack(side="left", fill="both", expand=True, padx=DS.SPACE.MD)


class ToastManager:
    def __init__(self, parent):
        self.parent = parent
        self.active_toasts = []
        self.max_toasts = 3

    def show(self, message: str, kind: str = "info", duration: int = 4000):
        if len(self.active_toasts) >= self.max_toasts:
            oldest = self.active_toasts.pop(0)
            oldest.destroy()

        toast = Toast(self.parent, message, kind)

        offset_y = DS.SPACE.XL + len(self.active_toasts) * (DS.TOAST_HEIGHT + DS.SPACE.MD)
        toast.place(relx=1.0, rely=1.0, x=-DS.SPACE.XL, y=-offset_y, anchor="se")
        self.active_toasts.append(toast)

        self.parent.after(duration, lambda: self._dismiss(toast))

    def _dismiss(self, toast):
        if toast in self.active_toasts:
            self.active_toasts.remove(toast)
            toast.destroy()

            for i, t in enumerate(self.active_toasts):
                offset_y = DS.SPACE.XL + i * (DS.TOAST_HEIGHT + DS.SPACE.MD)
                t.place(relx=1.0, rely=1.0, x=-DS.SPACE.XL, y=-offset_y, anchor="se")


class SearchBar(ctk.CTkEntry):
    def __init__(self, master, placeholder: str = "Поиск...", **kwargs):
        super().__init__(
            master, placeholder_text=f"🔍  {placeholder}",
            height=DS.INPUT_HEIGHT, fg_color=DS.COLORS.BG_TERTIARY,
            border_color=DS.COLORS.BORDER_SUBTLE, border_width=1,
            text_color=DS.COLORS.TEXT_PRIMARY,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_BODY),
            corner_radius=DS.RADIUS.MD, **kwargs
        )

        self.bind("<FocusIn>", lambda e: self.configure(border_color=DS.COLORS.BORDER_FOCUS))
        self.bind("<FocusOut>", lambda e: self.configure(border_color=DS.COLORS.BORDER_SUBTLE))


class TabButton(ctk.CTkButton):
    def __init__(self, master, text: str, icon: str, command: Callable, **kwargs):
        super().__init__(
            master, text=f"{icon}  {text}", command=command,
            fg_color="transparent", hover_color=DS.COLORS.BG_HOVER,
            text_color=DS.COLORS.TEXT_SECONDARY,
            font=ctk.CTkFont(family=DS.TYPO.FONT_FAMILY, size=DS.TYPO.SIZE_BODY),
            height=44, corner_radius=DS.RADIUS.MD, anchor="w", **kwargs
        )

        self._active = False
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def set_active(self, active: bool):
        self._active = active
        if active:
            self.configure(fg_color=DS.COLORS.BG_HOVER, text_color=DS.COLORS.ACCENT_PRIMARY)
        else:
            self.configure(fg_color="transparent", text_color=DS.COLORS.TEXT_SECONDARY)

    def _on_enter(self, event=None):
        if not self._active:
            self.configure(text_color=DS.COLORS.TEXT_PRIMARY)

    def _on_leave(self, event=None):
        if not self._active:
            self.configure(text_color=DS.COLORS.TEXT_SECONDARY)
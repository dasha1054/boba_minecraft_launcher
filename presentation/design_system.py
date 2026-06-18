"""Дизайн-система."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class Colors:
    # Основные цвета (тёмная тема)
    BG_PRIMARY: str = "#0A0A0F"
    BG_SECONDARY: str = "#12121A"
    BG_TERTIARY: str = "#1A1A25"
    BG_ELEVATED: str = "#22222E"
    BG_HOVER: str = "#2A2A38"
    BG_ACTIVE: str = "#323242"

    # Алиасы для совместимости
    BG_BASE: str = "#0A0A0F"  # Алиас на BG_PRIMARY

    # Акцентные цвета
    ACCENT_PRIMARY: str = "#6366F1"
    ACCENT_SECONDARY: str = "#8B5CF6"
    ACCENT_TERTIARY: str = "#EC4899"
    ACCENT_HOVER: str = "#7C3AED"
    ACCENT_PRESSED: str = "#6D28D9"

    # Текст
    TEXT_PRIMARY: str = "#FFFFFF"
    TEXT_SECONDARY: str = "#A1A1AA"
    TEXT_TERTIARY: str = "#71717A"
    TEXT_MUTED: str = "#52525B"
    TEXT_ON_ACCENT: str = "#FFFFFF"

    # Границы
    BORDER_SUBTLE: str = "#27272A"
    BORDER_DEFAULT: str = "#3F3F46"
    BORDER_FOCUS: str = "#6366F1"

    # Семантические
    SUCCESS: str = "#10B981"
    SUCCESS_BG: str = "#064E3B"
    WARNING: str = "#F59E0B"
    WARNING_BG: str = "#78350F"
    ERROR: str = "#EF4444"
    ERROR_BG: str = "#7F1D1D"
    INFO: str = "#3B82F6"
    INFO_BG: str = "#1E3A8A"

    # Glassmorphism (без прозрачности, т.к. Tkinter не поддерживает 8-digit hex)
    GLASS_BG: str = "#1A1A25"
    GLASS_BORDER: str = "#27272A"


@dataclass(frozen=True)
class Typography:
    FONT_FAMILY: str = "Inter"
    FONT_FAMILY_MONO: str = "JetBrains Mono"
    FONT_FAMILY_DISPLAY: str = "Inter"

    SIZE_DISPLAY: int = 32
    SIZE_H1: int = 28
    SIZE_H2: int = 24
    SIZE_H3: int = 20
    SIZE_H4: int = 18
    SIZE_BODY: int = 14
    SIZE_SMALL: int = 12
    SIZE_TINY: int = 10


@dataclass(frozen=True)
class Spacing:
    XS: int = 4
    SM: int = 8
    MD: int = 12
    LG: int = 16
    XL: int = 24
    XXL: int = 32
    XXXL: int = 48


@dataclass(frozen=True)
class Radius:
    SM: int = 8
    MD: int = 12
    LG: int = 16
    XL: int = 20
    FULL: int = 9999


class DesignSystem:
    COLORS = Colors()
    TYPO = Typography()
    SPACE = Spacing()
    RADIUS = Radius()

    SIDEBAR_WIDTH: int = 280
    BUTTON_HEIGHT: int = 44
    BUTTON_HEIGHT_LG: int = 52
    INPUT_HEIGHT: int = 44
    CARD_HEIGHT: int = 120
    TOAST_HEIGHT: int = 72
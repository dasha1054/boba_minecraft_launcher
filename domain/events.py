"""Простая событийная шина для loose coupling между сервисами и UI."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Callable, Dict, List


@dataclass
class Event:
    """Базовый класс событий."""
    pass


@dataclass
class InstanceStateChanged(Event):
    instance_id: str
    old_state: str
    new_state: str


@dataclass
class DownloadProgress(Event):
    task_id: str
    downloaded: int
    total: int
    file_name: str


@dataclass
class LogMessage(Event):
    source: str  # "game" | "launcher" | "download"
    level: str   # "info" | "warn" | "error"
    message: str


@dataclass
class ToastRequest(Event):
    message: str
    kind: str = "info"  # info | success | error | warning
    duration_ms: int = 4000


Listener = Callable[[Event], None]


class EventBus:
    """Синхронная шина событий (подписчики вызываются в потоке издателя).

    Для UI используем `publish_async`, который диспатчит в главный поток Tk.
    """

    def __init__(self) -> None:
        self._listeners: Dict[type, List[Listener]] = defaultdict(list)
        self._dispatcher: Callable[[Callable[[], None]], None] = lambda fn: fn()

    def set_dispatcher(self, dispatcher: Callable[[Callable[[], None]], None]) -> None:
        """Установить функцию, которая выполняет callable в главном потоке UI."""
        self._dispatcher = dispatcher

    def subscribe(self, event_type: type, listener: Listener) -> Callable[[], None]:
        self._listeners[event_type].append(listener)

        def unsubscribe():
            try:
                self._listeners[event_type].remove(listener)
            except ValueError:
                pass

        return unsubscribe

    def publish(self, event: Event) -> None:
        for listener in self._listeners.get(type(event), []):
            try:
                listener(event)
            except Exception as e:
                from infrastructure.logger import get_logger
                get_logger("events").exception("Listener failed", error=str(e))

    def publish_async(self, event: Event) -> None:
        """Диспатч в главный поток UI."""
        self._dispatcher(lambda: self.publish(event))
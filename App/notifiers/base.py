"""Abstract base class for notifiers."""

from __future__ import annotations

from abc import ABC, abstractmethod


class BaseNotifier(ABC):
    """Base class for notification dispatchers."""

    @abstractmethod
    def notify(self, event: str, **kwargs):
        """Send a notification for the given event."""
        ...


class MultiNotifier(BaseNotifier):
    """Send notifications through multiple notifier backends."""

    def __init__(self, notifiers: list[BaseNotifier]):
        self.notifiers = notifiers

    def notify(self, event: str, **kwargs):
        for n in self.notifiers:
            try:
                n.notify(event, **kwargs)
            except Exception:
                pass  # Never let a notification failure propagate

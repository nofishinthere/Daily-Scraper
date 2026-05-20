"""Console (terminal) notifier."""

from __future__ import annotations

import logging

from notifiers.base import BaseNotifier

logger = logging.getLogger(__name__)


class ConsoleNotifier(BaseNotifier):
    """Logs crawl events to the console."""

    def notify(self, event: str, **kwargs):
        if event == "crawl_completed":
            logger.info("[%s] completed: %d new / %d found",
                        kwargs.get("site_name", "?"),
                        kwargs.get("items_new", 0),
                        kwargs.get("items_found", 0))
        elif event == "crawl_failed":
            logger.error("[%s] failed: %s",
                         kwargs.get("site_name", "?"),
                         kwargs.get("error", "unknown"))
        elif event == "site_structure_changed":
            logger.warning("[%s] site structure may have changed: %s",
                           kwargs.get("site_name", "?"),
                           kwargs.get("detail", ""))

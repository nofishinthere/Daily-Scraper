"""Webhook notifier for sending crawl results to external services."""

from __future__ import annotations

import json
import logging
import urllib.request
from datetime import datetime

from notifiers.base import BaseNotifier

logger = logging.getLogger(__name__)


class WebhookNotifier(BaseNotifier):
    """Sends a POST JSON payload to a configured webhook URL."""

    def __init__(self, url: str, headers: dict | None = None):
        self.url = url
        self.headers = headers or {}

    def notify(self, event: str, **kwargs):
        if not self.url:
            return
        payload = {
            "event": event,
            "timestamp": datetime.now().isoformat(),
            "data": kwargs,
        }
        data = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")

        headers = {"Content-Type": "application/json", **self.headers}
        try:
            req = urllib.request.Request(self.url, data=data, headers=headers, method="POST")
            urllib.request.urlopen(req, timeout=10)
        except Exception as e:
            logger.warning("Webhook notification failed: %s", e)

"""Email notifier for crawl alerts."""

from __future__ import annotations

import json
import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

from notifiers.base import BaseNotifier

logger = logging.getLogger(__name__)


class EmailNotifier(BaseNotifier):
    """Sends email alerts via SMTP."""

    def __init__(self, smtp_host: str, smtp_port: int, smtp_user: str,
                 smtp_password: str, from_addr: str, to_addrs: list[str]):
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.smtp_user = smtp_user
        self.smtp_password = smtp_password
        self.from_addr = from_addr
        self.to_addrs = to_addrs

    def notify(self, event: str, **kwargs):
        if not self.smtp_host or not self.to_addrs:
            return

        site_name = kwargs.get("site_name", "unknown")
        subject = f"[Scraper] {event} — {site_name}"

        if event == "crawl_completed":
            body = f"Site: {site_name}\nNew items: {kwargs.get('items_new', 0)}\nTotal found: {kwargs.get('items_found', 0)}"
        elif event == "crawl_failed":
            body = f"Site: {site_name}\nError: {kwargs.get('error', 'unknown')}"
        else:
            body = json.dumps(kwargs, ensure_ascii=False, default=str)

        msg = MIMEMultipart()
        msg["Subject"] = subject
        msg["From"] = self.from_addr
        msg["To"] = ", ".join(self.to_addrs)
        msg.attach(MIMEText(body, "plain", "utf-8"))

        try:
            with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=15) as smtp:
                smtp.starttls()
                smtp.login(self.smtp_user, self.smtp_password)
                smtp.send_message(msg)
        except Exception as e:
            logger.warning("Email notification failed: %s", e)

"""Cookie persistence and form-based login."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path

from scraper.models import SiteConfig

logger = logging.getLogger(__name__)

COOKIES_DIR = Path("data/cookies")


async def save_cookies(context, site: SiteConfig):
    """Save browser cookies to file using Playwright storage_state."""
    COOKIES_DIR.mkdir(parents=True, exist_ok=True)
    filename = site.auth.cookies_file or f"{site.name}.json"
    filepath = COOKIES_DIR / filename
    storage = await context.storage_state()
    filepath.write_text(json.dumps(storage, indent=2), encoding="utf-8")
    logger.info("Cookies saved for %s to %s", site.name, filepath)


async def load_cookies(context, site: SiteConfig):
    """Load cookies from file into browser context."""
    filename = site.auth.cookies_file or f"{site.name}.json"
    filepath = COOKIES_DIR / filename
    if not filepath.exists():
        logger.warning("Cookie file not found: %s", filepath)
        return
    storage = json.loads(filepath.read_text(encoding="utf-8"))
    await context.add_cookies(storage.get("cookies", []))


async def perform_form_login(page, site: SiteConfig) -> bool:
    """Execute form-based login using configured selectors."""
    auth = site.auth
    prefix = auth.credentials_env_prefix or site.name.upper().replace("-", "_")

    username = os.environ.get(f"{prefix}_USERNAME")
    password = os.environ.get(f"{prefix}_PASSWORD")

    if not username or not password:
        logger.error("Login credentials not set for %s. Set %s_USERNAME and %s_PASSWORD env vars.",
                     site.name, prefix, prefix)
        return False

    await page.goto(auth.login_url, wait_until="domcontentloaded", timeout=15000)
    await page.fill(auth.username_selector, username)
    await page.fill(auth.password_selector, password)
    await page.click(auth.submit_selector)

    try:
        await page.wait_for_url(lambda u: u != auth.login_url, timeout=10000)
        logger.info("Form login successful for %s", site.name)
        await save_cookies(page.context, site)
        return True
    except Exception as e:
        logger.error("Form login failed for %s: %s", site.name, e)
        return False

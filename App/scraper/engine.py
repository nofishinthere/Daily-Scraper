"""Core crawl engine: navigation, extraction, persistence."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from urllib.parse import urljoin

from playwright.async_api import Page

from scraper.anti_detect import create_stealth_context, random_delay
from scraper.config_loader import load_settings
from scraper.dedup import make_fingerprint
from scraper.models import AntiDetectConfig, FieldConfig, SiteConfig
from scraper.pagination import PaginationHandler
from scraper.retry import async_retry
from storage.database import Database

logger = logging.getLogger(__name__)


def _resolve_transform(value: str | None, transform: str | None, base_url: str) -> str | None:
    if value is None:
        return None
    if transform == "absolute_url":
        return urljoin(base_url, value)
    if transform == "strip":
        return value.strip()
    if transform == "lower":
        return value.lower()
    if transform == "strip_currency":
        return value.replace("$", "").replace("¥", "").replace("€", "").strip()
    return value


async def _extract_field(page_or_element, field: FieldConfig, base_url: str) -> str | None:
    """Extract a single field from an element or page."""
    try:
        el = page_or_element
        sel = field.selector
        if sel:
            el = await page_or_element.query_selector(sel)
        if el is None:
            return None

        attr = field.attribute
        if attr in ("text", "innerText"):
            value = await el.inner_text()
        elif attr == "textContent":
            value = await el.text_content()
        elif attr == "html":
            value = await el.inner_html()
        else:
            value = await el.get_attribute(attr)

        return _resolve_transform(value, field.transform, base_url)
    except Exception:
        logger.debug("Failed to extract field %s", field, exc_info=True)
        return None


async def _extract_item(container, fields: dict[str, FieldConfig], base_url: str,
                        dedup_fields: list[str]) -> dict | None:
    """Extract all fields from a container element. Returns None if required fields missing."""
    data = {}
    for name, fcfg in fields.items():
        value = await _extract_field(container, fcfg, base_url)
        if value is None and not fcfg.optional:
            return None
        data[name] = value

    fp_values = [data.get(f, "") or "" for f in dedup_fields]
    data["_fingerprint"] = make_fingerprint(*fp_values)
    return data


async def run_crawl(site: SiteConfig, db: Database) -> dict:
    """Execute a full crawl for one site. Returns result dict."""
    settings = load_settings()
    anti = site.anti_detect if site.anti_detect else AntiDetectConfig()

    site_row = db.get_site_by_name(site.name)
    if site_row is None:
        db.upsert_site(site.name, f"config/sites/{site.name}.yaml", site.enabled)
        site_row = db.get_site_by_name(site.name)

    run_id = db.start_run(site_row["id"])
    items_found = 0
    items_new = 0
    error_msg = None

    browser = None
    try:
        browser, context = await create_stealth_context(anti)
        page = await context.new_page()
        page.set_default_timeout(30000)

        if site.auth and site.auth.type == "cookie":
            from scraper.auth import load_cookies
            await load_cookies(context, site)

        await _goto_with_retry(page, site.url)

        if site.auth and site.auth.type == "form":
            from scraper.auth import perform_form_login
            await perform_form_login(page, site)

        paginator = PaginationHandler(page, site)

        while True:
            if site.selectors:
                containers = await page.query_selector_all(site.selectors.container)
                for container in containers:
                    data = await _extract_item(
                        container, site.selectors.fields, page.url, site.dedup.fields
                    )
                    if data is None:
                        continue

                    items_found += 1
                    fp = data.pop("_fingerprint")
                    title = data.get("title")
                    url = data.get("url")
                    raw = json.dumps(data, ensure_ascii=False)

                    is_new = db.insert_item(site_row["id"], run_id, fp, url, title, raw)
                    if is_new:
                        items_new += 1

                logger.info("[%s] page %d: %d items, %d new",
                            site.name, paginator.current_page, len(containers), items_new)

            if not await paginator.next_page():
                break

            await random_delay(anti.request_delay_min, anti.request_delay_max)

        db.finish_run(run_id, "completed", items_found, items_new)
        status = "completed"

    except Exception as e:
        error_msg = str(e)
        logger.error("[%s] crawl failed: %s", site.name, error_msg)
        db.finish_run(run_id, "failed", items_found, items_new, error_msg)
        status = "failed"

    finally:
        if browser:
            await browser.close()

    return {
        "status": status,
        "items_found": items_found,
        "items_new": items_new,
        "error": error_msg,
    }


@async_retry(max_retries=3, base_delay=1.0, backoff_factor=2.0)
async def _goto_with_retry(page: Page, url: str):
    """Navigate to URL with retry on timeout."""
    await page.goto(url, wait_until="domcontentloaded", timeout=30000)

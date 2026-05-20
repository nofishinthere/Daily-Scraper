"""Visual element selector using Playwright headed browser."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path

from scraper.config_loader import save_site_config
from scraper.models import FieldConfig, PaginationConfig, SelectorsConfig, SiteConfig

logger = logging.getLogger(__name__)

INJECT_JS_PATH = Path(__file__).parent / "inject.js"


def run_selector(url: str):
    """Launch headed browser with visual selector for the given URL."""
    asyncio.run(_run_selector_async(url))


async def _run_selector_async(url: str):
    """Async implementation of the visual selector."""
    from playwright.async_api import async_playwright

    if not INJECT_JS_PATH.exists():
        print(f"[ERROR] inject.js not found at {INJECT_JS_PATH}")
        return

    inject_code = INJECT_JS_PATH.read_text(encoding="utf-8")

    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="msedge", headless=False)
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()

        print(f"\n  Opening: {url}")
        print("  ─────────────────────────────────────────────")
        print("  Hover  → blue dashed outline, preview tooltip")
        print("  Click  → red solid outline, select element")
        print("  Enter  → confirm and save")
        print("  Esc    → cancel")
        print("  ─────────────────────────────────────────────\n")

        result_future: asyncio.Future = asyncio.Future()

        def handle_console(msg):
            text = msg.text
            if not text.startswith("__SCRAPER__:"):
                return
            payload = text[len("__SCRAPER__:"):]

            if payload.startswith("SELECTION:"):
                data = json.loads(payload[len("SELECTION:"):])
                print(f"\n  [SELECTED] {data.get('tag', '?')} — \"{data.get('text', '')[:60]}\"")
                if data.get("container"):
                    c = data["container"]
                    print(f"  [CONTAINER] <{c['tag']}> with ~{c['count']} similar children")
                print(f"  [CANDIDATES]")
                for c in data.get("candidates", [])[:5]:
                    print(f"    [{c['score']:3d}] {c['selector']} ({c['count']} matches)")
                print()

            elif payload.startswith("CONFIRM:"):
                data = json.loads(payload[len("CONFIRM:"):])
                print(f"\n  Confirmed! Generating config...\n")
                result_future.set_result(data)

            elif payload.startswith("CANCEL:"):
                print("\n  Cancelled.")
                result_future.set_result(None)

        page.on("console", handle_console)

        try:
            await page.goto(url, wait_until="networkidle", timeout=30000)
            await asyncio.sleep(1)  # let any post-load JS settle
        except Exception as e:
            print(f"[ERROR] Failed to load page: {e}")
            await browser.close()
            return

        await page.evaluate(inject_code)

        print("  Waiting for selection (Enter to confirm, Esc to cancel)...\n")

        try:
            result = await asyncio.wait_for(result_future, timeout=600)  # 10 min timeout
        except asyncio.TimeoutError:
            print("\n[INFO] Timed out waiting for selection.")
            result = None

        await browser.close()

        if result is None:
            return

        # Build site config from selection
        _build_config_from_selection(url, result)


def _build_config_from_selection(url: str, data: dict):
    """Interactively build a site config from the visual selection data."""
    candidates = data.get("candidates", [])
    container = data.get("container")

    # --- Choose item selector ---
    print("\n  Choose the ITEM selector (best candidate first):")
    for i, c in enumerate(candidates[:5]):
        print(f"  [{i + 1}] {c['selector']}  (score={c['score']}, matches={c['count']})")
    print(f"  [c] Custom (type your own)")

    choice = input("  > ").strip()
    if choice.lower() == "c":
        item_selector = input("  Custom selector: ").strip()
    else:
        try:
            idx = int(choice) - 1
            item_selector = candidates[idx]["selector"]
        except (ValueError, IndexError):
            item_selector = candidates[0]["selector"] if candidates else ""

    # --- Choose container ---
    container_selector = "body"
    if container:
        container_tag = container.get("tag", "div")
        container_cls = container.get("className", "")
        print(f"\n  Container detected: <{container_tag} class='{container_cls}'>")
        use_container = input("  Use container? [Y/n]: ").strip().lower()
        if use_container != "n":
            container_selector = (
                f"{container_tag}.{container_cls.split()[0]}" if container_cls
                else container_tag
            )
            print(f"  Container selector: {container_selector}")

    # --- Enter field selectors ---
    print("\n  Define fields relative to the item. Leave blank to skip.")
    print("  Common: title, url, author, date, summary, price, image")
    fields = {}
    while True:
        name = input("  Field name (or Enter to finish): ").strip()
        if not name:
            break
        sel = input(f"    CSS selector for '{name}' (relative to item): ").strip()
        if not sel:
            continue
        attr = input(f"    Attribute [text/href/src/datetime]: ").strip() or "text"
        optional = input(f"    Optional? [y/N]: ").strip().lower() == "y"
        transform = None
        if attr == "href":
            transform = "absolute_url"
        if attr == "text" and name == "price":
            transform = "strip_currency"
        fields[name] = FieldConfig(
            selector=sel,
            attribute=attr if attr != "text" else "text",
            transform=transform,
            optional=optional,
        )

    if not fields:
        print("[ERROR] At least one field is required.")
        return

    # --- Pagination ---
    print("\n  Pagination:")
    print("    [1] None (single page)")
    print("    [2] Next page button")
    print("    [3] Load more button")
    print("    [4] Infinite scroll")
    page_choice = input("  > ").strip()

    pagination = PaginationConfig()
    if page_choice == "2":
        pagination.type = "next_page"
        pagination.next_selector = input("  'Next page' selector: ").strip()
        pagination.max_pages = int(input("  Max pages [50]: ").strip() or "50")
    elif page_choice == "3":
        pagination.type = "load_more"
        pagination.next_selector = input("  'Load more' selector: ").strip()
        pagination.max_pages = int(input("  Max pages [50]: ").strip() or "50")
    elif page_choice == "4":
        pagination.type = "infinite_scroll"
        pagination.max_pages = int(input("  Max scrolls [50]: ").strip() or "50")

    # --- Schedule ---
    schedule = input("\n  Cron schedule [0 */6 * * *]: ").strip() or "0 */6 * * *"

    # --- Site name ---
    site_name = input("  Site name: ").strip()
    if not site_name:
        from urllib.parse import urlparse
        site_name = urlparse(url).netloc.replace(".", "-")

    # --- Build and save ---
    selectors = SelectorsConfig(container=container_selector, fields=fields)
    site = SiteConfig(
        name=site_name,
        url=url,
        enabled=True,
        schedule=schedule,
        pagination=pagination,
        selectors=selectors,
        dedup=None,  # use default
    )
    site.dedup.fields = ["url"]

    path = save_site_config(site)
    print(f"\n  [OK] Config saved to {path}")
    print(f"  [OK] Run: python run.py crawl {site_name}")
    print(f"  [OK] Add to scheduler: edit config/sites/{site_name}.yaml and restart serve")

"""Pagination strategies for multi-page scraping."""

from __future__ import annotations

import asyncio
import logging

from playwright.async_api import Page, TimeoutError as PlaywrightTimeout

from scraper.models import SiteConfig

logger = logging.getLogger(__name__)


class PaginationHandler:
    """Handles pagination for a site crawl."""

    def __init__(self, page: Page, site: SiteConfig):
        self.page = page
        self.site = site
        self.current_page = 1

    async def next_page(self) -> bool:
        """Advance to next page. Returns False when no more pages."""
        if self.current_page >= self.site.pagination.max_pages:
            return False

        ptype = self.site.pagination.type
        if ptype == "none":
            return False

        if ptype == "next_page":
            return await self._click_next()
        if ptype == "load_more":
            return await self._click_load_more()
        if ptype == "infinite_scroll":
            return await self._scroll_down()

        return False

    async def _click_next(self) -> bool:
        sel = self.site.pagination.next_selector
        if not sel:
            return False
        try:
            btn = await self.page.query_selector(sel)
            if btn is None:
                return False
            # Check if disabled
            disabled = await btn.get_attribute("disabled")
            classes = await btn.get_attribute("class") or ""
            if disabled is not None or "disabled" in classes:
                return False
            await btn.click()
            await self.page.wait_for_load_state("domcontentloaded")
            self.current_page += 1
            await asyncio.sleep(1)
            return True
        except PlaywrightTimeout:
            logger.debug("Next page button not found or timed out")
            return False
        except Exception as e:
            logger.debug("Next page click failed: %s", e)
            return False

    async def _click_load_more(self) -> bool:
        sel = self.site.pagination.next_selector
        if not sel:
            return False
        try:
            btn = await self.page.query_selector(sel)
            if btn is None:
                return False
            await btn.click()
            self.current_page += 1
            await asyncio.sleep(self.site.pagination.scroll_pause)
            return True
        except PlaywrightTimeout:
            return False
        except Exception as e:
            logger.debug("Load more click failed: %s", e)
            return False

    async def _scroll_down(self) -> bool:
        prev_height = await self.page.evaluate("document.body.scrollHeight")
        await self.page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        await asyncio.sleep(self.site.pagination.scroll_pause)
        new_height = await self.page.evaluate("document.body.scrollHeight")
        self.current_page += 1
        return new_height > prev_height

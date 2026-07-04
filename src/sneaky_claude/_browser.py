"""Shared zendriver helper: fetch fully-rendered HTML, bypassing Cloudflare."""

import asyncio
from contextlib import asynccontextmanager

import zendriver as zd


async def _poll_content(page, wait, ready_substr, tries):
    html = await page.get_content()
    for _ in range(tries):
        if len(html) > 2000 and (ready_substr is None or ready_substr in html):
            return html
        await asyncio.sleep(wait)
        html = await page.get_content()
    return html


@asynccontextmanager
async def browser_session(*, headless=True):
    """Start one browser; yield a getter reused across multiple navigations."""
    browser = await zd.start(headless=headless)
    try:
        async def get(url, *, wait=3.0, ready_substr=None, tries=6):
            page = await browser.get(url)
            await asyncio.sleep(wait)
            return await _poll_content(page, wait, ready_substr, tries)

        yield get
    finally:
        await browser.stop()


async def fetch_html(url, *, headless=True, wait=3.0, ready_substr=None, tries=6):
    """One-shot fetch: start a browser, navigate once, return HTML, clean up."""
    async with browser_session(headless=headless) as get:
        return await get(url, wait=wait, ready_substr=ready_substr, tries=tries)

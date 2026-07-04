from __future__ import annotations
import asyncio, os, secrets, sys, tempfile
from dataclasses import dataclass
from pathlib import Path

import httpx
import zendriver as zd

from . import binary
from .extract import cap, to_markdown

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
_CANDIDATES = ["/usr/bin/chromium", "/usr/bin/chromium-browser", "/usr/bin/google-chrome"]

@dataclass
class Result:
    final_url: str
    title: str | None
    status: int | None
    content_type: str | None
    body: str
    truncated: bool
    screenshot: str | None
    is_binary: bool

def upgrade(url: str) -> str:
    return "https://" + url[len("http://"):] if url[:7].lower() == "http://" else url

def resolve_browser() -> str | None:
    env = os.environ.get("SNEAKY_BROWSER_PATH")
    if env and Path(env).exists():
        return env
    return next((c for c in _CANDIDATES if Path(c).exists()), None)

def _dest(dest_dir) -> Path:
    return Path(dest_dir) if dest_dir else Path(tempfile.gettempdir()) / "sneaky-claude"

async def sniff(url: str, timeout: float, *, transport=None):
    async with httpx.AsyncClient(follow_redirects=True, timeout=timeout,
                                 headers={"User-Agent": UA}, transport=transport) as client:
        async with client.stream("GET", url) as resp:
            ct = resp.headers.get("content-type", "")
            need_body = bool(ct) and "text/html" not in ct.lower()
            body = await resp.aread() if need_body else None
            return ct or None, resp.status_code, body, str(resp.url)

async def _navigate(browser, url: str, screenshot: bool, dest_dir, *, interactive=False):
    page = await browser.get(url)
    if interactive:
        # Headed mode: give the human time to solve a CAPTCHA/challenge in the
        # visible window, then capture the resolved page when they hit Enter.
        print("Browser window open — solve any CAPTCHA/challenge, then press Enter here to continue…",
              file=sys.stderr, flush=True)
        await asyncio.to_thread(sys.stdin.readline)
    else:
        await page.sleep(2)
    html = await page.get_content()
    title = await page.evaluate("document.title")
    final_url = await page.evaluate("location.href")
    shot = None
    if screenshot:
        d = _dest(dest_dir); d.mkdir(parents=True, exist_ok=True)
        shot = str(d / f"sneakyfetch-screenshot-{secrets.token_hex(4)}.png")
        await page.save_screenshot(shot, format="png", full_page=True)
    return html, final_url or url, title, shot

def browser_args_for(proxy: str | None) -> list[str] | None:
    return [f"--proxy-server={proxy}"] if proxy else None

async def render(url: str, timeout: float, *, screenshot: bool, dest_dir,
                 proxy: str | None = None, headless: bool = True):
    browser = await zd.start(headless=headless, browser_executable_path=resolve_browser(),
                             browser_args=browser_args_for(proxy))
    try:
        nav = _navigate(browser, url, screenshot, dest_dir, interactive=not headless)
        # Headed mode is a human-paced CAPTCHA session — don't cap it with the
        # navigation timeout; the user decides when they're done (press Enter).
        if headless:
            return await asyncio.wait_for(nav, timeout=timeout)
        return await nav
    finally:
        await browser.stop()

async def fetch(url: str, *, full=False, screenshot=False, raw=False,
                timeout: float = 30.0, dest_dir=None, proxy: str | None = None,
                headless: bool = True) -> Result:
    url = upgrade(url)
    if proxy:
        # Never let the plain-httpx sniff leak the real IP/DNS ahead of a
        # proxied render — skip straight to the browser, through the proxy.
        ct, status, body, final_url = None, None, None, url
    else:
        try:
            ct, status, body, final_url = await sniff(url, timeout)
        except Exception:
            # A blocked/reset plain-httpx sniff must not kill the whole fetch —
            # fall through to the browser render (the case this tool exists for).
            ct, status, body, final_url = None, None, None, url
    if binary.is_binary(ct):
        data = body or b""
        path = binary.persist(data, ct, _dest(dest_dir))
        return Result(final_url, None, status, ct, binary.binary_note(path, ct, len(data)),
                      False, None, True)
    if ct and "text/html" not in ct.lower():           # non-HTML text: pass through
        text = (body or b"").decode("utf-8", "ignore")
        body_text, truncated = cap(text)
        return Result(final_url, None, status, ct, body_text, truncated, None, False)
    html, final_url, title, shot = await render(url, timeout, screenshot=screenshot,
                                                dest_dir=dest_dir, proxy=proxy, headless=headless)
    if raw:
        raw_body, truncated = cap(html)
        return Result(final_url, title, status, ct, raw_body, truncated, shot, False)
    md, truncated = to_markdown(html, full=full)
    return Result(final_url, title, status, ct, md, truncated, shot, False)

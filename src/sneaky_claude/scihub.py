#!/usr/bin/env python3
"""Resolve a DOI to its Sci-Hub PDF URL using zendriver.

Usage:
    ./scihub_fetch.py 10.1016/j.msea.2020.139860
"""

import argparse
import asyncio
import sys
from urllib.parse import urljoin

import zendriver as zd

BASE = "https://sci-hub.mobi/en/"


async def resolve(doi: str, headless: bool = True) -> str | None:
    """Load the Sci-Hub page for `doi` and return the embedded iframe URL."""
    url = urljoin(BASE, doi)
    browser = await zd.start(headless=headless)
    try:
        page = await browser.get(url)

        # Sci-Hub embeds the paper in <iframe title="PDF Viewer" ...>. The page
        # also contains ad and reCAPTCHA iframes, so match the viewer directly
        # and fall back to any iframe whose src looks like a PDF.
        iframe = None
        try:
            iframe = await page.select('iframe[title="PDF Viewer"]', timeout=20)
        except asyncio.TimeoutError:
            iframe = None

        if not iframe:
            iframes = await page.select_all("iframe", timeout=5)
            for candidate in iframes:
                cand_src = candidate.attrs.get("src", "")
                if ".pdf" in cand_src.lower() or candidate.attrs.get("title") == "PDF Viewer":
                    iframe = candidate
                    break

        if not iframe:
            return None

        src = iframe.attrs.get("src") or iframe.attrs.get("original-url")
        if not src:
            return None

        # Sci-Hub often serves protocol-relative or site-relative URLs.
        if src.startswith("//"):
            src = "https:" + src
        elif src.startswith("/"):
            src = urljoin(url, src)

        return src
    finally:
        await browser.stop()


def main() -> int:
    parser = argparse.ArgumentParser(description="Resolve a DOI to its Sci-Hub PDF URL.")
    parser.add_argument("doi", help="DOI to look up, e.g. 10.1016/j.msea.2020.139860")
    parser.add_argument(
        "--no-headless",
        action="store_true",
        help="Run the browser with a visible window (useful for debugging).",
    )
    args = parser.parse_args()

    src = asyncio.run(resolve(args.doi, headless=not args.no_headless))

    if not src:
        print(f"No iframe URL found for DOI: {args.doi}", file=sys.stderr)
        return 1

    print(src)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

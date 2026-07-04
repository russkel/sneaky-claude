#!/usr/bin/env python3
"""Download a paper PDF from Sci-Hub by DOI (drives zendriver, then httpx)."""

import argparse
import asyncio
import re
import sys
from urllib.parse import urljoin

import zendriver as zd

from ._download import download_first_working

BASE = "https://sci-hub.mobi/en/"


def _normalize_doi(doi: str) -> str:
    """Strip a doi.org/dx.doi.org prefix and surrounding slashes/whitespace."""
    d = doi.strip()
    if "doi.org/" in d:
        d = d.split("doi.org/", 1)[1]
    return d.strip().rstrip("/")


def _doi_to_filename(doi: str) -> str:
    """Sanitize a DOI into a .pdf filename (unsafe chars → underscore)."""
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", _normalize_doi(doi))
    return f"{stem}.pdf"


async def resolve(doi: str, *, base: str = BASE, headless: bool = True) -> "str | None":
    """Load the Sci-Hub page for `doi` and return the embedded PDF (iframe) URL."""
    url = urljoin(base, doi)
    browser = await zd.start(headless=headless)
    try:
        page = await browser.get(url)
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
        if src.startswith("//"):
            src = "https:" + src
        elif src.startswith("/"):
            src = urljoin(url, src)
        return src
    finally:
        await browser.stop()


async def _fetch_pdf(doi, out, *, base, timeout, headless):
    pdf_url = await resolve(doi, base=base, headless=headless)
    if not pdf_url:
        return None, None
    path = await download_first_working(
        [pdf_url], out, timeout=timeout,
        fallback_stem=doi.replace("/", "_"), extension="pdf",
        filename=_doi_to_filename(doi),
    )
    return pdf_url, path


def main() -> int:
    parser = argparse.ArgumentParser(description="Download a paper PDF from Sci-Hub by DOI.")
    parser.add_argument("doi", help="DOI, e.g. 10.1016/j.msea.2020.139860")
    parser.add_argument("--out", default=None, help="Output directory or file path")
    parser.add_argument("--timeout", type=int, default=60, help="Download timeout (s)")
    parser.add_argument("--base", default=BASE, help="Sci-Hub base URL (with /en/)")
    parser.add_argument("--no-headless", action="store_true", help="Visible browser (debug)")
    args = parser.parse_args()

    doi = _normalize_doi(args.doi)
    pdf_url, path = asyncio.run(
        _fetch_pdf(doi, args.out, base=args.base, timeout=args.timeout, headless=not args.no_headless)
    )
    if not pdf_url:
        print(f"Sci-Hub has no PDF for DOI: {doi}", file=sys.stderr)
        return 1
    if not path:
        print(f"Failed to download PDF for DOI: {doi} ({pdf_url})", file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

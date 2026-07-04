from __future__ import annotations

import trafilatura
from bs4 import BeautifulSoup
from markdownify import markdownify

CAP = 1_048_576
_MARK = "\n\n[content truncated]"
_NOISE = ["script", "style", "noscript", "iframe"]


def _whole_page(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(_NOISE):
        tag.decompose()
    return markdownify(str(soup), heading_style="ATX").strip()


def _cap(md: str) -> tuple[str, bool]:
    if len(md.encode()) <= CAP:
        return md, False
    truncated = md.encode()[:CAP].decode("utf-8", "ignore")
    return truncated + _MARK, True


def to_markdown(html: str, *, full: bool = False) -> tuple[str, bool]:
    if full:
        return _cap(_whole_page(html))
    md = trafilatura.extract(html, output_format="markdown", include_formatting=True)
    if not md or not md.strip():
        md = _whole_page(html)
    return _cap(md)

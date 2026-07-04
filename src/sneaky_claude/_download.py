"""Shared atomic file downloader used by the annas and scihub CLIs."""

import os
import sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

import httpx


def looks_like_html(content_type, head: bytes) -> bool:
    """True if the response is an HTML page (a blocked/landing page, not a file)."""
    if content_type and "text/html" in content_type.lower():
        return True
    prefix = head[:512].lstrip().lower()
    return (
        prefix.startswith(b"<!doctype")
        or prefix.startswith(b"<html")
        or b"<head" in prefix[:200]
    )


def resolve_out_path(out, filename: str) -> Path:
    """Resolve --out (dir or explicit file) + a derived filename to a target path."""
    if out is None:
        return Path.cwd() / filename
    p = Path(out)
    if p.is_dir() or str(out).endswith("/") or p.suffix == "":
        return p / filename
    return p


def derive_filename(url: str, fallback_stem: str, extension: str | None = None) -> str:
    """Pick a filename: ?filename= param, else the URL's last path segment, else fallback_stem[.ext]."""
    parsed = urlparse(url)
    name = parse_qs(parsed.query).get("filename", [None])[0]
    if name:
        return os.path.basename(name)
    seg = os.path.basename(unquote(parsed.path))
    if seg and "." in seg:
        return seg
    return f"{fallback_stem}.{extension}" if extension else fallback_stem


async def download_first_working(urls, out, *, timeout, fallback_stem, extension=None, filename=None):
    """Try each URL in order; save the first non-HTML 200/206 response atomically.

    `filename` overrides derivation when given; otherwise derive_filename is used.
    Returns the saved Path, or None if every URL fails.
    """
    async with httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client:
        for url in urls:
            tmp = None
            try:
                async with client.stream("GET", url) as resp:
                    if resp.status_code not in (200, 206):
                        continue
                    ctype = resp.headers.get("content-type", "")
                    chunks = resp.aiter_bytes()
                    try:
                        first = await chunks.__anext__()
                    except StopAsyncIteration:
                        first = b""
                    if looks_like_html(ctype, first):
                        continue
                    name = filename or derive_filename(url, fallback_stem, extension)
                    path = resolve_out_path(out, name)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    tmp = path.with_suffix(path.suffix + ".part")
                    with open(tmp, "wb") as f:
                        f.write(first)
                        async for chunk in chunks:
                            f.write(chunk)
                    os.replace(tmp, path)
                    return path
            except (httpx.HTTPError, OSError) as e:
                print(f"skip {url}: {e}", file=sys.stderr)
                if tmp is not None:
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
                continue
    return None

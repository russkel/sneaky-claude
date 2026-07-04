#!/usr/bin/env python3
"""Search Anna's Archive and download results via IPFS (kubo or gateways)."""

import argparse
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlencode, quote_plus, urlparse, parse_qs, unquote

import httpx
from selectolax.parser import HTMLParser

from ._browser import browser_session, fetch_html

DEFAULT_BASE = "https://annas-archive.gl"

_MD5_RE = re.compile(r"([0-9a-fA-F]{32})")
_LANG_RE = re.compile(r"\[([a-z]{2})\]")
_SIZE_RE = re.compile(r"(\d[\d.]*\s?[KMG]B)")
_YEAR_RE = re.compile(r"\b(1[5-9]\d\d|20[0-4]\d)\b")
_IPFS_CID_RE = re.compile(r"/ipfs/([A-Za-z0-9]+)")
# A slow-partner link on the /md5 page, plus the "(...)" label that follows it.
_SLOW_RE = re.compile(
    r'href="(/slow_download/[^"]+)"[^>]*class="js-download-link"[^>]*>[^<]*</a>\s*\(([^)]*)\)',
    re.I,
)
# The "📚 Download now" anchor on a slow-download page → direct partner file URL.
_DL_NOW_RE = re.compile(r'href="(https?://[^"]+)"[^>]*>\s*(?:📚\s*)?Download now', re.I)


def build_search_url(base: str, query: str, page: int, ext: str, lang: str, sort: str) -> str:
    """Build an Anna's Archive search URL matching the site's query params."""
    params = urlencode(
        {
            "index": "",
            "page": page,
            "sort": sort,
            "ext": ext,
            "lang": lang,
            "display": "",
            "q": query,
        },
        quote_via=quote_plus,
    )
    return f"{base}/search?{params}"


def md5_from_arg(arg: str) -> str:
    """Extract a 32-hex md5 from a bare hash or an /md5/<hash> URL."""
    m = _MD5_RE.search(arg)
    if not m:
        raise ValueError(f"No md5 hash found in: {arg!r}")
    return m.group(1).lower()


def derive_filename(gateway_url: str, cid: str, extension: str | None = None) -> str:
    """Pick a filename: the ?filename= param, else the URL's last path segment, else cid[.ext]."""
    parsed = urlparse(gateway_url)
    name = parse_qs(parsed.query).get("filename", [None])[0]
    if name:
        # parse_qs already URL-decoded the value; never allow path separators
        return os.path.basename(name)
    # Partner URLs (e.g. slow-download servers) carry the filename in the last
    # path segment, URL-encoded, with no ?filename= param.
    seg = os.path.basename(unquote(parsed.path))
    if seg and "." in seg:
        return seg
    return f"{cid}.{extension}" if extension else cid


def _strip_comments(html: str) -> str:
    # Anna's lazy-loads some results inside HTML comments; reveal them.
    return html.replace("<!--", "").replace("-->", "")


def parse_search_results(html: str, base: str = DEFAULT_BASE) -> list[dict]:
    """Extract real search result cards (not the decorative marquee ticker)."""
    tree = HTMLParser(_strip_comments(html))
    results: list[dict] = []
    seen: set[str] = set()
    for card in tree.css("div.flex.pt-3.pb-3.border-b"):
        title_a = card.css_first("a.js-vim-focus")
        if not title_a:
            continue
        m = _MD5_RE.search(title_a.attributes.get("href", "") or "")
        if not m:
            continue
        md5 = m.group(1).lower()
        if md5 in seen:
            continue
        seen.add(md5)

        text = card.text(separator=" ", strip=True)
        fn_node = card.css_first("div.font-mono")
        filename = fn_node.text(strip=True) if fn_node else None
        search_links = [a.text(strip=True) for a in card.css('a[href*="/search?q="]')]
        publisher = search_links[1] if len(search_links) > 1 else None

        extension = None
        if filename and "." in filename:
            extension = filename.rsplit(".", 1)[1].lower()

        lang_m = _LANG_RE.search(text)
        size_m = _SIZE_RE.search(text)
        year_m = _YEAR_RE.search(publisher or text)

        results.append(
            {
                "md5": md5,
                "title": title_a.text(strip=True) or None,
                "authors": search_links[0] if search_links else None,
                "publisher": publisher,
                "year": year_m.group(1) if year_m else None,
                "extension": extension,
                "size": size_m.group(1) if size_m else None,
                "language": lang_m.group(1) if lang_m else None,
                "filename": filename,
                "detail_url": f"{base}/md5/{md5}",
                "description": text[:400] or None,
            }
        )
    return results


def parse_ipfs_downloads(html: str) -> dict:
    """Scrape Anna's IPFS-downloads page for CIDs and its ranked gateway URLs."""
    tree = HTMLParser(html)
    gateways: list[str] = []
    seen_gw: set[str] = set()
    for a in tree.css("a"):
        href = a.attributes.get("href", "") or ""
        if href.startswith("http") and "/ipfs/" in href and href not in seen_gw:
            seen_gw.add(href)
            gateways.append(href)

    cids: list[str] = []
    for g in gateways:
        m = _IPFS_CID_RE.search(g)
        if m and m.group(1) not in cids:
            cids.append(m.group(1))
    return {"cids": cids, "gateways": gateways}


def parse_slow_download_paths(html: str, no_waitlist_only: bool = True) -> list[str]:
    """Slow-partner-server download paths from an /md5 page, in listed order.

    Anna's labels each server: '(slightly faster but with waitlist)' vs
    '(no waitlist, but can be very slow)'. When no_waitlist_only, keep only the
    no-waitlist ones.
    """
    paths: list[str] = []
    for m in _SLOW_RE.finditer(html):
        path, label = m.group(1), m.group(2)
        if no_waitlist_only and "no waitlist" not in label.lower():
            continue
        if path not in paths:
            paths.append(path)
    return paths


async def resolve_slow_download_url(slow_url: str) -> "str | None":
    """Load a slow-download page (the browser clears DDoS-Guard and runs its JS)
    and return the direct partner file URL behind its 'Download now' link."""
    html = await fetch_html(slow_url, ready_substr="Download now", wait=4.0, tries=10)
    m = _DL_NOW_RE.search(html)
    return m.group(1) if m else None


async def run_search(query, *, base=DEFAULT_BASE, ext="pdf", lang="en", sort="", max_results=20):
    """Page through Anna's search results, dedup by md5, up to max_results."""
    results: list[dict] = []
    seen: set[str] = set()
    async with browser_session() as get:
        page = 1
        while len(results) < max_results:
            url = build_search_url(base, query, page, ext, lang, sort)
            html = await get(url, ready_substr="js-vim-focus")
            fresh = [r for r in parse_search_results(html, base) if r["md5"] not in seen]
            if not fresh:
                break
            for r in fresh:
                seen.add(r["md5"])
                results.append(r)
            page += 1
    return results[:max_results]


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


def ipfs_available() -> bool:
    return shutil.which("ipfs") is not None


def daemon_running(timeout: int = 5) -> bool:
    try:
        r = subprocess.run(
            ["ipfs", "swarm", "peers"], timeout=timeout, capture_output=True
        )
        return r.returncode == 0
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def _has_user_unit(name: str = "ipfs.service") -> bool:
    try:
        r = subprocess.run(
            ["systemctl", "--user", "list-unit-files", name],
            capture_output=True, text=True, timeout=5,
        )
        return r.returncode == 0 and name in r.stdout
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return False


def ensure_daemon(daemon_timeout: int = 60, autostart: bool = True) -> bool:
    """Ensure the IPFS daemon is up; start it (systemd user unit or `ipfs daemon`)."""
    if daemon_running():
        return True
    if not autostart:
        return False
    if _has_user_unit():
        subprocess.run(
            ["systemctl", "--user", "start", "ipfs.service"],
            capture_output=True, text=True, timeout=15,
        )
    else:
        # self-spawned daemon is intentionally left running afterwards
        subprocess.Popen(
            ["ipfs", "daemon"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    deadline = time.monotonic() + daemon_timeout
    while time.monotonic() < deadline:
        if daemon_running():
            return True
        time.sleep(2)
    return False


def kubo_get(cid: str, target, timeout: int):
    """`ipfs get <cid> -o <target>`; return the path on success, else None."""
    try:
        r = subprocess.run(
            ["ipfs", "get", cid, "-o", str(target)],
            timeout=timeout, capture_output=True, text=True,
        )
    except subprocess.TimeoutExpired:
        return None
    if r.returncode == 0 and Path(target).exists():
        return Path(target)
    return None


async def gateway_download(urls, out, *, timeout, cid, extension=None):
    """Try each gateway URL in order; save the first non-HTML 200/206 response."""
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
                    path = resolve_out_path(out, derive_filename(url, cid, extension))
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


def _gateway_urls_for(cids, override_hosts, scraped):
    """Use scraped Anna's gateways, or build URLs from --gateways hosts × CIDs."""
    if not override_hosts:
        return scraped
    urls = []
    for host in override_hosts:
        host = host.strip().strip("/")
        for cid in cids:
            urls.append(f"https://{host}/ipfs/{cid}")
    return urls


async def run_download(
    target,
    *,
    base=DEFAULT_BASE,
    out=None,
    timeout=8,
    daemon_timeout=60,
    gateways=None,
    use_kubo=True,
    use_slow=True,
    autostart_daemon=True,
    list_only=False,
) -> int:
    md5 = md5_from_arg(target)
    html = await fetch_html(f"{base}/ipfs_downloads/md5:{md5}", ready_substr="/ipfs/")
    info = parse_ipfs_downloads(html)
    cids = info["cids"]
    gw_urls = _gateway_urls_for(cids, gateways, info["gateways"])

    if list_only:
        print(json.dumps({"cids": cids, "gateways": gw_urls}, indent=2))
        return 0

    # derive a target filename from the first gateway URL (if any) for kubo/out
    extension = None
    first_url = gw_urls[0] if gw_urls else ""
    name = derive_filename(first_url, cids[0] if cids else md5, extension)

    # 1. kubo path
    if use_kubo and ipfs_available() and cids:
        if ensure_daemon(daemon_timeout=daemon_timeout, autostart=autostart_daemon):
            dest = resolve_out_path(out, name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            for cid in cids:
                path = kubo_get(cid, dest, timeout=timeout)
                if path:
                    print(path)
                    return 0
        else:
            print("IPFS daemon unavailable; falling back to gateways", file=sys.stderr)

    # 2. IPFS gateway fallback
    if gw_urls:
        path = await gateway_download(
            gw_urls, out, timeout=timeout, cid=cids[0] if cids else md5, extension=extension
        )
        if path:
            print(path)
            return 0

    # 3. Slow-partner-server fallback (no-waitlist servers only). Covers the
    #    no-CID case and the case where every IPFS source failed.
    if use_slow:
        md5_html = await fetch_html(f"{base}/md5/{md5}", ready_substr="js-download-link")
        for path_frag in parse_slow_download_paths(md5_html, no_waitlist_only=True):
            direct = await resolve_slow_download_url(f"{base}{path_frag}")
            if not direct:
                continue
            path = await gateway_download([direct], out, timeout=timeout, cid=md5, extension=extension)
            if path:
                print(path)
                return 0

    print(f"No working source found for md5:{md5}", file=sys.stderr)
    return 1


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="annas-archive-fetch")
    sub = parser.add_subparsers(dest="command", required=True)

    s = sub.add_parser("search", help="Search and print JSON candidates")
    s.add_argument("query", help="Search query")
    s.add_argument("--ext", default="pdf", help="File extension filter (empty to clear)")
    s.add_argument("--lang", default="en", help="Language filter (empty to clear)")
    s.add_argument("--sort", default="", help="Sort order (empty = relevance)")
    s.add_argument("--max-results", type=int, default=20, help="Max results to collect")
    s.add_argument("--base", default=DEFAULT_BASE, help="Anna's Archive mirror base URL")

    d = sub.add_parser("download", help="Download a result (by md5 or /md5 URL)")
    d.add_argument("target", help="md5 hash or /md5/<hash> URL")
    d.add_argument("--out", default=None, help="Output directory or file path")
    d.add_argument("--base", default=DEFAULT_BASE, help="Anna's Archive mirror base URL")
    d.add_argument("--timeout", type=int, default=8, help="Per-attempt timeout (s)")
    d.add_argument("--daemon-timeout", type=int, default=60, help="Daemon startup wait (s)")
    d.add_argument("--gateways", default=None, help="Comma-separated gateway hosts to override")
    d.add_argument("--no-kubo", action="store_true", help="Skip kubo; gateways only")
    d.add_argument("--no-slow", action="store_true", help="Skip the slow-partner-server fallback")
    d.add_argument("--no-daemon-autostart", action="store_true", help="Do not start the daemon")
    d.add_argument("--list", action="store_true", dest="list_only", help="Print CIDs+gateways, do not download")

    return parser


def main() -> int:
    args = build_arg_parser().parse_args()
    if args.command == "search":
        results = asyncio.run(
            run_search(
                args.query,
                base=args.base,
                ext=args.ext,
                lang=args.lang,
                sort=args.sort,
                max_results=args.max_results,
            )
        )
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return 0
    if args.command == "download":
        hosts = args.gateways.split(",") if args.gateways else None
        return asyncio.run(
            run_download(
                args.target,
                base=args.base,
                out=args.out,
                timeout=args.timeout,
                daemon_timeout=args.daemon_timeout,
                gateways=hosts,
                use_kubo=not args.no_kubo,
                use_slow=not args.no_slow,
                autostart_daemon=not args.no_daemon_autostart,
                list_only=args.list_only,
            )
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

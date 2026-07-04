from __future__ import annotations
import argparse, asyncio, json, sys

from . import fetch as _fetch

def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sneaky-fetch",
                                description="Render a URL in Chromium and return Markdown.")
    p.add_argument("url")
    p.add_argument("--full", action="store_true",
                   help="Whole-page conversion (WebFetch parity) instead of main-content extraction")
    p.add_argument("--screenshot", action="store_true", help="Also save a full-page PNG")
    p.add_argument("--raw", action="store_true", help="Emit rendered HTML, no Markdown conversion")
    p.add_argument("--no-headless", action="store_true",
                   help="Show the browser window so you can solve CAPTCHAs; waits for you to "
                        "press Enter before capturing the page (no navigation timeout)")
    p.add_argument("--timeout", type=float, default=30.0)
    p.add_argument("-p", "--proxy", default=None,
                   help="Route the fetch through a proxy, e.g. socks5://127.0.0.1:9050 or "
                        "http://host:port")
    p.add_argument("--json", action="store_true", dest="as_json")
    return p

def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        r = asyncio.run(_fetch.fetch(args.url, full=args.full, screenshot=args.screenshot,
                                     raw=args.raw, timeout=args.timeout, proxy=args.proxy,
                                     headless=not args.no_headless))
    except Exception as e:  # noqa: BLE001 — surface any failure to stderr
        print(f"sneaky-fetch error: {e}", file=sys.stderr)
        return 1
    if args.as_json:
        payload = {
            "final_url": r.final_url, "title": r.title, "status": r.status,
            "content_type": r.content_type, "truncated": r.truncated,
            "screenshot": r.screenshot,
            ("file_note" if r.is_binary else "markdown"): r.body,
        }
        print(json.dumps(payload, indent=2))
        return 0
    header = f"URL: {r.final_url}\nTitle: {r.title or '(none)'}\nStatus: {r.status}"
    if r.screenshot:
        header += f"\nScreenshot: {r.screenshot}"
    print(header + "\n" + "-" * 60 + "\n" + r.body)
    return 0

def run() -> None:  # console-script entry point
    raise SystemExit(main())

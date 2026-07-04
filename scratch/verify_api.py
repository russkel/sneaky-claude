"""Confirm the exact third-party API used by later tasks. Network-touching; run once."""
import asyncio, inspect
import trafilatura, zendriver as zd
from markdownify import markdownify

def check_trafilatura():
    html = "<html><body><article><h1>Hi</h1><p>Body text here.</p></article></body></html>"
    md = trafilatura.extract(html, output_format="markdown")
    print("trafilatura.extract(output_format='markdown') ->", repr(md))
    print("markdownify ->", repr(markdownify(html, heading_style="ATX")))

def print_signatures():
    print("\n--- inspect.signature() dumps (ground truth for docs/API_NOTES.md) ---")
    targets = [
        ("trafilatura.extract", trafilatura.extract),
        ("markdownify.markdownify", markdownify),
        ("zendriver.start", zd.start),
        ("zendriver.Browser.get", zd.Browser.get),
        ("zendriver.Browser.stop", zd.Browser.stop),
        ("zendriver.Tab.get_content", zd.Tab.get_content),
        ("zendriver.Tab.evaluate", zd.Tab.evaluate),
        ("zendriver.Tab.save_screenshot", zd.Tab.save_screenshot),
        ("zendriver.Tab.sleep", zd.Tab.sleep),
    ]
    for name, obj in targets:
        try:
            sig = inspect.signature(obj)
            print(f"{name}{sig}")
        except (TypeError, ValueError) as e:
            print(f"{name}: <could not introspect: {e!r}>")

async def check_zendriver():
    browser = await zd.start(headless=True)
    try:
        page = await browser.get("https://example.com")
        await page.sleep(1)
        html = await page.get_content()
        title = await page.evaluate("document.title")
        href = await page.evaluate("location.href")
        print("get_content len:", len(html), "| title:", title, "| href:", href)
    finally:
        await browser.stop()

if __name__ == "__main__":
    check_trafilatura()
    asyncio.run(check_zendriver())
    print_signatures()

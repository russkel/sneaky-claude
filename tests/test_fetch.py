import os
from pathlib import Path
import httpx
import pytest
from sneaky_claude import fetch as F

def test_upgrade_http_to_https():
    assert F.upgrade("http://x.com/a") == "https://x.com/a"
    assert F.upgrade("https://x.com") == "https://x.com"

def test_resolve_browser_prefers_env(monkeypatch, tmp_path):
    fake = tmp_path / "chrome"; fake.write_text("")
    monkeypatch.setenv("SNEAKY_BROWSER_PATH", str(fake))
    assert F.resolve_browser() == str(fake)

@pytest.mark.asyncio
async def test_fetch_binary_persists_without_browser(monkeypatch, tmp_path):
    async def fake_sniff(url, timeout):
        return "image/png", 200, b"\x89PNG\r\ndata", "https://x.com/i.png"
    monkeypatch.setattr(F, "sniff", fake_sniff)
    async def boom(*a, **k):  # render must NOT be called for binary
        raise AssertionError("render called for binary")
    monkeypatch.setattr(F, "render", boom)
    r = await F.fetch("https://x.com/i.png", dest_dir=tmp_path)
    assert r.is_binary is True
    assert "Binary content (image/png," in r.body
    assert "saved to" in r.body

@pytest.mark.asyncio
async def test_fetch_html_renders_and_converts(monkeypatch, tmp_path):
    async def fake_sniff(url, timeout):
        return "text/html; charset=utf-8", 200, None, "https://x.com"
    async def fake_render(url, timeout, *, screenshot, dest_dir, proxy=None, headless=True):
        return ("<html><body><article><h1>T</h1><p>Hello body.</p></article></body></html>",
                "https://x.com/final", "T", None)
    monkeypatch.setattr(F, "sniff", fake_sniff)
    monkeypatch.setattr(F, "render", fake_render)
    r = await F.fetch("https://x.com", dest_dir=tmp_path)
    assert r.is_binary is False
    assert r.final_url == "https://x.com/final"
    assert "Hello body." in r.body

@pytest.mark.asyncio
async def test_fetch_binary_uses_sniff_final_url_after_redirect(monkeypatch, tmp_path):
    async def fake_sniff(url, timeout):
        return "image/png", 200, b"\x89PNG\r\ndata", "https://x.com/redirected.png"
    monkeypatch.setattr(F, "sniff", fake_sniff)
    async def boom(*a, **k):
        raise AssertionError("render called for binary")
    monkeypatch.setattr(F, "render", boom)
    r = await F.fetch("https://x.com/i.png", dest_dir=tmp_path)
    assert r.final_url == "https://x.com/redirected.png"

@pytest.mark.asyncio
async def test_fetch_non_html_text_passes_through_without_render(monkeypatch, tmp_path):
    async def fake_sniff(url, timeout):
        return "application/json", 200, b'{"a":1}', "https://x.com/final"
    monkeypatch.setattr(F, "sniff", fake_sniff)
    async def boom(*a, **k):  # render must NOT be called for non-HTML text passthrough
        raise AssertionError("render called for non-HTML text")
    monkeypatch.setattr(F, "render", boom)
    r = await F.fetch("https://x.com/data.json", dest_dir=tmp_path)
    assert r.is_binary is False
    assert r.body == '{"a":1}'
    assert r.content_type == "application/json"
    assert r.final_url == "https://x.com/final"

def _mock_transport(content_type: str, body: bytes) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": content_type}, content=body)
    return httpx.MockTransport(handler)

@pytest.mark.asyncio
async def test_fetch_falls_back_to_render_when_sniff_raises(monkeypatch, tmp_path):
    # Bot-protected sites can block/reset the plain-httpx sniff request; that
    # must degrade gracefully to a browser render, not kill the whole fetch.
    async def fake_sniff(url, timeout):
        raise httpx.ConnectError("connection reset")
    async def fake_render(url, timeout, *, screenshot, dest_dir, proxy=None, headless=True):
        return ("<html><body><article><h1>T</h1><p>Rendered body.</p></article></body></html>",
                "https://x.com/final", "T", None)
    monkeypatch.setattr(F, "sniff", fake_sniff)
    monkeypatch.setattr(F, "render", fake_render)
    r = await F.fetch("https://x.com", dest_dir=tmp_path)
    assert r.status is None
    assert r.is_binary is False
    assert "Rendered body." in r.body

@pytest.mark.asyncio
async def test_sniff_does_not_read_body_for_text_html():
    transport = _mock_transport("text/html; charset=utf-8", b"<html>hi</html>")
    ct, status, body, final_url = await F.sniff("https://x.com", 5.0, transport=transport)
    assert ct == "text/html; charset=utf-8"
    assert status == 200
    assert body is None
    assert isinstance(final_url, str)

@pytest.mark.asyncio
async def test_sniff_reads_body_for_json():
    transport = _mock_transport("application/json", b'{"a":1}')
    ct, status, body, final_url = await F.sniff("https://x.com/a.json", 5.0, transport=transport)
    assert ct == "application/json"
    assert status == 200
    assert body == b'{"a":1}'
    assert isinstance(final_url, str)

@pytest.mark.asyncio
async def test_sniff_reads_body_for_image():
    png_bytes = b"\x89PNG\r\ndata"
    transport = _mock_transport("image/png", png_bytes)
    ct, status, body, final_url = await F.sniff("https://x.com/i.png", 5.0, transport=transport)
    assert ct == "image/png"
    assert status == 200
    assert body == png_bytes
    assert isinstance(final_url, str)

@pytest.mark.asyncio
async def test_fetch_forwards_headless_to_render(monkeypatch, tmp_path):
    async def fake_sniff(url, timeout):
        return "text/html; charset=utf-8", 200, None, "https://x.com"
    captured = {}
    async def fake_render(url, timeout, *, screenshot, dest_dir, proxy=None, headless=True):
        captured["headless"] = headless
        return ("<html><body><p>b</p></body></html>", "https://x.com", "T", None)
    monkeypatch.setattr(F, "sniff", fake_sniff)
    monkeypatch.setattr(F, "render", fake_render)
    await F.fetch("https://x.com", dest_dir=tmp_path, headless=False)
    assert captured["headless"] is False
    await F.fetch("https://x.com", dest_dir=tmp_path)  # default
    assert captured["headless"] is True

@pytest.mark.asyncio
async def test_render_forwards_headless_and_interactive(monkeypatch, tmp_path):
    captured = {}
    class FakeBrowser:
        async def stop(self): pass
    async def fake_start(*, headless, browser_executable_path, browser_args):
        captured["headless"] = headless
        return FakeBrowser()
    async def fake_navigate(browser, url, screenshot, dest_dir, *, interactive=False):
        captured["interactive"] = interactive
        return ("<html></html>", url, "T", None)
    monkeypatch.setattr(F.zd, "start", fake_start)
    monkeypatch.setattr(F, "_navigate", fake_navigate)
    await F.render("https://x.com", 30.0, screenshot=False, dest_dir=tmp_path, headless=False)
    assert captured == {"headless": False, "interactive": True}
    await F.render("https://x.com", 30.0, screenshot=False, dest_dir=tmp_path, headless=True)
    assert captured == {"headless": True, "interactive": False}

@pytest.mark.asyncio
async def test_navigate_interactive_waits_for_stdin_instead_of_sleeping(monkeypatch, tmp_path):
    waited = {"stdin": False}
    class FakePage:
        async def get_content(self): return "<html></html>"
        async def evaluate(self, js): return "x"
        async def sleep(self, n): raise AssertionError("must not fixed-sleep in interactive mode")
    class FakeBrowser:
        async def get(self, url): return FakePage()
    def fake_readline():
        waited["stdin"] = True
        return "\n"
    monkeypatch.setattr(F.sys.stdin, "readline", fake_readline)
    await F._navigate(FakeBrowser(), "https://x.com", False, tmp_path, interactive=True)
    assert waited["stdin"] is True

def test_browser_args_for_none_returns_none():
    assert F.browser_args_for(None) is None

def test_browser_args_for_proxy_builds_proxy_server_arg():
    assert F.browser_args_for("socks5://127.0.0.1:9050") == \
        ["--proxy-server=socks5://127.0.0.1:9050"]

@pytest.mark.asyncio
async def test_fetch_skips_sniff_and_renders_through_proxy(monkeypatch, tmp_path):
    # Proxied fetches must never run the plain-httpx sniff — that would leak
    # the real IP/DNS ahead of the proxied browser render.
    async def sniff_must_not_run(url, timeout):
        raise AssertionError("sniff must not run when proxied")
    monkeypatch.setattr(F, "sniff", sniff_must_not_run)
    captured = {}
    async def fake_render(url, timeout, *, screenshot, dest_dir, proxy=None, headless=True):
        captured["proxy"] = proxy
        return ("<html><body><article><h1>T</h1><p>Proxied body.</p></article></body></html>",
                "https://x.com/final", "T", None)
    monkeypatch.setattr(F, "render", fake_render)
    r = await F.fetch("https://x.com", proxy="socks5://127.0.0.1:9050", dest_dir=tmp_path)
    assert captured["proxy"] == "socks5://127.0.0.1:9050"
    assert "Proxied body." in r.body
    assert r.status is None

import os
from pathlib import Path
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
        return "image/png", 200, b"\x89PNG\r\ndata"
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
        return "text/html; charset=utf-8", 200, None
    async def fake_render(url, timeout, *, screenshot, dest_dir):
        return ("<html><body><article><h1>T</h1><p>Hello body.</p></article></body></html>",
                "https://x.com/final", "T", None)
    monkeypatch.setattr(F, "sniff", fake_sniff)
    monkeypatch.setattr(F, "render", fake_render)
    r = await F.fetch("https://x.com", dest_dir=tmp_path)
    assert r.is_binary is False
    assert r.final_url == "https://x.com/final"
    assert "Hello body." in r.body

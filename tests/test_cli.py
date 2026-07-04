import json
from sneaky_claude import cli, fetch as F
from sneaky_claude.fetch import Result

def _fake_result():
    return Result("https://x.com/final", "Title", 200, "text/html",
                  "# Heading\n\nBody.", False, None, False)

def test_cli_prints_header_and_body(monkeypatch, capsys):
    async def fake_fetch(url, **kw): return _fake_result()
    monkeypatch.setattr(F, "fetch", fake_fetch)
    code = cli.main(["https://x.com"])
    out = capsys.readouterr().out
    assert code == 0
    assert "https://x.com/final" in out
    assert "Title" in out
    assert "Body." in out

def test_cli_json_mode(monkeypatch, capsys):
    async def fake_fetch(url, **kw): return _fake_result()
    monkeypatch.setattr(F, "fetch", fake_fetch)
    code = cli.main(["https://x.com", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["final_url"] == "https://x.com/final"
    assert payload["markdown"] == "# Heading\n\nBody."

def test_cli_error_returns_nonzero(monkeypatch, capsys):
    async def boom(url, **kw): raise RuntimeError("nav failed")
    monkeypatch.setattr(F, "fetch", boom)
    code = cli.main(["https://x.com"])
    assert code != 0
    assert "nav failed" in capsys.readouterr().err

def test_cli_json_mode_binary_uses_file_note_key(monkeypatch, capsys):
    def _binary_result():
        return Result("https://x.com/i.png", None, 200, "image/png",
                      "Binary content (image/png, 1.0 KB) saved to /tmp/x.png",
                      False, None, True)
    async def fake_fetch(url, **kw): return _binary_result()
    monkeypatch.setattr(F, "fetch", fake_fetch)
    code = cli.main(["https://x.com/i.png", "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert "file_note" in payload
    assert "markdown" not in payload
    assert payload["file_note"] == "Binary content (image/png, 1.0 KB) saved to /tmp/x.png"

def test_cli_forwards_flags_to_fetch(monkeypatch, capsys):
    captured = {}
    async def fake_fetch(url, **kw):
        captured.update(kw)
        return _fake_result()
    monkeypatch.setattr(F, "fetch", fake_fetch)
    code = cli.main(["https://x.com", "--full", "--raw", "--screenshot", "--timeout", "60"])
    assert code == 0
    assert captured["full"] is True
    assert captured["raw"] is True
    assert captured["screenshot"] is True
    assert captured["timeout"] == 60.0
    assert captured["proxy"] is None

def test_cli_forwards_proxy_flag_to_fetch(monkeypatch, capsys):
    captured = {}
    async def fake_fetch(url, **kw):
        captured.update(kw)
        return _fake_result()
    monkeypatch.setattr(F, "fetch", fake_fetch)
    code = cli.main(["https://x.com", "--proxy", "socks5://127.0.0.1:9050"])
    assert code == 0
    assert captured["proxy"] == "socks5://127.0.0.1:9050"

def test_cli_headless_default_true(monkeypatch, capsys):
    captured = {}
    async def fake_fetch(url, **kw):
        captured.update(kw)
        return _fake_result()
    monkeypatch.setattr(F, "fetch", fake_fetch)
    assert cli.main(["https://x.com"]) == 0
    assert captured["headless"] is True

def test_cli_no_headless_flag_sets_headless_false(monkeypatch, capsys):
    captured = {}
    async def fake_fetch(url, **kw):
        captured.update(kw)
        return _fake_result()
    monkeypatch.setattr(F, "fetch", fake_fetch)
    assert cli.main(["https://x.com", "--no-headless"]) == 0
    assert captured["headless"] is False

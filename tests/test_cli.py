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

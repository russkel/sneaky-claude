from pathlib import Path

from sneaky_claude.extract import _whole_page, cap, to_markdown

FIX = Path(__file__).parent / "fixtures"


def test_default_extracts_main_content_dropping_boilerplate():
    md, truncated = to_markdown((FIX / "article.html").read_text())
    assert "Main Title" in md
    assert "important paragraph" in md
    assert "About Contact" not in md  # nav boilerplate dropped
    assert "Copyright 2026" not in md  # footer dropped
    assert truncated is False


def test_full_mode_strips_only_noise_elements():
    md, _ = to_markdown((FIX / "noisy.html").read_text(), full=True)
    assert "Kept Heading" in md
    assert "Kept paragraph." in md
    assert "var x = 1" not in md  # script stripped
    assert "color:red" not in md  # style stripped
    assert "enable js" not in md  # noscript stripped


def test_fallback_to_whole_page_when_extraction_empty(monkeypatch):
    # Force trafilatura's primary extraction to fail so we exercise the
    # fallback branch specifically, rather than possibly passing via the
    # primary path.
    monkeypatch.setattr("sneaky_claude.extract.trafilatura.extract", lambda *a, **k: None)
    html = "<div><h2>Bare</h2><p>Fragment body.</p></div>"
    md, _ = to_markdown(html)
    assert md == _whole_page(html)


def test_truncation_marker_and_flag():
    # Use full=True so this routes through the fast markdownify-only
    # _whole_page() path instead of trafilatura's expensive heuristics -
    # the cap/truncation behavior being tested is identical either way,
    # but this keeps the test (and the whole suite) fast.
    # Few, larger paragraphs (rather than many tiny ones) keep BeautifulSoup
    # / markdownify parsing overhead low while still comfortably exceeding
    # the byte cap.
    big_html = "<html><body>" + ("<p>" + "word " * 100 + "</p>") * 3000 + "</body></html>"
    md, truncated = to_markdown(big_html, full=True)
    assert truncated is True
    assert len(md.encode()) <= 1_048_576 + len("\n\n[content truncated]")
    assert md.endswith("[content truncated]")


def test_cap_is_public_and_truncates_arbitrary_text():
    # cap() must be usable directly on non-HTML passthrough / raw text, not
    # just on markdown produced by to_markdown() — this exercises that path
    # cheaply without going through fetch()/render().
    small = "hello world"
    body, truncated = cap(small)
    assert body == small
    assert truncated is False

    big = "x" * (1_048_576 + 5000)
    body, truncated = cap(big)
    assert truncated is True
    assert len(body.encode()) <= 1_048_576 + len("\n\n[content truncated]")
    assert body.endswith("[content truncated]")

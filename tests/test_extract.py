from pathlib import Path

from sneaky_claude.extract import to_markdown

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


def test_fallback_to_whole_page_when_extraction_empty():
    # A bare fragment trafilatura won't treat as an article still yields content.
    md, _ = to_markdown("<div><h2>Bare</h2><p>Fragment body.</p></div>")
    assert "Bare" in md and "Fragment body." in md


def test_truncation_marker_and_flag():
    big = "<html><body><article>" + "<p>word</p>" * 200000 + "</article></body></html>"
    md, truncated = to_markdown(big)
    assert truncated is True
    assert len(md.encode()) <= 1_048_576 + len("\n\n[content truncated]")
    assert md.endswith("[content truncated]")

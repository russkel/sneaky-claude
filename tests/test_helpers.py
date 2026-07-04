from pathlib import Path
from sneaky_claude._download import looks_like_html, resolve_out_path
from sneaky_claude.annas import _gateway_urls_for


def test_looks_like_html_by_content_type():
    assert looks_like_html("text/html; charset=utf-8", b"anything")


def test_looks_like_html_by_body():
    assert looks_like_html("application/octet-stream", b"  <!DOCTYPE html><html>")
    assert looks_like_html(None, b"<html><head>")


def test_looks_like_html_false_for_pdf():
    assert not looks_like_html("application/pdf", b"%PDF-1.7\n...")
    assert not looks_like_html(None, b"%PDF-1.7")


def test_resolve_out_path_dir_vs_file(tmp_path):
    # existing directory -> join filename
    assert resolve_out_path(str(tmp_path), "book.pdf") == tmp_path / "book.pdf"
    # explicit file path -> used as-is
    target = tmp_path / "custom.pdf"
    assert resolve_out_path(str(target), "book.pdf") == target
    # None -> cwd / filename
    assert resolve_out_path(None, "book.pdf") == Path.cwd() / "book.pdf"


def test_resolve_out_path_nonexistent_extensionless_dir(tmp_path):
    # non-existent, non-slash-terminated, extension-less path -> treated as a directory
    target = tmp_path / "downloads"
    assert resolve_out_path(str(target), "book.pdf") == target / "book.pdf"


def test_gateway_urls_for_override_builds_hosts_x_cids():
    scraped = ["https://scraped.example/ipfs/CID1"]
    # no override -> returns scraped unchanged
    assert _gateway_urls_for(["CID1"], None, scraped) == scraped
    # override -> hosts x cids, order hosts-then-cids
    out = _gateway_urls_for(["c1", "c2"], ["h1", "h2"], scraped)
    assert out == [
        "https://h1/ipfs/c1", "https://h1/ipfs/c2",
        "https://h2/ipfs/c1", "https://h2/ipfs/c2",
    ]

import pytest
from sneaky_claude.annas import build_search_url, DEFAULT_BASE, md5_from_arg
from sneaky_claude._download import derive_filename


def test_build_search_url_defaults():
    url = build_search_url(DEFAULT_BASE, "marine handbook hydrodynamics", 1, "pdf", "en", "")
    assert url.startswith("https://annas-archive.gl/search?")
    assert "q=marine+handbook+hydrodynamics" in url
    assert "ext=pdf" in url
    assert "lang=en" in url
    assert "page=1" in url


def test_build_search_url_page_and_empty_filters():
    url = build_search_url(DEFAULT_BASE, "x", 3, "", "", "newest")
    assert "page=3" in url
    assert "ext=" in url and "ext=pdf" not in url
    assert "sort=newest" in url


def test_md5_from_bare_and_url():
    h = "46efef633e1a5e6db77cf4c229d3b6f3"
    assert md5_from_arg(h) == h
    assert md5_from_arg(f"https://annas-archive.gl/md5/{h.upper()}") == h


def test_md5_from_arg_rejects_garbage():
    with pytest.raises(ValueError):
        md5_from_arg("not-an-md5")


def test_derive_filename_from_query_param():
    url = "https://ipfs.io/ipfs/CID?filename=Great%20Book%20--%20x.pdf"
    assert derive_filename(url, "CID") == "Great Book -- x.pdf"


def test_derive_filename_fallback():
    assert derive_filename("https://ipfs.io/ipfs/CID", "CID", "pdf") == "CID.pdf"
    assert derive_filename("https://ipfs.io/ipfs/CID", "CID") == "CID"


def test_derive_filename_from_path_segment():
    # A slow-partner URL carries the filename in the last path segment
    # (URL-encoded), with no ?filename= query param.
    url = "https://momot.rs/d3/z/1/g4/lib/Great%20Book%20--%20Author%20--%202011.pdf"
    assert derive_filename(url, "abc123") == "Great Book -- Author -- 2011.pdf"

from pathlib import Path
from sneaky_claude.annas import (
    parse_search_results,
    parse_ipfs_downloads,
    parse_slow_download_paths,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _load(name):
    return (FIXTURES / name).read_text()


def test_parse_search_results_count_excludes_marquee():
    results = parse_search_results(_load("search.html"))
    # 50 real result cards; the decorative marquee ticker must NOT inflate this
    assert len(results) == 50
    assert all(len(r["md5"]) == 32 for r in results)


def test_parse_search_results_target_record():
    results = parse_search_results(_load("search.html"))
    by_md5 = {r["md5"]: r for r in results}
    r = by_md5["46efef633e1a5e6db77cf4c229d3b6f3"]
    assert "Handbook of Marine Craft Hydrodynamics" in r["title"]
    assert "Fossen" in r["authors"]
    assert "John Wiley" in r["publisher"]
    assert r["extension"] == "pdf"
    assert r["size"] == "29.5MB"
    assert r["language"] == "en"
    assert r["detail_url"] == "https://annas-archive.gl/md5/46efef633e1a5e6db77cf4c229d3b6f3"


def test_parse_ipfs_downloads():
    info = parse_ipfs_downloads(_load("ipfs_downloads.html"))
    assert len(info["gateways"]) >= 40
    assert all(g.startswith("http") and "/ipfs/" in g for g in info["gateways"])
    assert "bafykbzaceai4v6lkytcpcd7ldovxm6s2pjfstaeqziqg4qf2pligvozct747w" in info["cids"]
    assert "QmXoRdqcgpHnQGi9xLpEyt7NfJJn2X3hYBKVzqiDq3Xs3j" in info["cids"]


def test_parse_search_results_dedups_same_md5():
    md5 = "a" * 32
    card = f"""
    <div class="flex pt-3 pb-3 border-b">
      <a class="js-vim-focus" href="/md5/{md5}">Duplicate Title</a>
      <div class="font-mono">duplicate.pdf</div>
    </div>
    """
    html = f"<html><body>{card}{card}</body></html>"
    result = [r for r in parse_search_results(html) if r["md5"] == md5]
    assert len(result) == 1


def test_parse_slow_download_paths_no_waitlist_only():
    # The md5 page labels servers #1-#4 as "(... with waitlist)" and
    # #5-#10 as "(no waitlist, ...)". Default keeps only the no-waitlist ones.
    html = _load("md5.html")
    md5 = "ecb62caa99ecc85afd5ca1aaaf7105e4"  # the fixture's record
    no_wait = parse_slow_download_paths(html)
    assert no_wait == [f"/slow_download/{md5}/0/{n}" for n in range(4, 10)]


def test_parse_slow_download_paths_all():
    html = _load("md5.html")
    md5 = "ecb62caa99ecc85afd5ca1aaaf7105e4"
    all_paths = parse_slow_download_paths(html, no_waitlist_only=False)
    assert all_paths == [f"/slow_download/{md5}/0/{n}" for n in range(0, 10)]

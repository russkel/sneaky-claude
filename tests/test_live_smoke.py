import os, pytest
from sneaky_claude.fetch import fetch

pytestmark = pytest.mark.skipif(
    os.environ.get("SNEAKY_LIVE_TESTS") != "1",
    reason="set SNEAKY_LIVE_TESTS=1 to run live network tests",
)

async def test_live_example_com():
    r = await fetch("https://example.com")
    assert r.status == 200
    assert r.is_binary is False
    # NOTE: trafilatura's main-content extraction drops very short <h1>
    # titles (documented gotcha in docs/API_NOTES.md), so "Example Domain"
    # only reliably survives in r.title for this tiny page, not r.body.
    assert r.title == "Example Domain"
    assert "for use in documentation examples" in r.body.lower()

import asyncio
import subprocess

import pytest

from sneaky_claude import annas


# --- kubo_get timeout signaling ---


def test_kubo_get_raises_kubotimeout_on_timeout(monkeypatch, tmp_path):
    def fake_run(*a, **k):
        raise subprocess.TimeoutExpired(cmd="ipfs", timeout=1)

    monkeypatch.setattr(annas.subprocess, "run", fake_run)
    with pytest.raises(annas.KuboTimeout):
        annas.kubo_get("CID", tmp_path / "f.pdf", timeout=1)


def test_kubo_get_returns_none_on_nonzero(monkeypatch, tmp_path):
    class _R:
        returncode = 1

    monkeypatch.setattr(annas.subprocess, "run", lambda *a, **k: _R())
    assert annas.kubo_get("CID", tmp_path / "f.pdf", timeout=1) is None


# --- CLI flag rename: --no-kubo → --no-ipfs ---


def test_no_ipfs_flag_present_and_no_kubo_removed():
    parser = annas.build_arg_parser()
    args = parser.parse_args(["download", "abc", "--no-ipfs"])
    assert args.no_ipfs is True
    with pytest.raises(SystemExit):
        parser.parse_args(["download", "abc", "--no-kubo"])


# --- run_download flow ---


def _wire(monkeypatch, kubo_behavior):
    """Monkeypatch the network/subprocess layer; return a call counter."""
    calls = {"gateway": 0}

    async def fake_fetch_html(url, **k):
        # ipfs_downloads page yields one CID + one gateway; md5 page yields no slow links
        if "ipfs_downloads" in url:
            return '<a href="https://gw.example/ipfs/CID1?filename=x.pdf">g</a>'
        return ""

    async def fake_download_first_working(urls, out, **k):
        calls["gateway"] += 1
        return None

    monkeypatch.setattr(annas, "fetch_html", fake_fetch_html)
    monkeypatch.setattr(annas, "ipfs_available", lambda: True)
    monkeypatch.setattr(annas, "ensure_daemon", lambda **k: True)
    monkeypatch.setattr(annas, "kubo_get", kubo_behavior)
    monkeypatch.setattr(annas, "download_first_working", fake_download_first_working)
    return calls


def test_run_download_skips_gateways_on_kubo_timeout(monkeypatch, tmp_path):
    def kubo_timeout(cid, target, timeout):
        raise annas.KuboTimeout()

    calls = _wire(monkeypatch, kubo_timeout)
    rc = asyncio.run(annas.run_download("a" * 32, out=str(tmp_path)))
    assert calls["gateway"] == 0  # kubo timeout → IPFS gateways skipped
    assert rc == 1  # slow page is empty here, so nothing else succeeds


def test_run_download_tries_gateways_on_kubo_plain_failure(monkeypatch, tmp_path):
    def kubo_fail(cid, target, timeout):
        return None  # ordinary failure, not a timeout

    calls = _wire(monkeypatch, kubo_fail)
    rc = asyncio.run(annas.run_download("a" * 32, out=str(tmp_path)))
    assert calls["gateway"] == 1  # ordinary kubo failure still falls through to gateways
    assert rc == 1


def test_run_download_no_ipfs_skips_kubo_and_gateways(monkeypatch, tmp_path):
    def kubo_should_not_run(cid, target, timeout):
        raise AssertionError("kubo must not run when use_ipfs=False")

    calls = _wire(monkeypatch, kubo_should_not_run)
    rc = asyncio.run(annas.run_download("a" * 32, out=str(tmp_path), use_ipfs=False))
    assert calls["gateway"] == 0  # --no-ipfs skips kubo AND gateways
    assert rc == 1

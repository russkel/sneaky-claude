from pathlib import Path
from sneaky_claude import binary

def test_is_binary_text_and_structured_are_not_binary():
    for ct in ["text/html", "text/plain; charset=utf-8", "application/json",
               "application/ld+json", "application/xml", "image/svg+xml",
               "application/javascript", "application/x-www-form-urlencoded", "", None]:
        assert binary.is_binary(ct) is False, ct

def test_is_binary_true_for_media():
    for ct in ["image/png", "image/jpeg", "application/pdf", "font/woff2",
               "application/octet-stream"]:
        assert binary.is_binary(ct) is True, ct

def test_ext_for_known_and_unknown():
    assert binary.ext_for("image/png") == "png"
    assert binary.ext_for("image/jpeg") == "jpg"
    assert binary.ext_for("application/pdf") == "pdf"
    assert binary.ext_for("application/octet-stream") == "bin"

def test_human_size():
    assert binary.human_size(512) == "512 B"
    assert binary.human_size(49408) == "48.2 KB"

def test_persist_and_note(tmp_path: Path):
    p = binary.persist(b"\x89PNG\r\n", "image/png", tmp_path)
    assert p.exists() and p.suffix == ".png"
    assert p.read_bytes() == b"\x89PNG\r\n"
    note = binary.binary_note(p, "image/png", 6)
    assert note == f"Binary content (image/png, 6 B) saved to {p}"

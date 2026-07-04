from __future__ import annotations
import secrets
from pathlib import Path

_EXT = {
    "image/png": "png", "image/jpeg": "jpg", "image/gif": "gif",
    "image/webp": "webp", "application/pdf": "pdf",
}

def _base(content_type: str | None) -> str:
    if not content_type:
        return ""
    return content_type.split(";", 1)[0].strip().lower()

def is_binary(content_type: str | None) -> bool:
    ct = _base(content_type)
    if not ct:
        return False
    if ct.startswith("text/"):
        return False
    if ct == "application/json" or ct.endswith("+json"):
        return False
    if ct == "application/xml" or ct.endswith("+xml"):
        return False
    if ct.startswith("application/javascript"):
        return False
    if ct == "application/x-www-form-urlencoded":
        return False
    return True

def ext_for(content_type: str | None) -> str:
    return _EXT.get(_base(content_type), "bin")

def human_size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"

def persist(data: bytes, content_type: str | None, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = f"sneakyfetch-{secrets.token_hex(4)}.{ext_for(content_type)}"
    path = dest_dir / name
    path.write_bytes(data)
    return path

def binary_note(path: Path, content_type: str | None, size: int) -> str:
    ct = _base(content_type) or "unknown type"
    return f"Binary content ({ct}, {human_size(size)}) saved to {path}"

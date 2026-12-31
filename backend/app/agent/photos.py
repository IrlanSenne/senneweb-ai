"""Validate and store up to 3 of the client's own photos for the preview.

Same philosophy as agent/logo.py (deterministic, no LLM) and, for validation,
literally the same rules — reused directly from there rather than duplicated.
Unlike a logo, a photo doesn't drive the color palette; it just fills one of
the template's 3 image slots (see preview.py's _template_photos), the rest
falling back to stock niche photos.
"""
from pathlib import Path

from app.agent import logo as L

PHOTOS_DIR = Path(__file__).resolve().parents[2] / "photos"

MAX_PHOTOS = 3


def validate(data: bytes, filename: str) -> tuple[bool, str]:
    return L.validate(data, filename)


def save(thread_id: str, index: int, data: bytes, filename: str) -> Path:
    PHOTOS_DIR.mkdir(exist_ok=True)
    ext = Path(filename or "").suffix.lower() or ".jpg"
    path = PHOTOS_DIR / f"{thread_id}-{index}{ext}"
    path.write_bytes(data)
    return path

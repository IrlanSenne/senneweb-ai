"""Validate an uploaded logo and pull its main brand colors from it.

Deterministic (Pillow only, no LLM — same philosophy as questions.py): a
"logo" upload only needs two things decided reliably — is this a real,
usable image, and what colors does it actually use. An LLM vision call would
be slower, cost money per upload and still need these same checks as a
backstop, so plain image processing does the job.

Flow (wired from main.py's /upload-logo):
    validate(bytes, filename)       -> reject bad uploads with a PT message
    save(thread_id, bytes, filename) -> store it, keyed by conversation
    extract_colors(path)            -> brand colors, most prominent first,
                                        dropped straight into brief["colors"]
                                        (preview.py already turns color names
                                        OR raw hex into a palette — see
                                        _to_hex/_palette there, unchanged)
"""
import colorsys
import io
from pathlib import Path

from PIL import Image, UnidentifiedImageError

LOGO_DIR = Path(__file__).resolve().parents[2] / "logos"

MAX_BYTES = 5 * 1024 * 1024   # 5 MB — a logo file has no business being bigger
MAX_DIM = 6000                 # reject absurd dimensions (likely the wrong file)
MIN_DIM = 16
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def validate(data: bytes, filename: str) -> tuple[bool, str]:
    """(ok, message). message is the PT error to show the client when ok is False."""
    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXT:
        return False, "Formato não suportado. Envie um PNG, JPG ou WEBP."
    if not data:
        return False, "O ficheiro chegou vazio. Tente enviar novamente."
    if len(data) > MAX_BYTES:
        return False, "O ficheiro é demasiado grande (máximo 5 MB)."
    try:
        probe = Image.open(io.BytesIO(data))
        probe.verify()  # structural check only; verify() leaves the handle unusable
    except (UnidentifiedImageError, OSError):
        return False, "Não consegui abrir essa imagem. Tente outro ficheiro."
    img = Image.open(io.BytesIO(data))
    if (
        img.width < MIN_DIM or img.height < MIN_DIM
        or img.width > MAX_DIM or img.height > MAX_DIM
    ):
        return False, "As dimensões dessa imagem não parecem as de um logótipo."
    return True, ""


def save(thread_id: str, data: bytes, filename: str) -> Path:
    LOGO_DIR.mkdir(exist_ok=True)
    ext = Path(filename or "").suffix.lower() or ".png"
    path = LOGO_DIR / f"{thread_id}{ext}"
    path.write_bytes(data)
    return path


def _is_neutral(r: int, g: int, b: int) -> bool:
    """Near-white, near-black or low-saturation grey: almost always the logo's
    background or line-art outline, not an actual brand color."""
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    return s < 0.12 or l > 0.94 or l < 0.06


def extract_colors(path: Path, max_colors: int = 2) -> list[str]:
    """Up to `max_colors` dominant brand colors as hex strings, most prominent
    first — fed straight into brief["colors"] (preview.py reads raw hex, see
    _to_hex). Falls back to one safe color if the logo is pure black/white/grey."""
    img = Image.open(path).convert("RGB")
    img.thumbnail((150, 150))
    quantized = img.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
    palette = quantized.getpalette() or []
    counts = quantized.getcolors() or []
    counts.sort(key=lambda c: c[0], reverse=True)

    out: list[str] = []
    for _count, idx in counts:
        r, g, b = palette[idx * 3: idx * 3 + 3]
        if _is_neutral(r, g, b):
            continue
        out.append("#%02x%02x%02x" % (r, g, b))
        if len(out) >= max_colors:
            break
    return out or ["#1e5fa8"]

"""Photos: checked on upload, then turned upright, resized and stripped of metadata before they go anywhere.

Decoding a phone photo takes a lot of memory, so `pregateste` runs in the background process, not in the web one.
"""
import io
import math

from PIL import Image, ImageOps, UnidentifiedImageError

FORMATE = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp", "HEIF": "heic"}
MAX_MB = 15
# JPEG can be decoded at a reduced size; the other formats need every pixel in memory.
MAX_PIXELI_JPEG = 110_000_000
MAX_PIXELI = 30_000_000
# What the provider actually uses: more than this is scaled down on their side anyway.
MAX_LATURA = 2576
PETIC = 28
MAX_PETICE = 4784


class PozaInvalida(Exception):
    pass


def _deschide(f):
    import pillow_heif

    pillow_heif.register_heif_opener()
    try:
        return Image.open(f, formats=list(FORMATE))
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise PozaInvalida from exc


def extensie(f) -> str:
    """The type from the content, reading only the header. Raises PozaInvalida."""
    f.seek(0)
    im = _deschide(f)
    tip, pixeli = im.format, im.width * im.height
    f.seek(0)
    if pixeli > (MAX_PIXELI_JPEG if tip == "JPEG" else MAX_PIXELI):
        raise PozaInvalida
    return FORMATE[tip]


def tokeni(latime: int, inaltime: int) -> int:
    return math.ceil(latime / PETIC) * math.ceil(inaltime / PETIC)


def _marime(w: int, h: int) -> tuple[int, int]:
    scara = min(1, MAX_LATURA / max(w, h), math.sqrt(MAX_PETICE * PETIC * PETIC / (w * h)))
    marime = (max(1, int(w * scara)), max(1, int(h * scara)))
    while tokeni(*marime) > MAX_PETICE:
        scara *= .99
        marime = (max(1, int(w * scara)), max(1, int(h * scara)))
    return marime


def pregateste(f) -> bytes:
    """A clean JPEG. Only the pixels are copied, so location and other metadata stay behind."""
    im = _deschide(f)
    try:
        if im.format == "JPEG":
            im.draft("RGB", (MAX_LATURA, MAX_LATURA))
        im.thumbnail((MAX_LATURA, MAX_LATURA))
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
            im = im.convert("RGBA")
            fundal = Image.new("RGB", im.size, "white")
            fundal.paste(im, mask=im.getchannel("A"))
            im = fundal
        im = im.convert("RGB").resize(_marime(*im.size))
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise PozaInvalida from exc
    curata = Image.new("RGB", im.size)
    curata.paste(im)
    out = io.BytesIO()
    curata.save(out, "JPEG", quality=88)
    return out.getvalue()


def tokeni_jpeg(continut: bytes) -> int:
    return tokeni(*Image.open(io.BytesIO(continut)).size)

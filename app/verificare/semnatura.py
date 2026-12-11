"""Handwritten signature drawn on screen (finger or stylus), on top of the one-time code.

The owner draws the signature in a box on the page; the browser sends it as a PNG (data URL)
together with the request for the code. The PNG is checked here, kept in the session until the
code is confirmed, and its SHA-256 is folded into the content hash the code is bound to
(`hash_cu_semnatura`). So the signature is covered by the verification's hash chain: replacing
the image afterwards no longer matches the confirmed hash.

Legally this is a *simple electronic signature* (eIDAS art. 3(10)): it shows intent and, with the
code and the audit trail, who signed and when; it is not an advanced or qualified signature.
Only the image is stored (no stroke timing or pressure), so it is not biometric data.
"""
import base64
import binascii
import struct
import zlib

from django.utils.translation import gettext as _

from .models import sha256

PREFIX = "data:image/png;base64,"
MAX_OCTETI = 200 * 1024
MAX_LATIME, MAX_INALTIME = 1600, 800
MIN_LATIME, MIN_INALTIME = 200, 80
MIN_PIXELI_CERNEALA = 150


class SemnaturaInvalida(ValueError):
    pass


def hash_cu_semnatura(hash_continut: str, hash_semnatura: str) -> str:
    """The content hash a signed confirmation is bound to: the document plus the signature image."""
    return sha256(f"{hash_continut}:semnatura:{hash_semnatura}")


def _pixeli_cerneala(png: bytes, latime: int, inaltime: int) -> int:
    """Count non-transparent pixels of an 8-bit RGBA PNG (what a canvas exports), up to the minimum.

    Rows are un-filtered properly (all five PNG filters), so a blank canvas counts as zero.
    Decompression is capped at the size the header announces."""
    idat, poz = b"", 8
    while poz + 8 <= len(png):
        lungime, tip = struct.unpack(">I4s", png[poz:poz + 8])
        if tip == b"IDAT":
            idat += png[poz + 8:poz + 8 + lungime]
        poz += 12 + lungime
    rand = latime * 4
    asteptat = (rand + 1) * inaltime
    d = zlib.decompressobj()
    try:
        brut = d.decompress(idat, asteptat + 1)
    except zlib.error as e:
        raise SemnaturaInvalida(_("Imaginea semnăturii e deteriorată.")) from e
    if len(brut) < asteptat:
        raise SemnaturaInvalida(_("Imaginea semnăturii e deteriorată."))
    anterior = bytearray(rand)
    cerneala = 0
    for y in range(inaltime):
        start = y * (rand + 1)
        filtru, linie = brut[start], bytearray(brut[start + 1:start + 1 + rand])
        if not any(linie) and not any(anterior):
            continue  # blank row after a blank row stays blank under every filter
        for i in range(rand):
            a = linie[i - 4] if i >= 4 else 0
            b = anterior[i]
            c = anterior[i - 4] if i >= 4 else 0
            if filtru == 1:
                linie[i] = (linie[i] + a) & 0xFF
            elif filtru == 2:
                linie[i] = (linie[i] + b) & 0xFF
            elif filtru == 3:
                linie[i] = (linie[i] + ((a + b) >> 1)) & 0xFF
            elif filtru == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                linie[i] = (linie[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 0xFF
            elif filtru != 0:
                raise SemnaturaInvalida(_("Imaginea semnăturii e deteriorată."))
        cerneala += sum(1 for i in range(3, rand, 4) if linie[i])
        if cerneala >= MIN_PIXELI_CERNEALA:
            return cerneala
        anterior = linie
    return cerneala


def din_data_url(valoare: str) -> bytes:
    """Decode and check the PNG sent by the signature pad. Raises SemnaturaInvalida with a user message."""
    valoare = (valoare or "").strip()
    if not valoare:
        raise SemnaturaInvalida(_("Semnează în chenar înainte de a cere codul."))
    if not valoare.startswith(PREFIX) or len(valoare) > MAX_OCTETI * 4 // 3 + len(PREFIX) + 4:
        raise SemnaturaInvalida(_("Semnătura nu a putut fi citită. Încearcă din nou."))
    try:
        png = base64.b64decode(valoare[len(PREFIX):], validate=True)
    except (binascii.Error, ValueError) as e:
        raise SemnaturaInvalida(_("Semnătura nu a putut fi citită. Încearcă din nou.")) from e
    if len(png) < 33 or png[:8] != b"\x89PNG\r\n\x1a\n" or png[12:16] != b"IHDR":
        raise SemnaturaInvalida(_("Semnătura nu a putut fi citită. Încearcă din nou."))
    latime, inaltime, adancime, tip_culoare, _c, _f, intretesere = struct.unpack(">IIBBBBB", png[16:29])
    if (adancime, tip_culoare, intretesere) != (8, 6, 0) or not (
            MIN_LATIME <= latime <= MAX_LATIME and MIN_INALTIME <= inaltime <= MAX_INALTIME):
        raise SemnaturaInvalida(_("Semnătura nu a putut fi citită. Încearcă din nou."))
    if _pixeli_cerneala(png, latime, inaltime) < MIN_PIXELI_CERNEALA:
        raise SemnaturaInvalida(_("Semnătura e prea scurtă. Semnează ca pe hârtie, în tot chenarul."))
    return png


def data_url(png: bytes) -> str:
    return PREFIX + base64.b64encode(png).decode()

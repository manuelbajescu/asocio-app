"""A made-up handwritten signature as an RGBA PNG, for the demo data and the tests (no real signatures)."""
import math
import random
import struct
import zlib


def _png(latime, inaltime, pixeli: bytearray) -> bytes:
    def bucata(tip, date):
        return struct.pack(">I", len(date)) + tip + date + struct.pack(">I", zlib.crc32(tip + date) & 0xFFFFFFFF)
    rand = latime * 4
    brut = b"".join(b"\x00" + bytes(pixeli[y * rand:(y + 1) * rand]) for y in range(inaltime))
    return (b"\x89PNG\r\n\x1a\n" + bucata(b"IHDR", struct.pack(">IIBBBBB", latime, inaltime, 8, 6, 0, 0, 0))
            + bucata(b"IDAT", zlib.compress(brut, 9)) + bucata(b"IEND", b""))


def genereaza(seed=0, latime=600, inaltime=200, gol=False) -> bytes:
    """A scribble that looks like a signature: a few loops along a slanted baseline, in navy ink."""
    pixeli = bytearray(latime * inaltime * 4)
    if not gol:
        r = random.Random(seed)
        bucle = r.randint(5, 9)
        a1, a2, faza = r.uniform(25, 45), r.uniform(8, 18), r.uniform(0, 6.28)
        pasi = 1400
        for i in range(pasi):
            t = i / pasi
            x = 50 + t * (latime - 110) + 18 * math.sin(t * bucle * 2 * math.pi + faza)
            y = inaltime * 0.55 - a1 * math.sin(t * bucle * 2 * math.pi) * (1 - t * 0.4) - a2 * math.sin(t * 3.1) - 20 * t
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    px, py = int(x) + dx, int(y) + dy
                    if 0 <= px < latime and 0 <= py < inaltime:
                        k = (py * latime + px) * 4
                        pixeli[k:k + 4] = b"\x10\x1e\x35\xff"
    return _png(latime, inaltime, pixeli)

import struct
import zlib

from django.test import SimpleTestCase

from . import exemplu_semnatura, semnatura


def _png_filtrat(latime, inaltime, pixeli, filtru):
    """Encode RGBA pixels with one PNG filter type on every row (browsers mix them)."""
    rand = latime * 4
    iesire, anterior = b"", bytes(rand)
    for y in range(inaltime):
        linie = pixeli[y * rand:(y + 1) * rand]
        f = bytearray(rand)
        for i in range(rand):
            a = linie[i - 4] if i >= 4 else 0
            b = anterior[i]
            c = anterior[i - 4] if i >= 4 else 0
            if filtru == 0:
                pred = 0
            elif filtru == 1:
                pred = a
            elif filtru == 2:
                pred = b
            elif filtru == 3:
                pred = (a + b) >> 1
            else:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if pa <= pb and pa <= pc else b if pb <= pc else c
            f[i] = (linie[i] - pred) & 0xFF
        iesire += bytes([filtru]) + bytes(f)
        anterior = linie

    def bucata(tip, date):
        return struct.pack(">I", len(date)) + tip + date + struct.pack(">I", zlib.crc32(tip + date) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + bucata(b"IHDR", struct.pack(">IIBBBBB", latime, inaltime, 8, 6, 0, 0, 0))
            + bucata(b"IDAT", zlib.compress(iesire)) + bucata(b"IEND", b""))


def _pixeli(latime, inaltime, cerneala):
    px = bytearray(latime * inaltime * 4)
    for k in range(cerneala):
        x, y = 20 + k % 160, 30 + (k // 160) * 3
        px[(y * latime + x) * 4:(y * latime + x) * 4 + 4] = b"\x10\x1e\x35\xff"
    return bytes(px)


class ValidareSemnaturaTest(SimpleTestCase):
    def test_toate_filtrele_png(self):
        for filtru in range(5):
            png = _png_filtrat(200, 80, _pixeli(200, 80, 400), filtru)
            self.assertEqual(semnatura.din_data_url(semnatura.data_url(png)), png, filtru)
            gol = _png_filtrat(200, 80, _pixeli(200, 80, 0), filtru)
            with self.assertRaises(semnatura.SemnaturaInvalida):
                semnatura.din_data_url(semnatura.data_url(gol))
            putin = _png_filtrat(200, 80, _pixeli(200, 80, 40), filtru)
            with self.assertRaises(semnatura.SemnaturaInvalida):
                semnatura.din_data_url(semnatura.data_url(putin))

    def test_dimensiuni_si_marime(self):
        mic = exemplu_semnatura.genereaza(latime=100, inaltime=60)
        with self.assertRaises(semnatura.SemnaturaInvalida):
            semnatura.din_data_url(semnatura.data_url(mic))
        with self.assertRaises(semnatura.SemnaturaInvalida):
            semnatura.din_data_url("data:image/png;base64," + "A" * (semnatura.MAX_OCTETI * 2))

    def test_imagine_deteriorata(self):
        png = bytearray(exemplu_semnatura.genereaza(seed=1))
        png[60:80] = b"\x00" * 20
        with self.assertRaises(semnatura.SemnaturaInvalida):
            semnatura.din_data_url(semnatura.data_url(bytes(png)))

    def test_hash_cu_semnatura_depinde_de_amandoua(self):
        h = semnatura.hash_cu_semnatura("a" * 64, "b" * 64)
        self.assertNotEqual(h, semnatura.hash_cu_semnatura("a" * 64, "c" * 64))
        self.assertNotEqual(h, semnatura.hash_cu_semnatura("d" * 64, "b" * 64))

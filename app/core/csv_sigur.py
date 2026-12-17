"""CSV exports that are safe to open in Excel / LibreOffice.

A cell that starts with = + - @ (or a tab / carriage return) is run as a formula by spreadsheet programs.
Exports contain text typed by owners (e.g. free answers in consultations), so such cells get a leading
apostrophe and are shown as plain text (OWASP "CSV injection").
"""
import csv

PERICULOASE = ("=", "+", "-", "@", "\t", "\r")


def celula(valoare):
    if isinstance(valoare, str) and valoare.startswith(PERICULOASE):
        return "'" + valoare
    return valoare


class Scriitor:
    def __init__(self, fisier, **kwargs):
        self._w = csv.writer(fisier, **kwargs)

    def writerow(self, rand):
        return self._w.writerow([celula(v) for v in rand])

    def writerows(self, randuri):
        for r in randuri:
            self.writerow(r)


def writer(fisier, **kwargs):
    return Scriitor(fisier, **kwargs)

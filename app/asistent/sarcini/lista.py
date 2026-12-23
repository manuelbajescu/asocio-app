"""The owners' list, as a task: the reading and the review live in asistent.lista."""
from django.utils.translation import gettext as _, gettext_lazy

from .. import lista
from ..furnizori import EroareFurnizor
from .baza import Sarcina


class ImportProprietari(Sarcina):
    cod, icon = "lista", "oameni"
    titlu = gettext_lazy("Import proprietari")
    descriere = gettext_lazy("Fotografiază lista de pe hârtie, tipărită sau scrisă de mână.")
    recunoastere = "enter in the app a list of apartments and their owners"

    def instructiuni(self):
        return lista.INSTRUCTIUNI

    def indicatii(self):
        return lista.INSTRUCTIUNI

    def schema(self, c):
        return lista.SCHEMA

    def cerere(self, c):
        return lista.CERERE + (f"\n\nWritten by the president, part of the list or about it:\n{c.text}" if c.text else "")

    def curata(self, raspuns, c):
        date = lista.curata(raspuns, c.scara)
        if not raspuns.get("este_lista") or not date["randuri"]:
            raise EroareFurnizor("nu_e_lista")
        if len(raspuns["randuri"]) > lista.MAX_RANDURI:
            raise EroareFurnizor("prea_lunga")
        return date

    def de_verificat(self, c):
        return sum(v["blocat"] for v in lista.analizeaza(c.randuri))

    def rezumat(self, c):
        randuri = lista.analizeaza(c.randuri)
        return [(_("Rânduri citite"), str(len(randuri))),
                (_("De importat"), str(sum(v["de_importat"] for v in randuri))),
                (_("De verificat"), str(sum(v["blocat"] for v in randuri)))]

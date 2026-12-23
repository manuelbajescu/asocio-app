"""Changes to the records: the model lists them, the app finds the apartment or the person, shows old → new and saves
through the same forms as the pages of the apartment and of the person.

The registry is never sent to the provider: matching happens here. Rows: {"scara", "apartament", "persoana", "camp",
"valoare", "variante", "tinta", "inclus"}; "tinta" ("a12", "p7") is the president's choice when several records match.
"""
from decimal import Decimal, InvalidOperation

from django.urls import reverse
from django.utils import formats
from django.utils.translation import gettext as _, gettext_lazy, ngettext

from accounts.telefon import formateaza, normalizeaza
from asociatie import servicii as asociatie
from asociatie.forms import ApartamentForm, PersoanaForm
from asociatie.models import Apartament, Persoana

from ..furnizori import EroareFurnizor
from ..lista import Evidenta
from .baza import (LISTA_TEXTE, MAX_OBSERVATII, OBSERVATII, TEXT, Sarcina, curata_text, lista_de, obiect)

# name for the model → field of the form
APARTAMENT = {"etaj": "etaj", "camere": "nr_camere", "suprafata": "suprafata_utila", "cota_parte": "cota_parte"}
PERSOANA = {"prenume": "prenume", "nume": "nume", "email": "email", "telefon": "telefon"}
CONTACT = ("email", "telefon")
ETICHETE = {
    "etaj": gettext_lazy("Etaj"), "camere": gettext_lazy("Camere"), "suprafata": gettext_lazy("Suprafață (m²)"),
    "cota_parte": gettext_lazy("Cotă-parte (%)"), "prenume": gettext_lazy("Prenume"), "nume": gettext_lazy("Nume"),
    "email": gettext_lazy("E-mail"), "telefon": gettext_lazy("Telefon")}
MAX_RANDURI = 100


def _curata_valoare(camp, v) -> str:
    v = curata_text(v, 254 if camp == "email" else 100)
    if camp == "telefon":
        return normalizeaza(v)[:20]
    if camp == "email":
        return v.lower()
    return v.replace("%", "").strip() if camp in ("suprafata", "cota_parte") else v


def _numar(v: str) -> str:
    """As the form expects it in the page's language."""
    try:
        return formats.localize_input(Decimal(v.replace(",", ".")))
    except InvalidOperation:
        return v


class ActualizareDate(Sarcina):
    cod, icon = "date", "apartamente"
    titlu = gettext_lazy("Actualizare date")
    descriere = gettext_lazy("Un telefon nou, o suprafață corectată: vezi vechi și nou, bifezi ce accepți.")
    exemplu = gettext_lazy("Apartamentul 12: telefonul doamnei Marin e acum 0722 000 112. Apartamentul 15 are 52,30 m².")
    recunoastere = ("change details already in the records of apartments or people (phone, e-mail, name, floor, rooms, "
                    "area, share); not a whole list of new owners")
    INSTRUCTIUNI = """Task: list the changes to be made in the records of apartments and people, one entry per changed \
field, in the order given.
- scara, apartament: where the person or the apartment is, only the name of the staircase and the number.
- persoana: the name of the person as written, for a change about a person; "" for a change about the apartment.
- camp: what changes. valoare: the new value, exactly as written (phones as digits, area and share with a decimal \
comma and no unit, e-mail in lower case).
- variante: 2 to 4 plausible readings if you are not certain of valoare, best first; otherwise empty.

Not possible here, so mention them in observatii instead: a new or former owner, a sale, a tenant, a role in the \
association, a consent, anything about the residents' book (cartea de imobil).
found: false if there is no such change."""

    def schema(self, c):
        return obiect({
            "found": {"type": "boolean"},
            "schimbari": lista_de(obiect({
                "scara": TEXT, "apartament": TEXT, "persoana": TEXT,
                "camp": {"type": "string", "enum": [*APARTAMENT, *PERSOANA]}, "valoare": TEXT, "variante": LISTA_TEXTE})),
            "observatii": OBSERVATII})

    def curata(self, raspuns, c):
        randuri = []
        for r in (raspuns.get("schimbari") or [])[:MAX_RANDURI]:
            camp = r.get("camp")
            valoare = _curata_valoare(camp, r.get("valoare"))
            if camp not in ETICHETE or not valoare:
                continue
            variante = [_curata_valoare(camp, v) for v in r.get("variante") or []]
            variante = list(dict.fromkeys(v for v in variante if v))[:4]
            randuri.append({
                "scara": curata_text(r.get("scara"), 20), "apartament": curata_text(r.get("apartament"), 10),
                "persoana": curata_text(r.get("persoana"), 200), "camp": camp, "valoare": valoare,
                "variante": variante if len(variante) > 1 else [], "tinta": "", "inclus": len(variante) < 2})
        if not raspuns.get("found") or not randuri:
            raise EroareFurnizor("nimic")
        return {"randuri": randuri, "observatii": curata_text(raspuns.get("observatii"), MAX_OBSERVATII)}

    # --- review

    def analizeaza(self, c) -> list[dict]:
        """Match each row, compare, and run the real forms on what is included, so the errors are the app's own."""
        ev, rez, vazute = Evidenta(), [], set()
        for i, r in enumerate(c.randuri):
            camp = r["camp"]
            v = {"i": i, "r": r, "eticheta": ETICHETE[camp], "eroare": "", "tinta": None, "candidati": [], "vechi": "",
                 "nou": formateaza(r["valoare"]) if camp == "telefon" else r["valoare"], "la_fel": False, "cont": False,
                 "url": "", "variante": [(x, formateaza(x) if camp == "telefon" else x) for x in r["variante"]]}
            rez.append(v)
            self._gaseste(r, ev, v)
            t = v["tinta"]
            if t is None:
                continue
            persoana = isinstance(t, Persoana)
            v["url"] = reverse("persoana" if persoana else "apartament", args=[t.pk])
            vechi = getattr(t, (PERSOANA if persoana else APARTAMENT)[camp])
            if persoana:
                v["vechi"] = formateaza(vechi) if camp == "telefon" else vechi
                v["la_fel"] = vechi == r["valoare"]
                v["cont"] = camp in CONTACT and t.utilizator_id is not None
            else:
                v["vechi"] = "" if vechi in (None, "") else str(formats.localize(vechi))
                v["la_fel"] = (self._egal(r["valoare"], vechi) if isinstance(vechi, Decimal)
                               else str(vechi or "") == r["valoare"])
            if v["la_fel"] or v["cont"] or not r["inclus"]:
                continue
            if (type(t), t.pk, camp) in vazute:
                v["eroare"] = _("Aceeași schimbare apare de două ori. Păstreaz-o doar pe cea corectă.")
            vazute.add((type(t), t.pk, camp))
        for form, randuri in self._formulare(rez):
            if form.is_valid():
                continue
            for v in randuri:
                camp = (PERSOANA if isinstance(v["tinta"], Persoana) else APARTAMENT)[v["r"]["camp"]]
                erori = form.errors.get(camp) or form.non_field_errors()
                if not erori and not any(form.errors.get(x) for x in self._campuri(randuri)):
                    erori = [e for lista in form.errors.values() for e in lista]
                v["eroare"] = v["eroare"] or " ".join(erori)
        for v in rez:
            v["de_salvat"] = v["r"]["inclus"] and v["tinta"] is not None and not (v["la_fel"] or v["cont"])
            v["blocat"] = v["r"]["inclus"] and bool(v["eroare"]) and not v["la_fel"]
        return rez

    @staticmethod
    def _egal(text, numar) -> bool:
        try:
            return Decimal(text.replace(",", ".")) == numar
        except InvalidOperation:
            return False

    @staticmethod
    def _campuri(randuri):
        return [(PERSOANA | APARTAMENT)[v["r"]["camp"]] for v in randuri]

    def _gaseste(self, r, ev, v):
        """The record a row is about, or the candidates to choose from."""
        apartamente = ev.cauta_apartament(r["scara"], r["apartament"]) if r["apartament"] else []
        if r["camp"] in APARTAMENT:
            candidati = apartamente
            lipsa = _("Nu găsesc apartamentul în aplicație.") if r["apartament"] else _("Nu scrie despre ce apartament e vorba.")
        else:
            candidati = ev.cauta_persoane(r["persoana"], apartamente if r["apartament"] else None)
            lipsa = _("Nu găsesc persoana în aplicație.")
        if r["tinta"]:
            alesi = [x for x in candidati if _cheie(x) == r["tinta"]]
            candidati = alesi or candidati
        if len(candidati) == 1:
            v["tinta"] = candidati[0]
        elif candidati:
            v["candidati"] = [(_cheie(x), _descrie(x, ev)) for x in candidati[:20]]
            v["eroare"] = _("Se potrivesc mai multe. Alege din listă.")
        else:
            v["eroare"] = lipsa
        if v["tinta"] is not None:
            v["descriere"] = _descrie(v["tinta"], ev)

    def _formulare(self, analiza):
        """One form per record, with all its changes; the other fields keep their current values."""
        grupe = {}
        for v in analiza:
            if v["r"]["inclus"] and v["tinta"] is not None and not (v["la_fel"] or v["cont"]):
                grupe.setdefault((type(v["tinta"]), v["tinta"].pk), []).append(v)
        for (model, pk), randuri in grupe.items():
            campuri, clasa = (PERSOANA, PersoanaForm) if model is Persoana else (APARTAMENT, ApartamentForm)
            obj = model.objects.get(pk=pk)
            form = clasa(instance=obj)
            date = {}
            for n in form.fields:
                x = form[n].value()
                date[n] = formats.localize_input(x) if isinstance(x, Decimal) else "" if x is None else x
            for v in randuri:
                camp = v["r"]["camp"]
                date[campuri[camp]] = _numar(v["r"]["valoare"]) if camp in ("suprafata", "cota_parte") else v["r"]["valoare"]
            form = clasa(date, instance=obj)
            form.contact_vechi = (obj.email, obj.telefon) if model is Persoana else None
            yield form, randuri

    def de_verificat(self, c):
        return sum(v["blocat"] for v in self.analizeaza(c))

    def rezumat(self, c):
        randuri = self.analizeaza(c)
        rez = [(f"{v.get('descriere') or v['r']['persoana'] or v['r']['apartament']}: {v['eticheta']}",
                f"{v['vechi'] or '–'} → {v['nou']}") for v in randuri[:5]]
        return rez + ([("", _("și încă {n}").format(n=len(randuri) - 5))] if len(randuri) > 5 else [])

    def pastreaza(self, c, date):
        for i, r in enumerate(c.randuri):
            if f"r{i}-prezent" not in date:
                continue
            r["inclus"] = f"r{i}-inclus" in date
            if f"r{i}-valoare" in date:
                r["valoare"] = _curata_valoare(r["camp"], date[f"r{i}-valoare"])
            if f"r{i}-tinta" in date:
                r["tinta"] = date[f"r{i}-tinta"][:20]

    def salveaza(self, request, c) -> tuple[str, str]:
        """Each record through its own form. The caller has checked `analizeaza` and holds the transaction."""
        n = 0
        for form, randuri in self._formulare(self.analizeaza(c)):
            if not form.is_valid():
                raise EroareFurnizor("raspuns")
            if form.contact_vechi is not None:
                asociatie.salveaza_persoana(request, form, form.contact_vechi)
            else:
                form.save()
            schimbari = "; ".join(f"{v['eticheta']}: „{v['vechi'] or '–'}” → „{v['nou']}”" for v in randuri
                                  if v["r"]["camp"] not in CONTACT)  # the contact has its own entry
            if schimbari:
                p = form.instance if form.contact_vechi is not None else None
                asociatie.jurnal(request, "persoana" if p else "apartament", f"Modificat: {form.instance}. {schimbari}",
                                 persoana=p)
            n += len(randuri)
        return reverse("apartamente"), ngettext("{n} schimbare salvată.", "{n} schimbări salvate.", n).format(n=n)


def _cheie(x) -> str:
    return f"{'p' if isinstance(x, Persoana) else 'a'}{x.pk}"


def _descrie(x, ev) -> str:
    if isinstance(x, Apartament):
        return str(x)
    apartamente = ", ".join(str(a) for a in ev.ale_persoanei.get(x.pk, []))
    return f"{x} · {apartamente}" if apartamente else str(x)

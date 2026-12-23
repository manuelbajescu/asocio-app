"""Tasks whose draft is one of the app's own forms, filled in: the president reviews that form and saves it through
the same validation and the same operation as when writing it by hand."""
from datetime import date

from django.core.files.base import ContentFile
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.translation import gettext as _, gettext_lazy

from consultari import servicii as consultari
from consultari.forms import ConsultareForm, IntrebareForm
from consultari.models import Consultare, Intrebare
from documente import servicii as documente
from documente.forms import ContinutForm, DocumentForm
from documente.models import Document
from registre import servicii as registre
from registre.forms import CorespondentaForm, EvenimentForm
from registre.models import Corespondenta, EvenimentTehnic
from sedinte import servicii as sedinte
from sedinte.forms import PunctForm, SedintaForm
from sedinte.models import PunctOrdineZi, Sedinta

from ..furnizori import EroareFurnizor
from .baza import (NECLAR, OBSERVATII, Alegere, Bifa, Data, Ora, Sarcina, Text, Variante, curata_note, lista_de, obiect)


class SarcinaFormular(Sarcina):
    CAMPURI: dict = {}
    RANDURI: dict = {}  # fields of the repeated part (agenda items, questions)
    MAX_RANDURI = 20
    FormRand = None
    titlu_randuri = ""
    fara_randuri = ""  # what to do if the request gave none
    buton = gettext_lazy("Salvează în aplicație")
    nota = ""
    poza_atasata = None  # the photo can be kept as the entry's file; True = ticked from the start

    # --- the model's side

    def schema(self, c):
        p = {"found": {"type": "boolean", "description": "true if the request says anything at "
                       "all for such a draft, even if most of it is missing; false only if it is about something else."},
             "campuri": obiect({n: x.schema() for n, x in self.CAMPURI.items()})}
        if self.RANDURI:
            p["randuri"] = lista_de(obiect({n: x.schema() for n, x in self.RANDURI.items()}))
        return obiect({**p, "neclar": NECLAR, "observatii": OBSERVATII})

    def curata(self, raspuns, c):
        campuri = {n: x.curata((raspuns.get("campuri") or {}).get(n)) for n, x in self.CAMPURI.items()}
        randuri = [{n: x.curata(r.get(n)) for n, x in self.RANDURI.items()}
                   for r in (raspuns.get("randuri") or [])[:self.MAX_RANDURI]]
        randuri = [{**r, "inclus": True} for r in randuri if next(iter(r.values()))]
        # A few words are enough ("committee meeting, 12 January, 19:00"): the president fills in the rest. What the
        # president wrote themselves counts even if the model finds it too little.
        completat = randuri or any(campuri[n] for n, x in self.CAMPURI.items() if not isinstance(x, Bifa))
        precis = randuri or any(campuri[n] for n, x in self.CAMPURI.items() if isinstance(x, (Text, Data, Ora)))
        if not (completat if raspuns.get("found") else c.text and precis):
            raise EroareFurnizor("nimic")
        date = {"campuri": campuri, "randuri": randuri, **curata_note(raspuns)}
        date["lipsa"] = [n for n, x in self.CAMPURI.items() if x.cerut and not campuri[n]]
        return date

    def de_verificat(self, c):
        return len(c.date.get("lipsa", [])) + len(c.date.get("neclar", []))

    def rezumat(self, c):
        """The main fields, then the repeated part. A required field that is empty shows as missing."""
        forme, randuri = self.deschide(c)
        campuri, rez = c.date.get("campuri", {}), []
        for n in self.CAMPURI:
            f = next((f for f in forme if n in f.fields), None)
            if f is None or not (campuri.get(n) or n in c.date.get("lipsa", [])) or campuri.get(n) is True:
                continue
            alegeri = dict(getattr(f.fields[n], "choices", None) or [])
            v = str(campuri[n])
            if isinstance(self.CAMPURI[n], Data) and v:
                v = date_format(date.fromisoformat(v), "l, j F Y").lower()
            rez.append((str(f[n].label), str(alegeri.get(v, v))))
        randuri = [next(iter(r.values())) for r in c.randuri if r["inclus"]]
        if randuri:
            rez.insert(4, (str(self.titlu_randuri), "\n".join(f"{i}. {x}" for i, x in enumerate(randuri, 1))))
        return rez[:6]

    # --- the review form

    def formulare(self, date, fisiere, initial):
        """The app's forms for the main part, unprefixed."""
        raise NotImplementedError

    def deschide(self, c, date=None, fisiere=None):
        """Returns (main forms, [(row form, included)]), bound if `date` is given."""
        campuri = c.date.get("campuri", {})
        # Until the first save, an empty answer leaves the form's own default, except where the president must decide.
        initial = campuri if c.date.get("salvat") else {
            n: v for n, v in campuri.items() if v != "" or self.CAMPURI[n].cerut}
        forme = self.formulare(date, fisiere, initial)
        randuri = []
        for i, r in enumerate(c.randuri):
            valori = {n: v for n, v in r.items() if n != "inclus"}
            form, inclus = self.FormRand(date, prefix=f"r{i}", initial=valori), r["inclus"]
            if date is not None:
                inclus = f"r{i}-inclus" in date
                if not inclus:  # left out: keep what is in it, without checking it
                    form = self.FormRand(prefix=f"r{i}", initial=_valori(form))
            randuri.append((form, inclus))
        return forme, randuri

    def pastreaza(self, c, forme, randuri):
        """Keep the edits in the draft, valid or not."""
        c.date["campuri"] = {n: v for f in forme for n, v in _valori(f).items()}
        c.date["randuri"] = [{**_valori(f), "inclus": inclus} for f, inclus in randuri]
        c.date.update(salvat=True, lipsa=[n for n in c.date.get("lipsa", []) if not c.date["campuri"].get(n)])

    def salveaza(self, request, forme, randuri) -> tuple[str, str]:
        """Save the validated forms. Returns (where to go, message)."""
        raise NotImplementedError

    def eticheta(self, forme, camp: str) -> str:
        return next(str(f[camp].label) for f in forme if camp in f.fields)


def _valori(form) -> dict:
    rez = {}
    for n, camp in form.fields.items():
        if camp.widget.needs_multipart_form:
            continue
        v = form[n].value()
        rez[n] = v if isinstance(v, bool) else "" if v is None else str(v)
    return rez


class SedintaNoua(SarcinaFormular):
    cod, icon = "sedinta", "sedinte"
    titlu = gettext_lazy("Ședință nouă")
    descriere = gettext_lazy("Tipul, data, locul și ordinea de zi, dintr-o frază sau din notițe.")
    exemplu = gettext_lazy("Ședință de comitet marți, 12 ianuarie, la 19:00, în sala de la parter, despre lift și deszăpezire.")
    recunoastere = "prepare a new meeting (general assembly or executive committee): date, place, agenda"
    INSTRUCTIUNI = """Task: a new meeting, as a draft. The app convenes it later, when the president decides.
Each distinct subject is one agenda item, in the order given, with a short neutral title. An item is "vot" if something \
is to be approved or decided, "informare" if people are only told something. If the request does not say which, choose \
"informare" and ask in neclar. "Diverse" is a valid item, always "informare"."""
    CAMPURI = {
        "tip": Alegere("comitet = executive committee meeting; ag_ordinara / ag_extraordinara = general assembly of "
                       "the owners, only if the request says which one.", Sedinta.Tip.values, cerut=True),
        "data": Data("The day of the meeting. Resolve relative dates from today; if the weekday and the date do not "
                     "match, use the date and ask in neclar.", cerut=True),
        "ora": Ora("Start time.", cerut=True),
        "locatie": Text("The place, as given.", 200, cerut=True),
        "fizic": Bifa("People can attend in person. true unless the meeting is only online."),
        "online": Bifa("People can attend online; true only if the request says so."),
        "link_online": Text("The link for attending online, exactly as given.", 200),
        "descriere": Text("Information for the people convened, only if the request gives some beyond the agenda.",
                          2000, randuri=True),
    }
    RANDURI = {
        "titlu": Text("Title of the agenda item.", 200),
        "descriere": Text("Details given for this item, otherwise \"\".", 2000, randuri=True),
        "tip": Alegere("vot or informare.", PunctOrdineZi.Tip.values),
    }
    FormRand = PunctForm
    titlu_randuri = gettext_lazy("Ordinea de zi")
    fara_randuri = gettext_lazy("Nu ai scris ce se discută. Adaugi punctele pe pagina ședinței, după ce o salvezi.")
    buton = gettext_lazy("Salvează ședința ca ciornă")
    nota = gettext_lazy("Ședința rămâne ciornă. De convocat o convoci tu, din pagina ei.")

    def formulare(self, date, fisiere, initial):
        return [SedintaForm(date, initial=initial)]

    def salveaza(self, request, forme, randuri):
        s = sedinte.creeaza(request, forme[0])
        for f in randuri:
            sedinte.salveaza_punct(request, s, f, nou=True)
        return reverse("sedinta", args=[s.pk]), _("Ședința a fost creată ca ciornă. Convocarea o trimiți tu, când e gata.")


class DocumentNou(SarcinaFormular):
    cod, icon = "document", "documente"
    titlu = gettext_lazy("Anunț sau document")
    descriere = gettext_lazy("Un anunț pentru proprietari, o informare, textul unui document de pe hârtie.")
    exemplu = gettext_lazy("Anunț: joi, 14 ianuarie, între 9 și 13 se oprește apa caldă pe scara B, pentru înlocuirea unei coloane.")
    recunoastere = "write an announcement, a notice or another document for the owners or the board"
    INSTRUCTIUNI = """Task: a document or an announcement, as a draft. The president publishes it later.
Announcements are short: what, where, when, what people have to do, whom to ask. Do not add a signature, a \
registration number or a date of issue. If the photo shows an existing document to be put in the app, transcribe it \
faithfully instead of rewriting it, and mark illegible places as [neclar]."""
    CAMPURI = {
        "titlu": Text("A clear title of at most 12 words.", 200, cerut=True),
        "categorie": Alegere("anunt for announcements; hotarare only for the text of a decision already adopted.",
                             Document.Categorie.values),
        "emitent": Alegere("Who issues it; presedinte unless the request says otherwise.", Document.Emitent.values),
        "destinatari": Alegere("conducere only if the request says it is just for the board; otherwise proprietari.",
                               Document.Destinatari.values),
        "descriere": Text("One sentence that tells an owner what it is about.", 300),
        "text": Text("The full text. Plain text with paragraphs and simple lists, no Markdown.", 20_000, cerut=True,
                     randuri=True),
    }
    buton = gettext_lazy("Salvează documentul ca ciornă")
    nota = gettext_lazy("Documentul rămâne ciornă, vizibil doar conducerii, până îl publici tu.")

    def formulare(self, date, fisiere, initial):
        return [DocumentForm(date, initial=initial), ContinutForm(date, fisiere, initial=initial)]

    def salveaza(self, request, forme, randuri):
        doc = documente.creeaza(request, *forme)
        return reverse("document", args=[doc.pk]), _("Documentul a fost salvat ca ciornă. Verifică-l, apoi publică-l.")


class ConsultareNoua(SarcinaFormular):
    cod, icon = "consultare", "consultari"
    titlu = gettext_lazy("Consultare")
    descriere = gettext_lazy("Întrebări pentru proprietari, cu variante de răspuns.")
    exemplu = gettext_lazy("Întreabă proprietarii dacă vor camere video la intrare și ce sumă ar plăti: 50, 100 sau 150 de lei.")
    recunoastere = "ask the owners' opinion with a poll (non-binding consultation)"
    INSTRUCTIUNI = """Task: a non-binding consultation of the owners, as a draft. The president opens it later.
Questions are neutral and short, one idea each; the options cover the possible answers without pushing towards one. \
Only the questions the request needs. The title and the context must not suggest that it is a vote."""
    CAMPURI = {
        "titlu": Text("The theme, as a short question or phrase.", 200, cerut=True),
        "descriere": Text("Why the owners are asked, only from the request.", 2000, randuri=True),
        "destinatari": Alegere("conducere only if the request says just the board is asked; otherwise proprietari.",
                               Consultare.Destinatari.values),
        "anonima": Bifa("true only if the request asks for anonymous answers."),
        "termen_zi": Data("Last day for answers, if given."),
    }
    RANDURI = {
        "text": Text("The question.", 300),
        "tip": Alegere("unic = one option, multiplu = several options, text = free answer.", Intrebare.Tip.values),
        "variante": Variante("2 to 12 options; empty for a free answer."),
        "obligatorie": Bifa("true unless the request says the question is optional."),
    }
    FormRand = IntrebareForm
    titlu_randuri = gettext_lazy("Întrebările")
    fara_randuri = gettext_lazy("Nu era scrisă nicio întrebare. Le adaugi pe pagina consultării, după ce o salvezi.")
    buton = gettext_lazy("Salvează consultarea ca ciornă")
    nota = gettext_lazy("Consultarea rămâne ciornă până o deschizi tu. Nu are valoare de vot.")

    def formulare(self, date, fisiere, initial):
        return [ConsultareForm(date, initial=initial)]

    def salveaza(self, request, forme, randuri):
        c = consultari.creeaza(request, forme[0])
        for f in randuri:
            consultari.salveaza_intrebare(f, c)
        return reverse("consultare", args=[c.pk]), _("Consultarea a fost salvată ca ciornă. O deschizi tu, când e gata.")


class CorespondentaNoua(SarcinaFormular):
    cod, icon = "corespondenta", "acord"
    titlu = gettext_lazy("Corespondență")
    descriere = gettext_lazy("O adresă primită sau trimisă, din poză, pentru evidența corespondenței.")
    exemplu = gettext_lazy("Am primit azi o adresă de la primărie despre curățarea fațadei.")
    recunoastere = "record a letter received or sent in the correspondence register"
    INSTRUCTIUNI = """Task: one entry in the association's correspondence record. The app gives the entry its number."""
    CAMPURI = {
        "directie": Alegere("intrare = received by the association, iesire = sent by it.", Corespondenta.Directie.values,
                            cerut=True),
        "data": Data("The day it was received or sent, only if the request says so; not the date printed on the letter.",
                     cerut=True),
        "corespondent": Text("Who sent it (intrare) or who it is addressed to (iesire).", 200, cerut=True),
        "obiect": Text("What it is about, in one sentence, with the sender's own number and date if visible.", 300,
                       cerut=True),
    }
    buton = gettext_lazy("Înregistrează")
    nota = gettext_lazy("La înregistrare primește număr și intră în evidență. O înregistrare nu se șterge, doar se corectează.")
    poza_atasata = True

    def formulare(self, date, fisiere, initial):
        return [CorespondentaForm(date, fisiere, initial=initial)]

    def salveaza(self, request, forme, randuri):
        c = registre.inregistreaza_corespondenta(request, forme[0].cleaned_data)
        return f"{reverse('registre')}?r=cor", _("Înregistrat cu nr. {nr_complet}. Scrie numărul pe document.").format(
            nr_complet=c.nr_complet)


class EvenimentNou(SarcinaFormular):
    cod, icon = "eveniment", "registre"
    titlu = gettext_lazy("Eveniment în cartea tehnică")
    descriere = gettext_lazy("O avarie, o reparație sau o revizie, pentru jurnalul evenimentelor.")
    exemplu = gettext_lazy("Pe 20 decembrie s-a spart o țeavă în subsol, la scara B. A reparat-o instalatorul a doua zi.")
    recunoastere = "record a technical event of the building (failure, repair, inspection, works)"
    INSTRUCTIUNI = """Task: one entry in the event log of the building's technical book. The app gives the entry its \
number. The description is factual: what was found, where, what was done."""
    CAMPURI = {
        "data": Data("The day of the event.", cerut=True),
        "categorie": Alegere("The kind of event: constatare = finding, damage; interventie = repair of common parts; "
                             "lucrare = renovation works; revizie = periodic inspection; expertiza = technical survey; "
                             "modificare_ap = change inside an apartment; altul = other.",
                             EvenimentTehnic.Categorie.values, cerut=True),
        "titlu": Text("The event in a few words.", 200, cerut=True),
        "descriere": Text("The facts, briefly.", 4000, randuri=True),
        "apartament": Text("Number of the apartment, only if the event is about one apartment.", 10),
        "scara": Text("The staircase of that apartment, if given.", 20),
        "executant": Text("Company or person who did the work.", 200),
        "autorizatie": Text("Permit, approval or contract, as given.", 200),
        "stare": Alegere("rezolvat if it was fixed, deschis if it still needs work, inregistrat otherwise.",
                         EvenimentTehnic.Stare.values),
        "data_rezolvare": Data("The day it was fixed."),
        "rezolvare": Text("How it was fixed.", 2000, randuri=True),
    }
    buton = gettext_lazy("Înscrie în jurnal")
    nota = gettext_lazy("La înscriere primește număr. O înscriere nu se șterge; o greșeală se corectează, cu istoric.")
    poza_atasata = False

    def curata(self, raspuns, c):
        from ..lista import Evidenta

        date = super().curata(raspuns, c)
        campuri = date["campuri"]
        ap, scara = campuri["apartament"], campuri.pop("scara")
        campuri["apartament"] = ""
        if ap:
            gasite = Evidenta().cauta_apartament(scara, ap)
            if len(gasite) == 1:
                campuri["apartament"] = str(gasite[0].pk)
            else:
                date["neclar"].append(_("Nu am găsit sigur apartamentul „{ap}”. Alege-l din listă.").format(
                    ap=f"{scara} {ap}".strip()))
        return date

    def formulare(self, date, fisiere, initial):
        return [EvenimentForm(date, fisiere, initial=initial)]

    def salveaza(self, request, forme, randuri):
        ev = registre.inscrie_eveniment(request, forme[0].cleaned_data)
        return reverse("eveniment", args=[ev.pk]), _("Evenimentul a fost înscris în jurnal cu nr. {numar}.").format(
            numar=ev.numar)


def pune_poza(c, form):
    """Keep the draft's photo as the entry's file, if no other file was chosen."""
    if form.cleaned_data.get("fisier"):
        return
    p = c.poze.filter(pregatita=True).first()
    if p:
        with p.fisier.open("rb") as f:
            form.cleaned_data["fisier"] = ContentFile(f.read(), name="poza.jpg")

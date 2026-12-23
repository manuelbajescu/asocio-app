"""Empty the demo instance and repopulate it with fictional showcase data.

All names, addresses and contacts here are made up. The exemplu.ro domain
is used only as a display address: the demo instance never sends
real emails or SMS.
"""
import random
import secrets
import shutil
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from accounts.models import Invitatie, User
from accounts.notify import mesaj_invitatie, simulat
from asistent.demo import asistent_demo
from asociatie.models import (AcordComunicare, Apartament, Asociatie, Eveniment, Mandat, Persoana, Proprietate,
                              Scara)
from asociatie.texte import VERSIUNE_CURENTA, text_acord
from consultari.demo import DemoConsultari
from documente.demo import DemoDocumente
from probleme.demo import sesizari_demo
from registre.demo import DemoRegistre
from sedinte.demo import DemoSedinte
from vot.demo import DemoVot

DEMO_PAROLA = "demo-asocio-2026"
# (email, first name, last name, role, apartment)
CONTURI = [
    ("presedinte@demo.asocio.ro", "Ana", "Popescu", "presedinte", "3"),
    ("comitet@demo.asocio.ro", "Mihai", "Ionescu", "comitet", "22"),
    ("cenzor@demo.asocio.ro", "Elena", "Dumitru", "cenzor", None),  # auditor from outside the association
    ("proprietar@demo.asocio.ro", "Andrei", "Stan", "proprietar", "14"),
]
PRENUME = ["Ion", "Maria", "Gheorghe", "Elena", "Vasile", "Ioana", "Constantin", "Mihaela", "Dan", "Cristina",
           "Alexandru", "Gabriela", "Florin", "Daniela", "Adrian", "Simona", "Marius", "Laura", "Bogdan", "Raluca",
           "Sorin", "Monica", "Cătălin", "Alina", "Radu", "Diana", "Ștefan", "Oana", "Lucian", "Irina"]
NUME = ["Popa", "Radu", "Stoica", "Matei", "Ciobanu", "Rusu", "Munteanu", "Oprea", "Lungu", "Moldovan",
        "Neagu", "Toma", "Barbu", "Ene", "Diaconu", "Nistor", "Florea", "Dobre", "Sima", "Constantinescu",
        "Marin", "Tudor", "Pavel", "Iordache", "Voicu", "Preda", "Căpraru", "Mocanu", "Ilie", "Gavrilă"]


def _pdf_demo(titlu: str) -> bytes:
    """A minimal, valid PDF with one line of text: the fictional "scanned form"."""
    text = titlu.encode("latin-1", "replace").decode("latin-1")
    stream = f"BT /F1 14 Tf 60 760 Td ({text}) Tj 0 -24 Td (Formular fictiv - instanta demo Asocio) Tj ET"
    obiecte = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offs = "%PDF-1.4\n", []
    for i, o in enumerate(obiecte, 1):
        offs.append(len(out.encode("latin-1")))
        out += f"{i} 0 obj\n{o}\nendobj\n"
    xref = len(out.encode("latin-1"))
    out += f"xref\n0 {len(obiecte) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offs)
    out += f"trailer\n<< /Size {len(obiecte) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("latin-1")


class Date:
    """Deterministic generator of fictional data (the same base on every reset).

    `random` is used only to vary the showcase data, not for anything security-related.
    """

    def __init__(self):
        self._rnd = random.Random(7)  # NOSONAR - fictional demo data, no security role
        self.azi = timezone.localdate()

    def intre(self, a, b):
        return self._rnd.randint(a, b)  # NOSONAR - fictional demo data

    def alege(self, lista):
        return self._rnd.choice(lista)  # NOSONAR - fictional demo data

    def amesteca(self, lista):
        self._rnd.shuffle(lista)  # NOSONAR - fictional demo data

    def sansa(self, p):
        return self._rnd.random() < p  # NOSONAR - fictional demo data

    def telefon(self):
        return f"07{self.intre(20, 79)}{self.intre(100000, 999999)}"

    def moment(self, zile_in_urma, ora=10):
        zi = self.azi - timedelta(days=zile_in_urma)
        return timezone.make_aware(datetime.combine(zi, time(ora, self.intre(0, 59))))


def _fara_diacritice(text):
    return text.lower().translate(str.maketrans("ăâîșț", "aaist"))


class Command(BaseCommand):
    help = "Golește baza instanței demo și o repopulează cu date de prezentare."

    def handle(self, *args, **o):
        if not settings.ASOCIO_DEMO:
            raise CommandError("Refuz: comanda rulează doar pe o instanță cu ASOCIO_DEMO=1.")
        call_command("flush", interactive=False, verbosity=0)
        for d in ("acorduri", "sedinte", "documente", "registre", "probleme", "asistent"):
            shutil.rmtree(Path(settings.MEDIA_ROOT) / d, ignore_errors=True)
        self.d = Date()
        self.asociatie()
        ap = self.imobil()
        demo = self.conturi_demo(ap)
        grupe = self.proprietari(ap, demo)
        self.inrolari(grupe)
        self.conducere(demo, grupe)
        self.acorduri(demo, grupe)
        self.jurnal(grupe)
        n_sedinte = DemoSedinte(self.d, self.presedinte, demo, _pdf_demo).creeaza()
        n_documente = DemoDocumente(self.d, self.presedinte, demo, _pdf_demo).creeaza()
        n_sedinte += DemoVot(self.d, self.presedinte, demo, _pdf_demo).creeaza()
        n_locatari = DemoRegistre(self.d, self.presedinte, demo, _pdf_demo).creeaza()
        n_consultari = DemoConsultari(self.d, self.presedinte, demo).creeaza()
        sesizari_demo(self.d, grupe["inrolat"])
        asistent_demo(self.presedinte)
        self.stdout.write(self.style.SUCCESS(
            f"Demo resetat: {Apartament.objects.count()} apartamente, {Persoana.objects.count()} persoane, "
            f"{n_sedinte} ședințe, {n_documente} documente, {n_consultari} consultări, {n_locatari} înscrieri în cartea de imobil, "
            f"{len(CONTURI)} conturi de prezentare cu parola „{DEMO_PAROLA}”."))

    def asociatie(self):
        Asociatie.objects.create(
            pk=1, denumire="Asociația de Proprietari Bloc M7", cif="00000000 (demo)",
            nr_inregistrare="Încheierea nr. 000/2009 a judecătoriei (exemplu)", data_infiintare=date(2009, 4, 21),
            adresa="Aleea Exemplului nr. 7, bl. M7", localitate="București", judet="Sector 3",
            email="contact@exemplu.ro", telefon="0700 000 007",
        )

    def imobil(self):
        """2 staircases × 20 apartments, ground floor + 4 floors; the shares add up to exactly 100%."""
        scari = [Scara.objects.create(denumire="A", ordine=1), Scara.objects.create(denumire="B", ordine=2)]
        tipuri = [(2, Decimal("52.40")), (3, Decimal("68.15")), (3, Decimal("67.90")), (2, Decimal("51.85"))]
        aps = []
        for s_idx, sc in enumerate(scari):
            for i in range(20):
                camere, supr = tipuri[i % 4]
                aps.append(Apartament(scara=sc, numar=str(s_idx * 20 + i + 1), etaj="P" if i < 4 else str(i // 4),
                                      nr_camere=camere, suprafata_utila=supr))
        total = sum(a.suprafata_utila for a in aps)
        for a in aps:
            a.cota_parte = (a.suprafata_utila / total * 100).quantize(Decimal("0.0001"), ROUND_HALF_UP)
        aps[-1].cota_parte += Decimal(100) - sum(a.cota_parte for a in aps)
        for a in aps:
            a.save()
        return {a.numar: a for a in Apartament.objects.all()}

    def conturi_demo(self, ap):
        demo = {}
        for email, prenume, nume, rol, nr in CONTURI:
            u = User(username=email, email=email, first_name=prenume, last_name=nume, rol=rol,
                     last_login=self.d.moment(self.d.intre(0, 3), 9))
            u.set_password(DEMO_PAROLA)
            u.save()
            p = Persoana.objects.create(prenume=prenume, nume=nume, email=email, utilizator=u,
                                        telefon=self.d.telefon())
            if nr:
                Proprietate.objects.create(persoana=p, apartament=ap[nr],
                                           data_inceput=date(2012 + self.d.intre(0, 10), 5, 1),
                                           act_proprietate="Contract de vânzare-cumpărare (exemplu)")
            else:
                p.observatii = "Cenzor din afara asociației: expert contabil (date fictive)"
                p.save()
            demo[rol] = p
        return demo

    def _persoana_noua(self, familie, folosite):
        prenume = self.d.alege(PRENUME)
        while (prenume, familie) in folosite:
            prenume = self.d.alege(PRENUME)
        folosite.add((prenume, familie))
        return Persoana.objects.create(prenume=prenume, nume=familie,
                                       email=f"{_fara_diacritice(prenume)}.{_fara_diacritice(familie)}@exemplu.ro",
                                       telefon=self.d.telefon())

    def proprietari(self, ap, demo):
        """The other owners, split across enrollment states. Apt. 38 has no owner entered."""
        folosite = {(p.prenume, p.nume) for p in demo.values()}
        ocupate = {c[4] for c in CONTURI} | {"38"}
        persoane = []
        for nr, a in ap.items():
            if nr in ocupate:
                continue
            n_prop = 2 if self.d.sansa(0.2) else 1
            familie = self.d.alege(NUME)
            for k in range(n_prop):
                p = self._persoana_noua(familie, folosite)
                Proprietate.objects.create(
                    persoana=p, apartament=a, tip="proprietar" if n_prop == 1 else "coproprietar",
                    cota_detinere="" if n_prop == 1 else "1/2", contact_principal=k == 0,
                    data_inceput=date(2009 + self.d.intre(0, 15), self.d.intre(1, 12), 1))
                persoane.append(p)
        self.d.amesteca(persoane)
        n = len(persoane)
        taieturi = [0, int(n * .55), int(n * .70), int(n * .77), int(n * .92), n]
        nume_grupe = ["inrolat", "invitat", "expirata", "neinvitat", "fara_contact"]
        grupe = {g: persoane[taieturi[i]:taieturi[i + 1]] for i, g in enumerate(nume_grupe)}
        for p in grupe["fara_contact"]:
            p.email = p.telefon = ""
            p.save()
        for p in grupe["neinvitat"][::2]:  # some only have a phone number
            p.email = ""
            p.save()
        return grupe

    def _invitatie(self, p, zile, valida=True, folosita=None):
        inv, token = Invitatie.creeaza(persoana=p, nume=p.nume_complet, email=p.email, telefon=p.telefon,
                                       canal="email" if p.email else "sms",
                                       apartament=p.proprietati.first().apartament.numar, utilizator=folosita)
        creata = self.d.moment(zile, 19)
        if inv.email or inv.telefon:
            simulat(**mesaj_invitatie(inv, token), creat_la=creata, scop="inrolare", persoana=p)
        expira = creata + timedelta(days=14) if valida or folosita else self.d.moment(zile - 14, 19)
        Invitatie.objects.filter(pk=inv.pk).update(
            creata_la=creata, expira_la=expira, folosita_la=self.d.moment(zile - 1, 20) if folosita else None)

    def inrolari(self, grupe):
        for p in grupe["inrolat"]:
            u = User(username=f"demo-{p.pk}", email=p.email, telefon=p.telefon or None, first_name=p.prenume,
                     last_name=p.nume, rol="proprietar")
            u.set_password(secrets.token_urlsafe(24))  # fictional account: nobody knows the password
            u.save()
            p.utilizator = u
            p.save()
            self._invitatie(p, self.d.intre(8, 25), folosita=u)
        for p in grupe["invitat"]:
            self._invitatie(p, self.d.intre(1, 10))
        for p in grupe["expirata"]:
            self._invitatie(p, self.d.intre(20, 30), valida=False)

    def conducere(self, demo, grupe):
        Mandat.objects.create(persoana=grupe["inrolat"][0], rol="presedinte", data_inceput=date(2021, 3, 10),
                              data_sfarsit=date(2025, 3, 15), hotarare="Hotărârea AG nr. 2 din 10.03.2021")
        hot = "Hotărârea AG nr. 3 din 15.03.2025"
        for p, rol in [(demo["presedinte"], "presedinte"), (demo["comitet"], "comitet"),
                       (grupe["inrolat"][1], "comitet"), (demo["cenzor"], "cenzor")]:
            Mandat.objects.create(persoana=p, rol=rol, data_inceput=date(2025, 3, 15), hotarare=hot)

    def _acord(self, p, canal, mod, zile, retras=None):
        contact = p.email if canal == "email" else p.telefon
        a = AcordComunicare(persoana=p, canal=canal, contact=contact, versiune_text=VERSIUNE_CURENTA,
                            text=text_acord(Asociatie.curenta().denumire, canal, contact), mod=mod,
                            acordat_la=self.d.moment(zile, 20),
                            inregistrat_de=self.presedinte if mod == "hartie" else p.utilizator)
        if mod == "hartie":
            a.data_semnarii = self.d.azi - timedelta(days=zile + 1)
            a.document.save(f"acord-{p.pk}-{canal}.pdf",
                            ContentFile(_pdf_demo(f"Acord {canal} - {p.nume_complet}")), save=False)
        if retras:
            a.retras_la = self.d.moment(retras, 21)
            a.motiv_retragere, a.retras_de = "Retras de proprietar din aplicație.", p.utilizator
        a.save()
        Eveniment.objects.create(cand=a.acordat_la, utilizator=a.inregistrat_de, actiune="acord_dat", persoana=p,
                                 descriere=f"{p.nume_complet} a dat acordul pentru {a.get_canal_display()} "
                                           f"({'pe hârtie' if mod == 'hartie' else 'în aplicație'})")

    def acorduri(self, demo, grupe):
        """The proprietar@ account has no consent, so visitors can try the code flow."""
        self.presedinte = demo["presedinte"].utilizator
        self._acord(demo["presedinte"], "email", "aplicatie", 20)
        self._acord(demo["comitet"], "email", "aplicatie", 18)
        self._acord(demo["comitet"], "sms", "aplicatie", 18)
        self._acord(demo["cenzor"], "email", "aplicatie", 15)
        for i, p in enumerate(grupe["inrolat"]):
            if i % 5 == 4:
                continue  # no consent
            self._acord(p, "email", "aplicatie", self.d.intre(1, 14), retras=1 if i == 3 else None)
            if i % 3 == 0 and p.telefon:
                self._acord(p, "sms", "aplicatie", self.d.intre(1, 14))
        for p in grupe["neinvitat"][1::2][:3]:  # signed on paper at the door, not enrolled yet
            self._acord(p, "email", "hartie", self.d.intre(2, 9))

    def jurnal(self, grupe):
        for zile, text in [(25, "Import CSV: 40 apartamente noi, proprietarii scărilor A și B"),
                           (24, "Datele asociației au fost actualizate"),
                           (12, f"Au fost trimise {len(grupe['inrolat']) + len(grupe['invitat'])} invitații de înrolare"),
                           (2, "Mandat de membru în comitetul executiv confirmat")]:
            Eveniment.objects.create(cand=self.d.moment(zile, 18), utilizator=self.presedinte, actiune="demo",
                                     descriere=text)
        for p in grupe["inrolat"][:8]:
            Eveniment.objects.create(cand=self.d.moment(self.d.intre(0, 6), 8), utilizator=p.utilizator,
                                     actiune="inrolare", persoana=p, descriere=f"{p.nume_complet} și-a activat contul")
        Eveniment.objects.filter(cand__gt=timezone.now()).update(cand=timezone.now())

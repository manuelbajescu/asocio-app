"""Fictional registers of the demo instance (called from `reset_demo`, after meetings, documents and votes).

Everything is made up: names, addresses, ID series and numbers. The "ZZ" series is not used by any
real ID card. At the end, the register chain is reordered chronologically and recomputed,
because the demo meetings move the minutes' dates into the past after publication.
"""
from datetime import date, datetime, time, timedelta

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import F, Max
from django.utils import timezone

from asociatie.models import Apartament, Proprietate
from sedinte.models import Hotarare

from .models import (Corespondenta, DateCladire, DocumentTehnic, EvenimentTehnic, InscriereImobil,
                     Inregistrare, Operatie, instantaneu_hotarare, ref_hotarare)

ADRESA = "București, Aleea Exemplului nr. 7, bl. M7"
ALTE_ADRESE = ["Brașov, Str. Exemplului nr. 5 (exemplu)", "Iași, Str. Modelului nr. 12 (exemplu)",
               "Constanța, Bd. Demonstrației nr. 3 (exemplu)", "Ploiești, Str. Fictivă nr. 8 (exemplu)"]
PRENUME_FAMILIE = ["Matei", "Sara", "Luca", "Ilinca", "Tudor", "Ana-Maria", "Vlad", "Ioana", "Petru", "Elisa"]


class DemoRegistre:
    def __init__(self, d, presedinte_user, demo, pdf):
        self.d, self.demo, self.pdf, self.user = d, demo, pdf, presedinte_user
        self.comitet = demo["comitet"].utilizator

    def _moment(self, zi, ora=18):
        return timezone.make_aware(datetime.combine(zi, time(ora, self.d.intre(0, 59))))

    def _marcaj(self):
        return Operatie.objects.aggregate(m=Max("nr"))["m"] or 0

    def _la(self, marcaj, moment):
        Operatie.objects.filter(nr__gt=marcaj).update(la=moment)

    def _fisier(self, obj, camp, nume, titlu):
        getattr(obj, camp).save(nume, ContentFile(self.pdf(titlu)), save=False)

    # --- technical book ---------------------------------------------------------------
    def cladire(self):
        m = self._marcaj()
        DateCladire.curente().corecteaza({
            "an_constructie": 1979, "regim_inaltime": "P+4", "structura": "Diafragme din beton armat monolit, "
            "planșee din beton armat", "suprafata_construita": "3250.00",
            "proiectant": "Institut de proiectare (exemplu)", "constructor": "Întreprindere de construcții (exemplu)",
            "autorizatie": "Autorizația de construire nr. 000/1977 (exemplu)", "data_receptie": date(1979, 11, 20),
            "loc_pastrare": "Originalul s-a pierdut; reconstituită parțial în 2019, la biroul asociației",
            "observatii": "Blocul a fost anvelopat termic în 2021.",
        }, "Completarea datelor clădirii la reconstituirea cărții tehnice", self.user, tip=Operatie.Tip.DATE)
        self._la(m, self._moment(date(2019, 7, 1)))
        for capitol, titlu, zi, unde, cu_fisier in [
            ("A", "Planuri de arhitectură și de rezistență (copii)", None, "Arhiva asociației, dulapul din birou", False),
            ("C", "Procesul-verbal de recepție la terminarea lucrărilor (copie)", date(1979, 11, 20),
             "Arhiva asociației", True),
            ("D", "Raport de expertiză tehnică privind riscul seismic", date(2019, 6, 10), "Original la președinte",
             True),
            ("D", "Procesul-verbal de recepție a lucrărilor de anvelopare", date(2021, 11, 30), "Original la președinte",
             True),
        ]:
            m = self._marcaj()
            doc = DocumentTehnic(capitol=capitol, titlu=titlu, data=zi, unde=unde, adaugat_de=self.user)
            if cu_fisier:
                self._fisier(doc, "fisier", f"carte-tehnica-{capitol}-{DocumentTehnic.objects.count() + 1}.pdf", titlu)
            doc.save()
            doc.consemneaza_inscrierea(utilizator=self.user)
            self._la(m, self._moment(date(2019, 7, 2) if not zi or zi.year < 2021 else zi + timedelta(days=5)))

    def evenimente(self):
        azi = self.d.azi
        decizie = Hotarare.objects.filter(tip="decizie_comitet", numar=1).first()
        ap22 = Apartament.objects.filter(numar="22").first()
        lista = [
            (date(2019, 6, 10), "expertiza", "Expertiză tehnică privind riscul seismic",
             "Clădirea a fost încadrată în clasa de risc seismic RsIII (exemplu).", {"executant": "Expert tehnic atestat (exemplu)"}, "inregistrat", None),
            (date(2021, 9, 20), "lucrare", "Reabilitarea termică (anvelopare) a blocului",
             "Termoizolație pe fațade și terasă, înlocuirea tâmplăriei de pe casa scării.",
             {"executant": "Firma de construcții (exemplu) SRL",
              "autorizatie": "Autorizația de construire nr. 000/2021 (exemplu)"}, "rezolvat", date(2021, 11, 30)),
            (date(2023, 4, 12), "revizie", "Revizia instalației de utilizare gaze naturale, părți comune",
             "", {"executant": "Operator autorizat (exemplu)"}, "rezolvat", date(2023, 4, 12)),
            (date(2024, 2, 3), "constatare", "Fisură în tencuiala casei scării B, etajul 3",
             "Fisură orizontală de aproximativ 1,5 m, fără deplasări vizibile.", {}, "deschis", None),
            (date(2025, 5, 15), "modificare_ap", "Modificare interioară ap. 22, cu autorizație",
             "Desființarea unui perete despărțitor neportant între bucătărie și sufragerie. Comunicată de "
             "proprietar (art. 37), cu acordul vecinilor și autorizație.",
             {"apartament": ap22, "autorizatie": "Autorizația de construire nr. 000/2025 (exemplu)"}, "inregistrat", None),
            (date(2025, 10, 2), "interventie", "Înlocuirea coloanei de apă rece, scara A", "",
             {"executant": "Instalații (exemplu) SRL"}, "rezolvat", date(2025, 10, 4)),
            (date(2026, 4, 20), "revizie", "Verificarea hidranților interiori", "",
             {"executant": "Firmă autorizată PSI (exemplu)"}, "rezolvat", date(2026, 4, 20)),
            (azi - timedelta(days=60), "constatare", "Infiltrații la acoperiș, scara A",
             "Pete de umezeală în apartamentele de la etajul 4, după ploile din octombrie. Constatare a comitetului, "
             "cu fotografii.", {"hotarare": decizie}, "deschis", None),
            (azi - timedelta(days=21), "interventie", "Desfundarea canalizării din subsol, scara B", "",
             {"executant": "Intervenții rapide (exemplu)"}, "rezolvat", azi - timedelta(days=21)),
        ]
        for zi, cat, titlu, descriere, extra, stare, rezolvat in lista:
            m = self._marcaj()
            user = self.comitet if cat == "constatare" else self.user
            ev = EvenimentTehnic.adauga(utilizator=user, data=zi, categorie=cat, titlu=titlu, descriere=descriere,
                                        stare="deschis" if stare == "rezolvat" else stare, **extra)
            EvenimentTehnic.objects.filter(pk=ev.pk).update(creat_la=self._moment(zi, 20))
            if "fotografii" in descriere:
                m2 = self._marcaj()
                self._fisier(ev, "fisier", f"eveniment-{ev.numar}.pdf", f"Fotografii - {titlu}")
                ev.save(update_fields=["fisier"])
                Operatie.consemneaza("teh", ev.ref, Operatie.Tip.DATE, {
                    "inainte": {"fisier": ""}, "dupa": {"fisier": ev.fisier.name}}, utilizator=user,
                    motiv="Fișier atașat la înscriere")
                self._la(m2, self._moment(zi, 21))
            self._la(m, self._moment(zi, 20))
            if stare == "rezolvat":
                m = self._marcaj()
                ev.corecteaza({"stare": "rezolvat", "data_rezolvare": rezolvat,
                               "rezolvare": "Lucrare recepționată de comitet, fără observații."},
                              "Lucrarea s-a încheiat", self.user)
                self._la(m, self._moment(rezolvat, 21))
        # A visible correction: the crack on staircase B, repaired and reclassified.
        ev = EvenimentTehnic.objects.get(titlu__startswith="Fisură")
        m = self._marcaj()
        ev.corecteaza({"titlu": "Fisură în tencuiala casei scării B, etajul 2"}, "Etajul a fost trecut greșit la "
                      "înscriere", self.user)
        self._la(m, self._moment(date(2024, 2, 5)))
        m = self._marcaj()
        ev.corecteaza({"stare": "rezolvat", "data_rezolvare": date(2024, 3, 15),
                       "rezolvare": "Expertul a confirmat că fisura e doar în tencuială; s-a refăcut tencuiala."},
                      "Reparație încheiată", self.user)
        self._la(m, self._moment(date(2024, 3, 15)))

    # --- residents' book -------------------------------------------------------------
    def _inscrie(self, ap, nume, prenume, mutare, fel="domiciliu", domiciliu=None, act="CI", plecare=None):
        m = self._marcaj()
        i = InscriereImobil.objects.create(
            apartament=ap, nume=nume, prenume=prenume, act_tip=act,
            act_serie="" if act == "P" else "ZZ",
            act_numar=f"9{self.d.intre(10000, 99999)}" if act != "P" else f"X{self.d.intre(1000000, 9999999)}",
            data_mutare=mutare, fel_adresa=fel,
            domiciliu_act=domiciliu or f"{ADRESA}, sc. {ap.scara.denumire}, ap. {ap.numar}", inregistrat_de=self.user)
        i.consemneaza_inscrierea(utilizator=self.user)
        self._la(m, self._moment(mutare + timedelta(days=self.d.intre(2, 20)), 19))
        InscriereImobil.objects.filter(pk=i.pk).update(creata_la=self._moment(mutare + timedelta(days=3), 19))
        if plecare:
            m = self._marcaj()
            i.corecteaza({"data_plecare": plecare}, "Mutare (plecare) din imobil", self.user, tip=Operatie.Tip.PLECARE)
            self._la(m, self._moment(plecare + timedelta(days=self.d.intre(1, 10)), 19))
        return i

    def _familie(self, ap, familie, mutare, n):
        for _ in range(n):
            prenume = self.d.alege(PRENUME_FAMILIE)
            plecare = None
            if self.d.sansa(0.12):
                plecare = mutare + timedelta(days=self.d.intre(400, 3000))
            sosire = mutare + timedelta(days=self.d.intre(0, 900))
            if plecare and (plecare >= self.d.azi or plecare <= sosire):
                plecare = None  # never leave before moving in
            self._inscrie(ap, familie, prenume, sosire, plecare=plecare)

    def _resedinta(self, ap):
        zi = self.d.azi - timedelta(days=self.d.intre(30, 400))
        if ap.numar == "14":
            self._inscrie(ap, "Novak", "Petra", zi, fel="resedinta", act="P", domiciliu="Praga, Cehia (exemplu)")
        else:
            self._inscrie(ap, self.d.alege(["Albu", "Croitoru", "Pop", "Enache"]), self.d.alege(PRENUME_FAMILIE),
                          zi, fel="resedinta", domiciliu=self.d.alege(ALTE_ADRESE))

    def _pagina(self, ap, proprietari):
        mutare = min(p.data_inceput for p in proprietari)
        demo = ap.numar == "14"  # the demo owner's page, with every case
        if demo:
            self._inscrie(ap, "Vasilescu", "Dorin", date(2008, 6, 1), plecare=mutare - timedelta(days=30))
        for p in proprietari:
            self._inscrie(ap, p.persoana.nume, p.persoana.prenume, p.data_inceput)
        self._familie(ap, proprietari[0].persoana.nume, mutare, 2 if demo else self.d.intre(0, 2))
        if self.d.sansa(0.1) or demo:
            self._resedinta(ap)

    def carte_imobil(self):
        pe_ap = {}
        for p in Proprietate.objects.filter(data_sfarsit__isnull=True).select_related("persoana").order_by("pk"):
            pe_ap.setdefault(p.apartament_id, []).append(p)
        for ap in Apartament.objects.select_related("scara"):
            if ap.pk in pe_ap:
                self._pagina(ap, pe_ap[ap.pk])
        # A correction: the first name misspelled on the demo owner's page, then fixed.
        prop14 = self.demo["proprietar"]
        i = InscriereImobil.objects.filter(apartament__numar="14", nume=prop14.nume).exclude(
            prenume=prop14.prenume).first()
        if i:
            m = self._marcaj()
            corect = i.prenume
            gresit = corect[:-1] if corect.endswith("a") else corect + "a"
            i.corecteaza({"prenume": gresit}, "Greșeală de tastare", self.user)
            i.corecteaza({"prenume": corect}, "Prenumele corect, după actul de identitate", self.user)
            self._la(m, self._moment(self.d.azi - timedelta(days=15)))

    # --- correspondence ---------------------------------------------------------------
    def corespondenta(self):
        azi = self.d.azi
        intrari = [
            (420, "intrare", "Furnizorul de apă (exemplu)", "Notificare: lucrări la rețea, cu întreruperi programate", None),
            (300, "intrare", "Proprietarul ap. 31", "Sesizare: infiltrații în baie de la apartamentul de deasupra", None),
            (296, "iesire", "Proprietarul ap. 31", "Răspuns: constatare programată cu proprietarii ambelor apartamente", 1),
            (210, "intrare", "Primăria (exemplu)", "Informare despre programul local de reabilitare a acoperișurilor", None),
            (120, "iesire", "Administratorul imobilului (exemplu)", "Solicitare de ofertă pentru contractul de curățenie 2027", None),
            (95, "intrare", "Administratorul imobilului (exemplu)", "Ofertă pentru contractul de curățenie 2027", 4),
            (58, "intrare", "Firmă de construcții (exemplu)", "Ofertă pentru reabilitarea acoperișului", None),
            (52, "intrare", "Firmă de acoperișuri (exemplu)", "Ofertă pentru reabilitarea acoperișului", None),
            (12, "iesire", "Primăria (exemplu)", "Cerere de informații despre autorizarea lucrărilor la acoperiș", None),
        ]
        create = []
        for zile, directie, cine, obiect, raspuns_idx in intrari:
            zi = azi - timedelta(days=zile)
            m = self._marcaj()
            c = Corespondenta.adauga(utilizator=self.user, data=zi, directie=directie, corespondent=cine, obiect=obiect,
                                     raspuns_la=create[raspuns_idx] if raspuns_idx is not None else None)
            Corespondenta.objects.filter(pk=c.pk).update(creata_la=self._moment(zi, 17))
            self._la(m, self._moment(zi, 17))
            create.append(c)

    # --- single register and decisions index ----------------------------------------
    def pv_si_hotarari(self):
        """The single register's entry dates were moved into the past by the meetings demo."""
        for inr in Inregistrare.objects.select_related("proces_verbal").prefetch_related("proces_verbal__hotarari"):
            Operatie.objects.filter(obiect=inr.ref, tip=Operatie.Tip.INSCRIERE).update(
                continut=inr.instantaneu(), la=inr.creata_la)
            if inr.proces_verbal_id:
                for h in inr.proces_verbal.hotarari.all():
                    Operatie.objects.filter(obiect=ref_hotarare(h), tip=Operatie.Tip.INSCRIERE).update(
                        continut=instantaneu_hotarare(h), la=inr.creata_la)
        prima = Inregistrare.objects.filter(numar=1).first()
        if prima:
            m = self._marcaj()
            Operatie.consemneaza("pv", prima.ref, Operatie.Tip.MENTIUNE, {
                "text": "La punctul 4, numele cenzorului se citește „Elena Dumitru”, nu „Elena Dumitriu”."},
                utilizator=self.user)
            self._la(m, prima.creata_la + timedelta(days=2))
        h = Hotarare.objects.filter(tip="hotarare_ag", numar=2).select_related("proces_verbal__inregistrare").first()
        if h:
            m = self._marcaj()
            vechi, h.stare = h.stare, Hotarare.Stare.CONTESTATA
            h.save(update_fields=["stare"])
            Operatie.consemneaza("hot", ref_hotarare(h), Operatie.Tip.STARE, {
                "inainte": {"stare": vechi}, "dupa": {"stare": h.stare},
                "prin": "acțiune în anulare (art. 52), dosar nr. 0000/300/2025 (fictiv)"},
                utilizator=self.user, motiv="Un proprietar a contestat hotărârea; se așteaptă soluția instanței.")
            self._la(m, h.proces_verbal.inregistrare.creata_la + timedelta(days=25))

    def reordoneaza_lantul(self):
        """The demo chain, in chronological order of operations, with recomputed hashes."""
        with transaction.atomic():
            ops = list(Operatie.objects.order_by("la", "nr"))
            Operatie.objects.update(nr=F("nr") + 1_000_000)
            anterior = ""
            for i, op in enumerate(ops, 1):
                op.nr, op.hash_anterior = i, anterior
                op.la = op.la.replace(microsecond=0)
                op.hash = op.calculeaza_hash()
                Operatie.objects.filter(pk=op.pk).update(nr=op.nr, la=op.la, hash_anterior=anterior, hash=op.hash)
                anterior = op.hash

    def creeaza(self):
        self.pv_si_hotarari()
        self.cladire()
        self.evenimente()
        self.carte_imobil()
        self.corespondenta()
        self.reordoneaza_lantul()
        return InscriereImobil.objects.count()


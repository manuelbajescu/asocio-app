"""Ședințele fictive ale instanței demo (apelat din `reset_demo`).

Totul e inventat. Mesajele „trimise” sunt doar rânduri în jurnal, cu starea „simulat”:
instanța demo nu trimite niciodată e-mailuri sau SMS-uri reale.
"""
from datetime import date, datetime, time, timedelta
from types import SimpleNamespace

from django.conf import settings
from django.core.files.base import ContentFile
from django.db.models import Max
from django.utils import timezone

from accounts.notify import simulat
from asociatie.models import Asociatie, Eveniment

from . import servicii
from .models import ConvocareElectronica, DocumentSedinta, Hotarare, Participant, ProcesVerbal, PunctOrdineZi, Sedinta


class DemoSedinte:
    def __init__(self, d, presedinte_user, demo, pdf):
        """`d`: generatorul determinist din reset_demo; `demo`: persoanele conturilor demo; `pdf`: fabrică de PDF."""
        self.d, self.demo, self.pdf = d, demo, pdf
        self.req = SimpleNamespace(user=presedinte_user, META={})

    # --- utilitare ---------------------------------------------------------------
    def _cand(self, zi, ora=19, minut=0):
        return timezone.make_aware(datetime.combine(zi, time(ora, minut)))

    def _marcaj(self):
        return Eveniment.objects.aggregate(m=Max("pk"))["m"] or 0

    def _muta_evenimente(self, marcaj, moment):
        """Evenimentele de jurnal create de servicii apar la data „reală” a acțiunii, nu azi."""
        Eveniment.objects.filter(pk__gt=marcaj).update(cand=moment)

    def _sedinta(self, tip, zi, ora, locatie, puncte, online=False):
        s = Sedinta.objects.create(tip=tip, data_ora=self._cand(zi, ora), locatie=locatie, online=online,
                                   link_online="https://meet.exemplu.ro/bloc-m7" if online else "",
                                   creata_de=self.req.user)
        for i, (titlu, descriere, tip_p) in enumerate(puncte, 1):
            PunctOrdineZi.objects.create(sedinta=s, ordine=i, titlu=titlu, descriere=descriere, tip=tip_p,
                                         majoritate="simpla" if tip_p == "vot" else "")
        return s

    def _doc(self, s, titlu, punct=None):
        doc = DocumentSedinta(sedinta=s, punct=punct, titlu=titlu, incarcat_de=self.req.user)
        doc.fisier.save(f"demo-{s.pk}-{DocumentSedinta.objects.count() + 1}.pdf", ContentFile(self.pdf(titlu)),
                        save=False)
        doc.marime = doc.fisier.size
        doc.save()

    def _convoaca(self, s, zile_inainte, electronic=True):
        moment = s.data_ora - timedelta(days=zile_inainte)
        marcaj = self._marcaj()
        s.stare, s.convocata_la, s.convocata_de = Sedinta.Stare.CONVOCATA, moment, self.req.user
        if s.este_ag:
            s.afis_afisat_la = timezone.localtime(moment).date()
            s.afis_foto.save(f"afis-{s.pk}.pdf", ContentFile(self.pdf("Fotografia afisului (demo)")), save=False)
        s.save()
        servicii.sincronizeaza_participanti(s)
        if electronic:
            self._trimite(s, moment)
        self._muta_evenimente(marcaj, moment)

    def _trimite(self, s, moment):
        """Convocări electronice simulate, doar pe canalele cu acord (ca în producție)."""
        nume_asoc = Asociatie.curenta().denumire
        for p in s.participanti.select_related("persoana"):
            for canal in ("email", "sms"):
                acord = p.persoana.acord_activ(canal)
                if not acord or acord.acordat_la > moment:
                    continue
                conv, token = ConvocareElectronica.creeaza(participant=p, canal=canal, contact=acord.contact,
                                                           acord=acord, trimis_la=moment)
                link = f"{settings.ASOCIO_BASE_URL.rstrip('/')}/c/{token}/"
                text = (servicii._text_email(s, p, link, nume_asoc) if canal == "email"
                        else servicii._text_sms(s, link, nume_asoc))
                conv.mesaj = simulat(canal, acord.contact, text, moment, scop="convocare", persoana=p.persoana,
                                     subiect=f"Convocare: {s.get_tip_display()}" if canal == "email" else "")
                conv.save(update_fields=["mesaj"])
                if self.d.sansa(0.95):
                    conv.livrat_la = moment + timedelta(minutes=self.d.intre(1, 20))
                    if self.d.sansa(0.75):
                        conv.deschis_la = conv.livrat_la + timedelta(hours=self.d.intre(1, 40))
                    conv.save()

    def _raspunsuri(self, s, rata, zile_dupa, prezente=False):
        participanti = list(s.participanti.select_related("persoana"))
        conv_deschise = set(ConvocareElectronica.objects.filter(participant__sedinta=s, deschis_la__isnull=False)
                            .values_list("participant_id", flat=True))
        for p in participanti:
            if p.persoana in self.demo.values() and not prezente:
                continue  # conturile demo răspund singure
            cand = s.convocata_la + timedelta(days=self.d.intre(0, zile_dupa), hours=self.d.intre(1, 10))
            cand = min(cand, timezone.now() - timedelta(minutes=self.d.intre(5, 300)))  # nimic în viitor
            if p.pk in conv_deschise and self.d.sansa(0.8):
                p.luat_la_cunostinta_la = p.vazut_la = cand
            if self.d.sansa(0.45):
                p.tabel_semnat_la = cand
            if self.d.sansa(rata):
                p.rsvp = self.d.alege(["fizic"] * 6 + ["online"] * (2 if s.online else 0) + ["reprezentant", "nu", "nu"])
                p.rsvp_la, p.rsvp_inregistrat_de = cand, p.persoana.utilizator
                if p.rsvp == "reprezentant":
                    p.reprezentant = f"{self.d.alege(['Ioana', 'Radu', 'Mihnea', 'Sorina'])} {p.persoana.nume}"
                    p.imputernicire.save(f"imputernicire-{p.pk}.pdf",
                                         ContentFile(self.pdf(f"Imputernicire - {p.persoana.nume_complet}")),
                                         save=False)
            if prezente and p.rsvp != "nu" and (p.rsvp or self.d.sansa(0.2)):
                p.prezenta = p.rsvp if p.rsvp in ("fizic", "online", "reprezentant") else "fizic"
                p.prezenta_la = s.data_ora + timedelta(minutes=self.d.intre(-15, 20))
                p.prezenta_inregistrata_de = self.req.user
            p.save()

    def _incheie_si_publica(self, s, hotarari, numar_pv_zile=3, publica=True):
        marcaj = self._marcaj()
        s.stare, s.inceputa_la = Sedinta.Stare.IN_DESFASURARE, s.data_ora
        s.save()
        pv = servicii.incheie(self.req, s)
        s.incheiata_la = s.data_ora + timedelta(hours=2)
        s.save(update_fields=["incheiata_la"])
        pv.hotarari.all().delete()
        puncte = {pt.titlu: pt for pt in s.puncte_acceptate()}
        tip = Hotarare.Tip.HOTARARE_AG if s.este_ag else Hotarare.Tip.DECIZIE_COMITET
        for titlu_punct, text, vot in hotarari:
            Hotarare.objects.create(proces_verbal=pv, punct=puncte.get(titlu_punct), tip=tip, text=text,
                                    rezultat_vot=vot)
        pv.continut = servicii.genereaza_continut_pv(s)
        pv.save()
        self._muta_evenimente(marcaj, s.incheiata_la)
        if publica:
            marcaj = self._marcaj()
            inr = servicii.publica_pv(self.req, pv)
            moment = s.incheiata_la + timedelta(days=numar_pv_zile)
            ProcesVerbal.objects.filter(pk=pv.pk).update(publicat_la=moment)
            type(inr).objects.filter(pk=inr.pk).update(data=timezone.localtime(moment).date(), creata_la=moment)
            self._muta_evenimente(marcaj, moment)
        return pv

    # --- scenariul ------------------------------------------------------------
    def creeaza(self):
        azi = self.d.azi
        # 1. Adunarea generală din martie 2025, cu alegerea conducerii (PV nr. 1, hotărârile 1–3).
        s = self._sedinta("ag_ordinara", date(2025, 3, 15), 18, "Sala de la parter, scara A", [
            ("Raportul de activitate și raportul cenzorului pe 2024", "", "informare"),
            ("Aprobarea bugetului de venituri și cheltuieli pe 2025", "", "vot"),
            ("Reînnoirea contractului de administrare", "", "vot"),
            ("Alegerea președintelui, a comitetului executiv și a cenzorului", "Mandat de 4 ani", "vot"),
        ])
        self._convoaca(s, 12, electronic=False)
        self._raspunsuri(s, 0.55, 8, prezente=True)
        self._incheie_si_publica(s, [
            ("Aprobarea bugetului de venituri și cheltuieli pe 2025",
             "Se aprobă bugetul de venituri și cheltuieli pe anul 2025, în forma prezentată.", "29 pentru, 3 împotrivă"),
            ("Reînnoirea contractului de administrare",
             "Se aprobă reînnoirea contractului de administrare pe un an.", "27 pentru, 2 împotrivă, 3 abțineri"),
            ("Alegerea președintelui, a comitetului executiv și a cenzorului",
             "Se aleg: președinte Ana Popescu; membri în comitetul executiv Mihai Ionescu și încă un proprietar; "
             "cenzor Elena Dumitru (expert contabil, din afara asociației).", "30 pentru, 2 abțineri"),
        ])

        # 2. Ședință de comitet de acum ~6 săptămâni, cu PV publicat (deciziile 1–2).
        zi = azi - timedelta(days=44)
        s = self._sedinta("comitet", zi, 19, "Biroul asociației, parter scara B", [
            ("Oferte pentru reabilitarea acoperișului", "Analiza celor 3 oferte primite", "vot"),
            ("Programarea adunării generale din decembrie", "", "vot"),
        ])
        self._convoaca(s, 5, electronic=False)
        for p in s.participanti.all():
            p.prezenta, p.prezenta_la = "fizic", s.data_ora
            p.save()
        self._incheie_si_publica(s, [
            ("Oferte pentru reabilitarea acoperișului",
             "Se propun adunării generale ofertele A și B; oferta C nu îndeplinește caietul de sarcini.", "3 pentru"),
            ("Programarea adunării generale din decembrie",
             "Adunarea generală ordinară se convoacă pentru luna decembrie, în sala de la parter.", "3 pentru"),
        ])

        # 3. Ședință de comitet încheiată acum câteva zile: PV încă proiect (de publicat în demo).
        zi = azi - timedelta(days=4)
        s = self._sedinta("comitet", zi, 18, "Biroul asociației, parter scara B", [
            ("Pregătirea documentelor pentru adunarea generală", "", "informare"),
            ("Contractul de curățenie pe 2027", "Prelungire cu actualizarea prețului", "vot"),
        ])
        self._convoaca(s, 3, electronic=False)
        for p in s.participanti.all():
            p.prezenta, p.prezenta_la = ("fizic", s.data_ora) if p.cu_drept_de_vot else ("", None)
            p.save()
        self._incheie_si_publica(s, [
            ("Contractul de curățenie pe 2027", "Se prelungește contractul de curățenie până la 31.12.2027.",
             "3 pentru"),
        ], publica=False)

        # 4. Adunarea generală care urmează: convocată, cu răspunsuri, dovezi și o propunere în analiză.
        zi = azi + timedelta(days=10)
        s = self._sedinta("ag_ordinara", zi, 19, "Sala de la parter, scara A", [
            ("Raportul de activitate al comitetului", "Include raportul cenzorului", "informare"),
            ("Reabilitarea acoperișului", "Alegerea uneia dintre cele 2 oferte propuse de comitet", "vot"),
            ("Regulamentul condominiului, versiunea 2", "Modificări la art. 1 și art. 2", "vot"),
            ("Diverse", "Propunerile proprietarilor", "informare"),
        ], online=True)
        s.descriere = "Vă rugăm să confirmați participarea în aplicație până cu o zi înainte."
        s.save()
        puncte = list(s.puncte_acceptate())
        self._doc(s, "Raportul de activitate 2026", puncte[0])
        self._doc(s, "Raportul cenzorului 2026", puncte[0])
        self._doc(s, "Oferta A - acoperis", puncte[1])
        self._doc(s, "Oferta B - acoperis", puncte[1])
        self._doc(s, "Regulamentul condominiului v2", puncte[2])
        self._convoaca(s, 12)
        self._raspunsuri(s, 0.5, 3)
        propunator = s.participanti.exclude(persoana__in=self.demo.values()).first().persoana
        PunctOrdineZi.objects.create(sedinta=s, titlu="Montarea unor rasteluri pentru biciclete",
                                     descriere="Lângă intrarea scării B, sunt destul de mulți bicicliști.",
                                     stare=PunctOrdineZi.Stare.PROPUS, propus_de=propunator, majoritate="",
                                     propus_la=timezone.now() - timedelta(days=1))

        # 5. O ședință de comitet în ciornă, săptămâna viitoare.
        self._sedinta("comitet", azi + timedelta(days=6), 18, "Biroul asociației, parter scara B", [
            ("Organizarea adunării generale", "Sala, tabelul nominal, primirea împuternicirilor", "informare"),
        ])
        return Sedinta.objects.count()

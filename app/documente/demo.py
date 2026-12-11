"""Fictional documents of the demo instance (called from `reset_demo`, after meetings).

Everything is made up. "Sent" messages are only log rows with the "simulated" status; code-verified
acknowledgements are created directly, with IP addresses from the blocks reserved for documentation
(192.0.2.0/24, 198.51.100.0/24), but they enter the same evidence chain as real ones.
"""
from datetime import timedelta
from types import SimpleNamespace

from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone

from accounts.notify import simulat
from asociatie.models import Asociatie, Eveniment
from sedinte.models import PunctOrdineZi, Sedinta
from verificare import exemplu_semnatura
from verificare.models import Verificare, sha256
from verificare.semnatura import hash_cu_semnatura
from verificare.servicii import _adauga_in_lant, jurnal_cod_demo, salveaza_semnatura

from . import servicii
from .models import Document, Informare, Notificare, Versiune

REGULAMENT_V1 = """Art. 1 · Liniștea în bloc
Între orele 22:00 și 7:00 proprietarii și locatarii evită activitățile care produc zgomot.

Art. 2 · Spațiile comune
Holurile și casa scării rămân libere.

Art. 3 · Animalele de companie
Animalele de companie se plimbă în lesă în spațiile comune, iar proprietarii lor curăță după ele."""

REGULAMENT_V2 = """Art. 1 · Liniștea în bloc
Între orele 22:00 și 7:00, precum și între 14:00 și 16:00, proprietarii și locatarii evită activitățile care produc zgomot.

Art. 2 · Spațiile comune
Holurile, casa scării și uscătoriile rămân libere. Bicicletele și cărucioarele se țin doar în spațiul amenajat de la parter.

Art. 3 · Animalele de companie
Animalele de companie se plimbă în lesă în spațiile comune, iar proprietarii lor curăță după ele.

Art. 4 · Lucrările în apartamente
Lucrările zgomotoase se fac doar în zilele lucrătoare, între 9:00 și 18:00, cu anunț la avizier cu cel puțin două zile înainte.

Art. 5 · Avizierul și comunicarea
Anunțurile asociației se afișează la avizier și se publică în aplicația Asocio. Proprietarii care și-au dat acordul le primesc și pe e-mail sau SMS.

Art. 6 · Intrarea în vigoare
Regulamentul intră în vigoare la data aprobării de către adunarea generală."""

AGENTI = [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 15; SM-A556B) AppleWebKit/537.36 Chrome/131.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
]


class DemoDocumente:
    def __init__(self, d, presedinte_user, demo, pdf):
        self.d, self.demo, self.pdf = d, demo, pdf
        self.req = SimpleNamespace(user=presedinte_user, META={})

    def _doc(self, titlu, zile, **kw):
        doc = Document.objects.create(titlu=titlu, creat_de=self.req.user,
                                      creat_la=timezone.now() - timedelta(days=zile + 1), **kw)
        return doc

    def _versiune(self, doc, text="", pdf_titlu=None, nota=""):
        fisier = None
        if pdf_titlu:
            fisier = ContentFile(self.pdf(pdf_titlu), name=f"{pdf_titlu.lower().replace(' ', '-')}.pdf")
        return servicii.salveaza_versiune(self.req, doc, text=text, fisier=fisier, nota=nota)

    def _publica(self, doc, zile, electronic=True):
        moment = timezone.now() - timedelta(days=zile, hours=self.d.intre(0, 3))
        marcaj = Eveniment.objects.order_by("-pk").values_list("pk", flat=True).first() or 0
        servicii.publica(self.req, doc, trimite_electronic=False)
        v = doc.versiune_curenta()
        Versiune.objects.filter(pk=v.pk).update(publicata_la=moment)
        Document.objects.filter(pk=doc.pk, publicat_la__gt=moment).update(publicat_la=moment)
        Eveniment.objects.filter(pk__gt=marcaj).update(cand=moment)
        v.refresh_from_db()
        if electronic:
            self._notifica(v, moment)
        return v, moment

    def _notifica(self, v, moment):
        nume_asoc = Asociatie.curenta().denumire
        for inf in v.informari.select_related("persoana"):
            for canal in ("email", "sms"):
                acord = inf.persoana.acord_activ(canal)
                if not acord or acord.acordat_la > moment:
                    continue
                n, token = Notificare.creeaza(informare=inf, canal=canal, contact=acord.contact, acord=acord,
                                              trimis_la=moment)
                link = f"{settings.ASOCIO_BASE_URL.rstrip('/')}/d/{token}/"
                text = (servicii._text_email(v, inf, link, nume_asoc, False) if canal == "email"
                        else servicii._text_sms(v, link, nume_asoc, False))
                n.mesaj = simulat(canal, acord.contact, text, moment, scop="document", persoana=inf.persoana,
                                  subiect=f"Document nou: {v.document.titlu}" if canal == "email" else "")
                n.save(update_fields=["mesaj"])
                if self.d.sansa(0.95):
                    n.livrat_la = moment + timedelta(minutes=self.d.intre(1, 15))
                    n.save(update_fields=["livrat_la"])

    def _confirma_cu_cod(self, inf, cand):
        p = inf.persoana
        canal = "sms" if p.telefon and (not p.email or self.d.sansa(0.5)) else "email"
        contact = p.telefon if canal == "sms" else p.email
        v_doc = inf.versiune
        png = exemplu_semnatura.genereaza(seed=inf.pk) if v_doc.document.cere_semnatura else None
        h = hash_cu_semnatura(v_doc.amprenta, sha256(png)) if png else v_doc.amprenta
        v, cod = Verificare.genereaza(persoana=p, utilizator=p.utilizator, scop=servicii.SCOP_CONFIRMARE,
                                      obiect=servicii.obiect_verificare(v_doc),
                                      descriere=servicii.descriere_confirmare(v_doc), hash_continut=h,
                                      canal=canal, contact=contact, ip_cerere=None)
        ip = f"{self.d.alege(['192.0.2', '198.51.100'])}.{self.d.intre(2, 250)}"
        trimis = cand - timedelta(seconds=self.d.intre(30, 140))
        Verificare.objects.filter(pk=v.pk).update(creata_la=trimis, ip_cerere=ip)
        jurnal_cod_demo(v, cod, trimis)
        v.refresh_from_db()
        v.verificata_la, v.ip, v.incercari = cand, ip, 1
        v.user_agent = self.d.alege(AGENTI)
        _adauga_in_lant(v)
        Verificare.objects.filter(pk=v.pk).update(folosita_la=cand)
        if png:
            salveaza_semnatura(v, png)
        inf.confirmat_la, inf.mod, inf.verificare = cand, Informare.Mod.APLICATIE, v
        inf.deschis_la = inf.deschis_la or cand - timedelta(minutes=self.d.intre(2, 20))
        inf.save()

    def _dovezi(self, v, moment, rata_deschis, rata_confirmat, rata_hartie, exclusi=()):
        """Spread the proof levels; acknowledgements are made in time order, so the chain is chronological."""
        actiuni = []
        for inf in v.informari.select_related("persoana").prefetch_related("notificari"):
            if inf.persoana in exclusi:
                continue
            cand = moment + timedelta(hours=self.d.intre(1, 24 * 5), minutes=self.d.intre(0, 59))
            if cand > timezone.now():
                cand = timezone.now() - timedelta(minutes=self.d.intre(10, 300))
            if inf.persoana.utilizator_id and self.d.sansa(rata_deschis):
                if self.d.sansa(rata_confirmat):
                    actiuni.append((cand, "cod", inf))
                    continue
                inf.deschis_la = cand
                inf.save(update_fields=["deschis_la"])
                for n in inf.notificari.all()[:1]:
                    n.deschis_la = cand - timedelta(minutes=1)
                    n.save(update_fields=["deschis_la"])
            elif not inf.persoana.utilizator_id and self.d.sansa(rata_hartie):
                actiuni.append((cand, "hartie", inf))
        for cand, tip, inf in sorted(actiuni, key=lambda x: x[0]):
            if tip == "cod":
                self._confirma_cu_cod(inf, cand)
            else:
                inf.confirmat_la, inf.mod = cand, Informare.Mod.HARTIE
                inf.hartie_data, inf.hartie_inregistrata_de = timezone.localtime(cand).date(), self.req.user
                inf.save()

    def creeaza(self):
        ag = Sedinta.objects.filter(stare=Sedinta.Stare.CONVOCATA, tip="ag_ordinara").order_by("data_ora").first()
        punct = PunctOrdineZi.objects.filter(sedinta=ag, titlu__startswith="Regulamentul").first() if ag else None

        # 1. Condominium regulations: v1 from 3 weeks ago, v2 from 7 days ago, linked to the general assembly.
        doc = self._doc("Regulamentul condominiului", 22, categorie="regulament", emitent="comitet",
                        descriere="Regulile de conviețuire în bloc. Versiunea 2 se supune aprobării la adunarea generală.",
                        sedinta=ag, punct=punct, termen_confirmare=ag.data_ora.date() if ag else None)
        self._versiune(doc, REGULAMENT_V1, pdf_titlu="Regulamentul condominiului v1")
        v1, m1 = self._publica(doc, 21)
        self._dovezi(v1, m1, 0.8, 0.8, 0.3)
        self._versiune(doc, REGULAMENT_V2, pdf_titlu="Regulamentul condominiului v2",
                       nota="Ore de liniște și după-amiaza, reguli pentru biciclete, lucrări și avizier (art. 1, 2, 4, 5)")
        v2, m2 = self._publica(doc, 7)
        # the demo account "proprietar@" doesn't acknowledge, so visitors can try the code flow
        self._dovezi(v2, m2, 0.75, 0.72, 0.35, exclusi=[self.demo["proprietar"]])
        inf_demo = v2.informari.filter(persoana=self.demo["proprietar"]).first()
        if inf_demo:
            inf_demo.deschis_la = None
            inf_demo.save(update_fields=["deschis_la"])

        # 2. The auditor's report: for information only, with a file.
        doc = self._doc("Raportul cenzorului pe 2026", 12, categorie="raport_cenzor", emitent="cenzor",
                        descriere="Verificarea activității și a gestiunii asociației. Se prezintă la adunarea generală.",
                        sedinta=ag, cere_confirmare=False)
        self._versiune(doc, pdf_titlu="Raportul cenzorului 2026")
        v, m = self._publica(doc, 11)
        self._dovezi(v, m, 0.5, 0, 0)

        # 3. The March 2025 general assembly decisions, published with acknowledgement (history, almost complete).
        doc = self._doc("Hotărârile AG din 15 martie 2025", 600, categorie="hotarare", emitent="adunare",
                        descriere="Bugetul pe 2025, contractul de administrare și alegerea conducerii.")
        self._versiune(doc, "Hotărârea nr. 1: se aprobă bugetul pe 2025.\n\nHotărârea nr. 2: se aprobă reînnoirea "
                            "contractului de administrare.\n\nHotărârea nr. 3: se aleg președintele, comitetul "
                            "executiv și cenzorul.", pdf_titlu="Hotararile AG 15.03.2025")
        v, m = self._publica(doc, 625, electronic=False)
        self._dovezi(v, m, 0.95, 0.9, 0.9)

        # 4. An internal board document and a draft.
        doc = self._doc("Contractul de curățenie 2027 (proiect)", 5, categorie="contract", emitent="comitet",
                        destinatari="conducere", cere_confirmare=False,
                        descriere="Proiectul de prelungire, cu prețul actualizat.")
        self._versiune(doc, pdf_titlu="Contract curatenie 2027 proiect")
        self._publica(doc, 4, electronic=False)
        doc = self._doc("Anunț: revizia ascensoarelor", 0, categorie="anunt", emitent="presedinte",
                        descriere="Ascensoarele nu funcționează joi, între 9:00 și 13:00.", cere_confirmare=False)
        self._versiune(doc, "Joi, între orele 9:00 și 13:00, firma de întreținere face revizia anuală a "
                            "ascensoarelor de la ambele scări. Vă mulțumim pentru înțelegere.")

        # 5. An owners' agreement that asks for a handwritten signature drawn on screen; "proprietar@" can try it.
        doc = self._doc("Acordul proprietarilor pentru reabilitarea termică", 3, categorie="hotarare",
                        emitent="adunare", cere_semnatura=True,
                        descriere="Acordul fiecărui proprietar pentru lucrările de anvelopare, cerut de primărie la dosar.",
                        termen_confirmare=(timezone.now() + timedelta(days=14)).date())
        self._versiune(doc, "Subsemnatul, proprietar în blocul de mai sus, îmi dau acordul pentru executarea lucrărilor "
                            "de reabilitare termică a blocului (anvelopare, înlocuirea tâmplăriei de pe casa scării, "
                            "izolarea terasei), în condițiile aprobate de adunarea generală.\n\nAm luat la cunoștință "
                            "că lucrările se finanțează conform hotărârii adunării generale și că accesul în apartament "
                            "poate fi necesar pentru montarea glafurilor.")
        v, m = self._publica(doc, 2)
        self._dovezi(v, m, 0.7, 0.6, 0.25, exclusi=[self.demo["proprietar"]])
        return Document.objects.count()

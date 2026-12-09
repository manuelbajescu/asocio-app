from datetime import timedelta
from decimal import Decimal

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import Mesaj, User
from asociatie.models import AcordComunicare, Apartament, Mandat, Persoana, Proprietate, Scara
from registre.models import Inregistrare

from . import cvorum
from .models import ConvocareElectronica, Hotarare, Participant, ProcesVerbal, PunctOrdineZi, Sedinta

PAROLA = "o-parola-buna-77"


def cont(persoana):
    u = User.objects.create(username=f"u{persoana.pk}", email=persoana.email or None, first_name=persoana.prenume)
    u.set_password(PAROLA)
    u.save()
    persoana.utilizator = u
    persoana.save()
    return u


def acord(p, canal, contact):
    return AcordComunicare.objects.create(persoana=p, canal=canal, contact=contact, versiune_text=1, text="acord",
                                          mod="aplicatie")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SMS_PROVIDER="console",
                   ASOCIO_BASE_URL="https://test.asocio.ro")
class Baza(TestCase):
    def setUp(self):
        sc = Scara.objects.create(denumire="A")
        self.ap = [Apartament.objects.create(scara=sc, numar=str(i), cota_parte=Decimal("25")) for i in range(1, 5)]
        self.pres = Persoana.objects.create(prenume="Ana", nume="Pop", email="ana@exemplu.ro")
        Proprietate.objects.create(persoana=self.pres, apartament=self.ap[0])
        Mandat.objects.create(persoana=self.pres, rol="presedinte")
        self.u_pres = cont(self.pres)
        self.prop = Persoana.objects.create(prenume="Ion", nume="Stan", email="ion@exemplu.ro", telefon="0722111222")
        Proprietate.objects.create(persoana=self.prop, apartament=self.ap[1])
        self.u_prop = cont(self.prop)
        # Coproprietari pe ap. 3: contează o singură dată la cvorum.
        self.co1 = Persoana.objects.create(prenume="Dan", nume="Rusu")
        self.co2 = Persoana.objects.create(prenume="Ioana", nume="Rusu")
        for p in (self.co1, self.co2):
            Proprietate.objects.create(persoana=p, apartament=self.ap[2], tip="coproprietar")
        self.fara = Persoana.objects.create(prenume="Vasile", nume="Toma", email="vasile@exemplu.ro")
        Proprietate.objects.create(persoana=self.fara, apartament=self.ap[3])
        self.cenz = Persoana.objects.create(prenume="Elena", nume="Radu", email="elena@exemplu.ro")
        Mandat.objects.create(persoana=self.cenz, rol="cenzor")
        self.u_cenz = cont(self.cenz)
        acord(self.prop, "email", "ion@exemplu.ro")
        acord(self.prop, "sms", "0722111222")
        retras = acord(self.fara, "email", "vasile@exemplu.ro")
        retras.retras_la = timezone.now()
        retras.save()

    def ag(self, **kw):
        s = Sedinta.objects.create(tip="ag_ordinara", data_ora=timezone.now() + timedelta(days=15),
                                   locatie="Sala de la parter", **kw)
        PunctOrdineZi.objects.create(sedinta=s, ordine=1, titlu="Bugetul pe 2027")
        return s

    def convoaca(self, s):
        self.client.force_login(self.u_pres)
        return self.client.post(f"/sedinte/{s.pk}/convoaca/", {"electronic": "1"})


class ConvocareTests(Baza):
    def test_convocare_doar_pe_canalele_cu_acord(self):
        s = self.ag()
        self.convoaca(s)
        s.refresh_from_db()
        self.assertEqual(s.stare, "convocata")
        self.assertEqual(s.participanti.count(), 5)  # toți proprietarii, inclusiv coproprietarii
        conv = ConvocareElectronica.objects.all()
        self.assertEqual(sorted(conv.values_list("canal", flat=True)), ["email", "sms"])
        self.assertTrue(all(c.participant.persoana == self.prop for c in conv))
        self.assertEqual(len(mail.outbox), 1)  # acordul retras al lui Vasile nu contează
        self.assertIn("https://test.asocio.ro/c/", mail.outbox[0].body)
        self.assertEqual(Mesaj.objects.filter(scop="convocare").count(), 2)
        # Retrimiterea nu dublează mesajele.
        self.client.post(f"/sedinte/{s.pk}/trimite/")
        self.assertEqual(ConvocareElectronica.objects.count(), 2)

    def test_link_din_mesaj_consemneaza_deschis_si_confirmare_fara_cont(self):
        s = self.ag()
        self.convoaca(s)
        self.client.logout()
        conv, token = ConvocareElectronica.creeaza(participant=s.participanti.get(persoana=self.prop), canal="email",
                                                   contact="ion@exemplu.ro")
        r = self.client.get(f"/c/{token}/")
        self.assertContains(r, "Am luat la cunoștință")
        conv.refresh_from_db()
        self.assertIsNotNone(conv.deschis_la)
        self.client.post(f"/c/{token}/")
        p = s.participanti.get(persoana=self.prop)
        self.assertIsNotNone(p.luat_la_cunostinta_la)
        self.assertEqual(self.client.get("/c/token-gresit/").status_code, 404)

    def test_proprietarul_nu_vede_ciorne_si_nici_sedinte_de_comitet(self):
        s = self.ag()
        com = Sedinta.objects.create(tip="comitet", data_ora=timezone.now() + timedelta(days=2), stare="convocata")
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get(f"/sedinte/{s.pk}/").status_code, 403)
        self.assertEqual(self.client.get(f"/sedinte/{com.pk}/").status_code, 403)
        self.assertEqual(self.client.post(f"/sedinte/{s.pk}/convoaca/").status_code, 403)
        self.assertEqual(self.client.get("/sedinte/noua/").status_code, 403)
        self.client.force_login(self.u_cenz)
        self.assertEqual(self.client.get(f"/sedinte/{com.pk}/").status_code, 200)
        self.assertEqual(self.client.post(f"/sedinte/{s.pk}/convoaca/").status_code, 403)

    def test_rsvp_prin_reprezentant_cere_imputernicire(self):
        s = self.ag(online=True)
        self.convoaca(s)
        self.client.force_login(self.u_prop)
        r = self.client.post(f"/sedinte/{s.pk}/raspuns/", {"rsvp": "reprezentant", "reprezentant": "Maria Stan"})
        self.assertContains(r, "Încarcă împuternicirea")
        fisier = SimpleUploadedFile("imp.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        self.client.post(f"/sedinte/{s.pk}/raspuns/",
                         {"rsvp": "reprezentant", "reprezentant": "Maria Stan", "imputernicire": fisier})
        p = s.participanti.get(persoana=self.prop)
        self.assertEqual((p.rsvp, p.reprezentant), ("reprezentant", "Maria Stan"))
        self.assertTrue(p.imputernicire)
        self.assertIsNotNone(p.luat_la_cunostinta_la)
        # Alt proprietar nu poate deschide împuternicirea.
        self.client.force_login(cont(self.fara))
        self.assertEqual(self.client.get(f"/sedinte/{s.pk}/participanti/{p.pk}/imputernicire/").status_code, 403)

    def test_proprietarul_propune_un_punct(self):
        s = self.ag()
        self.convoaca(s)
        self.client.force_login(self.u_prop)
        self.client.post(f"/sedinte/{s.pk}/propune/", {"titlu": "Rasteluri pentru biciclete"})
        pt = PunctOrdineZi.objects.get(titlu="Rasteluri pentru biciclete")
        self.assertEqual(pt.stare, "propus")
        self.assertNotIn(pt, s.puncte_acceptate())
        self.client.force_login(self.u_pres)
        self.client.post(f"/sedinte/{s.pk}/puncte/{pt.pk}/decizie/", {"decizie": "accepta"})
        self.assertIn(pt, s.puncte_acceptate())


class ConfirmareConvocareTests(Baza):
    def test_proprietarul_citeste_convocarea_din_aplicatie_si_din_link(self):
        s = self.ag(online=True, link_online="https://meet.exemplu.ro/x")
        self.convoaca(s)
        email = mail.outbox[0].body
        self.assertIn("Citește convocarea completă", email)
        self.assertIn("până la începerea ședinței", email)
        self.client.force_login(self.u_prop)
        r = self.client.get(f"/sedinte/{s.pk}/")
        self.assertContains(r, "Citește convocarea")
        self.assertContains(r, f"/sedinte/{s.pk}/convocare/")
        r = self.client.get(f"/sedinte/{s.pk}/convocare/")
        self.assertContains(r, "Bugetul pe 2027")
        self.assertContains(r, "Sala de la parter")
        self.assertContains(r, "Am luat la cunoștință")
        self.assertContains(r, "E-mail la ion@exemplu.ro")
        self.assertNotContains(r, "meet.exemplu.ro")  # linkul online doar pe pagina ședinței, după RSVP online
        self.assertEqual(self.client.get(f"/sedinte/{s.pk}/afis/").status_code, 200)
        self.client.post(f"/sedinte/{s.pk}/la-cunostinta/", {"inapoi": "convocare"})
        self.assertContains(self.client.get(f"/sedinte/{s.pk}/convocare/"), "Ai luat la cunoștință convocarea")

    def test_confirmarea_se_inchide_la_inceperea_sedintei(self):
        s = self.ag()
        self.convoaca(s)
        p = s.participanti.get(persoana=self.prop)
        self.client.post(f"/sedinte/{s.pk}/incepe/")
        self.client.force_login(self.u_prop)
        r = self.client.post(f"/sedinte/{s.pk}/la-cunostinta/", follow=True)
        self.assertContains(r, "Confirmarea s-a închis")
        p.refresh_from_db()
        self.assertIsNone(p.luat_la_cunostinta_la)
        # Și prin linkul din e-mail.
        _, token = ConvocareElectronica.creeaza(participant=p, canal="email", contact="ion@exemplu.ro")
        self.client.post(f"/c/{token}/")
        p.refresh_from_db()
        self.assertIsNone(p.luat_la_cunostinta_la)
        # Ora ședinței a trecut, chiar dacă check-in-ul nu s-a deschis.
        s2 = self.ag()
        self.convoaca(s2)
        Sedinta.objects.filter(pk=s2.pk).update(data_ora=timezone.now() - timedelta(minutes=1))
        s2.refresh_from_db()
        self.assertFalse(s2.confirmare_deschisa)

    def test_presedintele_vede_cine_nu_a_confirmat_si_trimite_reamintire(self):
        s = self.ag()
        self.convoaca(s)
        mail.outbox.clear()
        r = self.client.get(f"/sedinte/{s.pk}/?tab=convocare&filtru=neconfirmati")
        self.assertContains(r, "Trimite reamintire")
        self.assertContains(r, "Stan")
        self.client.post(f"/sedinte/{s.pk}/reaminteste/")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Reamintire", mail.outbox[0].subject)
        self.assertEqual(ConvocareElectronica.objects.filter(reamintire=True).count(), 2)  # e-mail + SMS
        # Statisticile nu numără reamintirile ca trimiteri noi.
        from .servicii import statistici_convocare
        self.assertEqual(statistici_convocare(s)["email"]["trimise"], 1)
        # A doua reamintire în aceeași zi e refuzată.
        self.client.post(f"/sedinte/{s.pk}/reaminteste/")
        self.assertEqual(len(mail.outbox), 1)
        # Cine a confirmat nu mai primește reamintiri și dispare din filtru.
        p = s.participanti.get(persoana=self.prop)
        p.luat_la_cunostinta_la = timezone.now()
        p.save()
        Sedinta.objects.filter(pk=s.pk).update(reamintire_la=timezone.now() - timedelta(days=1))
        self.client.post(f"/sedinte/{s.pk}/reaminteste/")
        self.assertEqual(len(mail.outbox), 1)
        r = self.client.get(f"/sedinte/{s.pk}/?tab=convocare&filtru=neconfirmati")
        self.assertNotContains(r, "Ion")
        # Proprietarul nu poate trimite reamintiri.
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.post(f"/sedinte/{s.pk}/reaminteste/").status_code, 403)


class CvorumSiPVTests(Baza):
    def test_cvorum_pe_apartamente_si_cote(self):
        s = self.ag(regula_cvorum="ambele")
        self.convoaca(s)
        part = {p.persoana_id: p for p in s.participanti.all()}
        for persoana in (self.co1, self.co2, self.prop):
            part[persoana.pk].prezenta = "fizic"
            part[persoana.pk].save()
        c = cvorum.calculeaza(s)
        self.assertEqual((c.total, c.prezenti, c.necesar), (4, 2, 3))
        self.assertEqual(c.procent_cota, Decimal("50.00"))
        self.assertFalse(c.intrunit)
        part[self.pres.pk].prezenta = "reprezentant"
        part[self.pres.pk].save()
        self.assertTrue(cvorum.calculeaza(s).intrunit)

    def test_flux_complet_pana_la_registru(self):
        s = self.ag()
        self.convoaca(s)
        self.client.post(f"/sedinte/{s.pk}/incepe/")
        p = s.participanti.get(persoana=self.prop)
        self.client.post(f"/sedinte/{s.pk}/participanti/{p.pk}/prezenta/", {"prezenta": "fizic"})
        p.refresh_from_db()
        self.assertEqual(p.prezenta, "fizic")
        self.client.post(f"/sedinte/{s.pk}/incheie/")
        pv = ProcesVerbal.objects.get(sedinta=s)
        self.assertIn("PROCES-VERBAL", pv.continut)
        self.assertEqual(pv.hotarari.count(), 1)  # un punct supus votului
        # După încheiere, prezența nu se mai modifică.
        self.client.post(f"/sedinte/{s.pk}/participanti/{p.pk}/prezenta/", {"prezenta": ""})
        p.refresh_from_db()
        self.assertEqual(p.prezenta, "fizic")
        # Proprietarul nu vede proiectul.
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get(f"/sedinte/{s.pk}/pv/tipar/").status_code, 404)
        self.client.force_login(self.u_pres)
        self.client.post(f"/sedinte/{s.pk}/pv/publica/", {"confirm": "1"})
        pv.refresh_from_db()
        self.assertTrue(pv.publicat)
        self.assertEqual(pv.inregistrare.numar, 1)
        self.assertEqual(pv.hotarari.get().numar, 1)
        self.assertEqual(self.client.post(f"/sedinte/{s.pk}/pv/", {"continut": "alt text"}).status_code, 403)
        # A doua ședință (comitet): numerotarea în registrul unic continuă.
        com = Sedinta.objects.create(tip="comitet", data_ora=timezone.now() + timedelta(days=1))
        PunctOrdineZi.objects.create(sedinta=com, ordine=1, titlu="Contract curățenie")
        self.client.post(f"/sedinte/{com.pk}/convoaca/")
        self.assertEqual(com.participanti.filter(cu_drept_de_vot=True).count(), 1)  # cenzorul e invitat fără vot
        self.client.post(f"/sedinte/{com.pk}/incepe/")
        self.client.post(f"/sedinte/{com.pk}/incheie/")
        self.client.post(f"/sedinte/{com.pk}/pv/publica/", {"confirm": "1"})
        self.assertEqual(list(Inregistrare.objects.order_by("numar").values_list("numar", flat=True)), [1, 2])
        self.assertEqual(Hotarare.objects.get(tip="decizie_comitet").numar, 1)
        # Proprietarul vede în registre doar extrasele AG.
        self.client.force_login(self.u_prop)
        r = self.client.get("/registre/")
        self.assertContains(r, "adunare generală ordinară")
        self.assertNotContains(r, "comitetului executiv din")
        self.assertEqual(self.client.get(f"/sedinte/{s.pk}/pv/tipar/").status_code, 200)

    def test_pagini_principale(self):
        s = self.ag()
        self.convoaca(s)
        for url in ["/", "/sedinte/", f"/sedinte/{s.pk}/", f"/sedinte/{s.pk}/?tab=convocare",
                    f"/sedinte/{s.pk}/?tab=participanti", f"/sedinte/{s.pk}/afis/", f"/sedinte/{s.pk}/tabel/",
                    "/registre/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(self.u_prop)
        for url in ["/", "/sedinte/", f"/sedinte/{s.pk}/", "/registre/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertEqual(self.client.get(f"/sedinte/{s.pk}/tabel/").status_code, 403)

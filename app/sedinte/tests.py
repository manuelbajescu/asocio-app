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
        # Co-owners of apt. 3: count once for quorum.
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
        self.assertEqual(s.participanti.count(), 5)  # all owners, including co-owners
        conv = ConvocareElectronica.objects.all()
        self.assertEqual(sorted(conv.values_list("canal", flat=True)), ["email", "sms"])
        self.assertTrue(all(c.participant.persoana == self.prop for c in conv))
        self.assertEqual(len(mail.outbox), 1)  # Vasile's withdrawn consent doesn't count
        self.assertIn("https://test.asocio.ro/c/", mail.outbox[0].body)
        self.assertEqual(Mesaj.objects.filter(scop="convocare").count(), 2)
        # Resending doesn't duplicate messages.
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
        # Another owner can't open the proxy.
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
        self.assertNotContains(r, "meet.exemplu.ro")  # the online link only on the meeting page, after an online RSVP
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
        # And through the email link.
        _, token = ConvocareElectronica.creeaza(participant=p, canal="email", contact="ion@exemplu.ro")
        self.client.post(f"/c/{token}/")
        p.refresh_from_db()
        self.assertIsNone(p.luat_la_cunostinta_la)
        # The meeting time has passed, even if check-in hasn't opened.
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
        self.assertEqual(ConvocareElectronica.objects.filter(reamintire=True).count(), 2)  # email + SMS
        # Statistics don't count reminders as new sends.
        from .servicii import statistici_convocare
        self.assertEqual(statistici_convocare(s)["email"]["trimise"], 1)
        # A second reminder on the same day is refused.
        self.client.post(f"/sedinte/{s.pk}/reaminteste/")
        self.assertEqual(len(mail.outbox), 1)
        # Whoever acknowledged gets no more reminders and drops out of the filter.
        p = s.participanti.get(persoana=self.prop)
        p.luat_la_cunostinta_la = timezone.now()
        p.save()
        Sedinta.objects.filter(pk=s.pk).update(reamintire_la=timezone.now() - timedelta(days=1))
        self.client.post(f"/sedinte/{s.pk}/reaminteste/")
        self.assertEqual(len(mail.outbox), 1)
        r = self.client.get(f"/sedinte/{s.pk}/?tab=convocare&filtru=neconfirmati")
        self.assertNotContains(r, "Ion")
        # The owner can't send reminders.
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
        self.assertEqual(pv.hotarari.count(), 1)  # an item put to the vote
        # After closing, attendance can't change.
        self.client.post(f"/sedinte/{s.pk}/participanti/{p.pk}/prezenta/", {"prezenta": ""})
        p.refresh_from_db()
        self.assertEqual(p.prezenta, "fizic")
        # The owner doesn't see the draft.
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get(f"/sedinte/{s.pk}/pv/tipar/").status_code, 404)
        self.client.force_login(self.u_pres)
        self.client.post(f"/sedinte/{s.pk}/pv/publica/", {"confirm": "1"})
        pv.refresh_from_db()
        self.assertTrue(pv.publicat)
        self.assertEqual(pv.inregistrare.numar, 1)
        self.assertEqual(pv.hotarari.get().numar, 1)
        self.assertEqual(self.client.post(f"/sedinte/{s.pk}/pv/", {"continut": "alt text"}).status_code, 403)
        # Second meeting (committee): numbering in the single register continues.
        com = Sedinta.objects.create(tip="comitet", data_ora=timezone.now() + timedelta(days=1))
        PunctOrdineZi.objects.create(sedinta=com, ordine=1, titlu="Contract curățenie")
        self.client.post(f"/sedinte/{com.pk}/convoaca/")
        self.assertEqual(com.participanti.filter(cu_drept_de_vot=True).count(), 1)  # the auditor is invited without a vote
        self.client.post(f"/sedinte/{com.pk}/incepe/")
        self.client.post(f"/sedinte/{com.pk}/incheie/")
        self.client.post(f"/sedinte/{com.pk}/pv/publica/", {"confirm": "1"})
        self.assertEqual(list(Inregistrare.objects.order_by("numar").values_list("numar", flat=True)), [1, 2])
        self.assertEqual(Hotarare.objects.get(tip="decizie_comitet").numar, 1)
        # The owner sees only general assembly extracts in the registers.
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


class SemnaturaOlografaSedintaTests(Baza):
    """Handwritten signatures on the attendance list and on the minutes, with a one-time code."""

    def setUp(self):
        super().setUp()
        from verificare import exemplu_semnatura
        from verificare.semnatura import data_url
        self.png = exemplu_semnatura.genereaza(seed=3)
        self.semnatura = data_url(self.png)

    def cod(self):
        import re
        from django.core import mail
        return re.search(r"\b(\d{6})\b", mail.outbox[-1].body).group(1)

    def semneaza(self, url, canal="email"):
        from django.core import mail
        mail.outbox.clear()
        r = self.client.post(url, {"pas": "trimite", "canal": canal, "bifa": "1", "semnatura": self.semnatura})
        self.assertEqual(r.status_code, 302)
        return self.client.post(url, {"pas": "cod", "cod": self.cod()})

    def sedinta_in_curs(self):
        s = self.ag()
        self.convoaca(s)
        self.client.post(f"/sedinte/{s.pk}/incepe/")
        p = s.participanti.get(persoana=self.prop)
        self.client.post(f"/sedinte/{s.pk}/participanti/{p.pk}/prezenta/", {"prezenta": "fizic"})
        return s, s.participanti.get(pk=p.pk)

    def test_lista_de_prezenta_semnata_pe_dispozitivul_conducerii(self):
        from verificare.models import Semnatura
        from verificare.servicii import verifica_lant
        s, p = self.sedinta_in_curs()
        url = f"/sedinte/{s.pk}/participanti/{p.pk}/semneaza/"
        r = self.client.get(f"/sedinte/{s.pk}/?tab=prezenta")
        self.assertContains(r, url)
        r = self.client.get(url)
        self.assertContains(r, "Dă dispozitivul lui")
        self.semneaza(url)
        p.refresh_from_db()
        self.assertIsNotNone(p.semnatura)
        self.assertEqual(p.semnatura_prezenta.persoana, self.prop)  # the code went to the participant
        self.assertEqual(bytes(Semnatura.objects.get().imagine), self.png)
        self.assertEqual(verifica_lant(), (1, []))
        # attendance can no longer change once signed
        self.client.post(f"/sedinte/{s.pk}/participanti/{p.pk}/prezenta/", {"prezenta": ""})
        p.refresh_from_db()
        self.assertEqual(p.prezenta, "fizic")
        # the signature is printed on the attendance annex of the minutes
        self.client.post(f"/sedinte/{s.pk}/incheie/")
        r = self.client.get(f"/sedinte/{s.pk}/pv/tipar/")
        self.assertContains(r, "data:image/png;base64,")

    def test_proprietarul_semneaza_de_pe_telefonul_lui(self):
        s, p = self.sedinta_in_curs()
        self.client.force_login(self.u_prop)
        r = self.client.get(f"/sedinte/{s.pk}/")
        self.assertContains(r, "Semnează lista de prezență")
        self.semneaza(f"/sedinte/{s.pk}/participanti/{p.pk}/semneaza/")
        p.refresh_from_db()
        self.assertIsNotNone(p.semnatura)
        self.assertContains(self.client.get(f"/sedinte/{s.pk}/"), "Ai semnat lista de prezență")

    def test_fara_prezenta_sau_alt_proprietar_nu_poate_semna(self):
        s, p = self.sedinta_in_curs()
        altul = s.participanti.get(persoana=self.fara)
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get(f"/sedinte/{s.pk}/participanti/{altul.pk}/semneaza/").status_code, 403)
        self.client.force_login(self.u_pres)
        self.client.get(f"/sedinte/{s.pk}/participanti/{altul.pk}/semneaza/")  # absent: redirected
        self.assertFalse(Participant.objects.filter(semnatura_prezenta__isnull=False).exists())

    def test_procesul_verbal_semnat_de_conducere(self):
        from .models import SemnaturaPV
        s, p = self.sedinta_in_curs()
        self.client.post(f"/sedinte/{s.pk}/incheie/")
        pv = ProcesVerbal.objects.get(sedinta=s)
        url = f"/sedinte/{s.pk}/pv/semneaza/"
        self.assertEqual(self.client.get(url).status_code, 403)  # not before publication
        self.client.post(f"/sedinte/{s.pk}/pv/publica/", {"confirm": "1"})
        self.assertContains(self.client.get(f"/sedinte/{s.pk}/?tab=pv"), "Semnează procesul-verbal")
        self.semneaza(url)
        sem = SemnaturaPV.objects.get()
        self.assertEqual((sem.persoana, sem.calitate), (self.pres, "președintele asociației"))
        r = self.client.get(f"/sedinte/{s.pk}/pv/tipar/")
        self.assertContains(r, "președintele asociației")
        self.assertContains(r, pv.amprenta())
        self.assertTrue(r.context["semnaturi"][0].valida)
        # the auditor signs too; an owner cannot
        self.client.force_login(self.u_cenz)
        self.semneaza(url)
        self.assertEqual(SemnaturaPV.objects.get(persoana=self.cenz).calitate, "cenzor")
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get(url).status_code, 403)
        # a change to the text breaks the signature check
        ProcesVerbal.objects.filter(pk=pv.pk).update(continut="alt text")
        self.client.force_login(self.u_pres)
        r = self.client.get(f"/sedinte/{s.pk}/?tab=pv")
        self.assertContains(r, "nu se mai potrivește")

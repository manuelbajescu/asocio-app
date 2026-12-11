"""Bilingual interface: language choice, messages in the recipient's language, official documents in Romanian."""
from pathlib import Path

from django.conf import settings
from django.core import mail
from django.template import Context, Template
from django.test import TestCase
from django.utils import translation

from accounts.models import Mesaj
from asociatie.models import Asociatie
from sedinte.models import ConvocareElectronica
from sedinte.tests import Baza


class PaginiPubliceTests(TestCase):
    def test_romana_implicit(self):
        r = self.client.get("/autentificare/")
        self.assertContains(r, "Intră în cont")
        self.assertContains(r, '<html lang="ro">')

    def test_browserul_in_engleza(self):
        r = self.client.get("/autentificare/", HTTP_ACCEPT_LANGUAGE="en-GB,en;q=0.9")
        self.assertContains(r, "Log in")
        self.assertContains(r, '<html lang="en">')

    def test_butonul_de_limba_seteaza_cookie(self):
        r = self.client.post("/i18n/setlang/", {"language": "en", "next": "/autentificare/"})
        self.assertRedirects(r, "/autentificare/", fetch_redirect_response=False)
        self.assertEqual(self.client.cookies[settings.LANGUAGE_COOKIE_NAME].value, "en")
        self.assertContains(self.client.get("/autentificare/"), "Email or phone")
        self.client.post("/i18n/setlang/", {"language": "ro", "next": "/autentificare/"})
        self.assertContains(self.client.get("/autentificare/"), "E-mail sau telefon")

    def test_comutatorul_apare_pe_paginile_publice(self):
        r = self.client.get("/autentificare/")
        self.assertContains(r, 'name="language" value="en"')

    def test_textele_campului_de_fisier_in_limba_interfetei(self):
        r = self.client.get("/autentificare/")
        self.assertContains(r, "core/js/fisier.js")
        self.assertContains(r, 'data-fisier-alege="Alege fișierul"')
        self.assertContains(r, 'data-fisier-niciunul="Niciun fișier ales"')
        r = self.client.get("/autentificare/", HTTP_ACCEPT_LANGUAGE="en")
        self.assertContains(r, 'data-fisier-alege="Choose file"')
        self.assertContains(r, 'data-fisier-schimba="Change file"')
        self.assertContains(r, 'data-fisier-multe="{n} files chosen"')


class LimbaUtilizatoruluiTests(Baza):
    def test_profilul_castiga_peste_browser(self):
        self.u_prop.limba = "en"
        self.u_prop.save()
        self.client.force_login(self.u_prop)
        r = self.client.get("/", HTTP_ACCEPT_LANGUAGE="ro")
        self.assertContains(r, "Your apartment")
        self.assertEqual(r.cookies[settings.LANGUAGE_COOKIE_NAME].value, "en")

    def test_fara_alegere_urmeaza_limba_asociatiei(self):
        self.client.force_login(self.u_prop)
        self.assertContains(self.client.get("/", HTTP_ACCEPT_LANGUAGE="en"), "Apartamentul tău")
        a = Asociatie.curenta()
        a.limba_implicita = "en"
        a.save()
        self.assertContains(self.client.get("/"), "Your apartment")

    def test_schimbarea_limbii_din_profil(self):
        self.client.force_login(self.u_prop)
        r = self.client.post("/profil/limba/", {"limba": "en"}, follow=True)
        self.assertContains(r, "The language has been changed.")
        self.assertContains(r, "My profile")
        self.u_prop.refresh_from_db()
        self.assertEqual(self.u_prop.limba, "en")
        self.client.post("/profil/limba/", {"limba": ""})
        self.u_prop.refresh_from_db()
        self.assertEqual(self.u_prop.limba, "")
        self.assertContains(self.client.get("/profil/"), "Profilul meu")
        # An unknown code changes nothing.
        self.client.post("/profil/limba/", {"limba": "xx"})
        self.u_prop.refresh_from_db()
        self.assertEqual(self.u_prop.limba, "")

    def test_presedintele_alege_limba_implicita(self):
        self.client.force_login(self.u_pres)
        r = self.client.get("/asociatie/editeaza/")
        self.assertContains(r, 'name="limba_implicita"')


class MesajeInLimbaDestinataruluiTests(Baza):
    def test_convocarea_pleaca_in_limba_proprietarului(self):
        self.u_prop.limba = "en"
        self.u_prop.save()
        s = self.ag()
        self.convoaca(s)  # the president works in Romanian
        self.assertEqual(len(mail.outbox), 1)
        email = mail.outbox[0]
        self.assertTrue(email.subject.startswith("Notice: Ordinary general meeting"))
        self.assertIn("You are convened to the ordinary general meeting", email.body)
        self.assertIn("Read the full notice", email.body)
        sms = Mesaj.objects.get(canal="sms", scop="convocare")
        self.assertGreater(sms.caractere, 0)
        # The official record stays in Romanian.
        p = s.participanti.get(persoana=self.prop)
        self.assertEqual(p.calitate, "Proprietar")

    def test_convocarea_in_romana_pentru_ceilalti(self):
        s = self.ag()
        self.convoaca(s)
        self.assertIn("Ești convocat(ă) la adunare generală ordinară", mail.outbox[0].body)

    def test_linkul_din_mesaj_se_deschide_in_limba_destinatarului(self):
        self.u_prop.limba = "en"
        self.u_prop.save()
        s = self.ag()
        self.convoaca(s)
        self.client.logout()
        conv, token = ConvocareElectronica.creeaza(participant=s.participanti.get(persoana=self.prop), canal="email",
                                                   contact="ion@exemplu.ro")
        self.assertContains(self.client.get(f"/c/{token}/"), "I acknowledge")
        # A visitor who chose a language keeps it.
        self.client.post("/i18n/setlang/", {"language": "ro", "next": "/"})
        self.assertContains(self.client.get(f"/c/{token}/"), "Am luat la cunoștință")


class DocumenteOficialeTests(Baza):
    def test_afisul_ramane_in_romana(self):
        s = self.ag()
        self.convoaca(s)
        self.u_pres.limba = "en"
        self.u_pres.save()
        self.client.force_login(self.u_pres)
        r = self.client.get(f"/sedinte/{s.pk}/afis/")
        self.assertContains(r, "CONVOCARE")
        self.assertContains(r, "ADUNARE GENERALĂ ORDINARĂ")
        self.assertContains(r, '<html lang="ro">')
        # ...while the rest of the app is in English.
        self.assertContains(self.client.get(f"/sedinte/{s.pk}/"), "Agenda")


class CatalogTests(TestCase):
    def test_toate_textele_sunt_traduse(self):
        po = Path(settings.BASE_DIR) / "locale" / "en" / "LC_MESSAGES" / "django.po"
        mo = po.with_suffix(".mo")
        self.assertTrue(mo.exists(), "compile the catalog: python manage.py compilemessages")
        self.assertGreaterEqual(mo.stat().st_mtime, po.stat().st_mtime - 1, "the .mo file is older than the .po")
        text = po.read_text(encoding="utf-8")
        self.assertNotIn("#, fuzzy\nmsgid \"", text.split("\n\n", 1)[1])
        blocks = [b for b in text.split("\n\n")[1:] if "msgid" in b]
        empty = [b for b in blocks if b.rstrip().endswith('msgstr ""') or 'msgstr[0] ""\n' in b + "\n"]
        self.assertEqual(empty, [])

    def test_filtrul_lower_ro(self):
        t = Template("{{ v|lower_ro }}")
        with translation.override("ro"):
            self.assertEqual(t.render(Context({"v": "Decembrie"})), "decembrie")
        with translation.override("en"):
            self.assertEqual(t.render(Context({"v": "December"})), "December")

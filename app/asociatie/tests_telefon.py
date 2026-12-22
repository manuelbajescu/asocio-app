"""Phone numbers are grouped for reading on screen; what is stored, sent and logged in with doesn't change."""
from django.template import Context, Template
from django.test import SimpleTestCase

from accounts.models import Mesaj, ResetareParola, User
from accounts.telefon import formateaza, normalizeaza

from .forms import PersoanaForm
from .models import AcordComunicare
from .servicii import acorda
from .tests import PAROLA, Baza

GRUPAT = "0722\u00a0111\u00a0222"


class FormateazaTests(SimpleTestCase):
    def test_grupare(self):
        for stocat, afisat in {
            "0722123456": "0722 123 456",
            "0213123456": "021 312 3456",
            "0256123456": "0256 123 456",
            "+12025550123": "+1 202 555 0123",
            "+39312345678": "+39 312 345 678",
            "+37369123456": "+373 691 234 56",
        }.items():
            self.assertEqual(formateaza(stocat, " "), afisat)

    def test_ce_nu_e_telefon_ramane_neschimbat(self):
        for text in ("", None, "112", "ion@exemplu.ro", "Ion Stan", "0722 123 456 / 0722 123 457"):
            self.assertEqual(formateaza(text), text)

    def test_se_intoarce_la_forma_stocata_si_incape_in_camp(self):
        for cod in ("1", "44", "373"):
            for lungime in range(8, 16):
                tel = "+" + (cod + "2345678901234567")[:lungime]
                self.assertEqual(normalizeaza(formateaza(tel)), tel)
                self.assertLessEqual(len(formateaza(tel)), 20)

    def test_filtrul(self):
        t = Template('{{ v|telefon|default:"–" }}')
        self.assertEqual(t.render(Context({"v": "0722111222"})), GRUPAT)
        self.assertEqual(t.render(Context({"v": ""})), "–")
        self.assertEqual(t.render(Context({"v": None})), "–")
        self.assertEqual(t.render(Context({"v": User(username="x", telefon="0722111222")})), GRUPAT)
        self.assertEqual(t.render(Context({"v": "<b>"})), "&lt;b&gt;")


class AfisareTests(Baza):
    def test_paginile_arata_numarul_grupat(self):
        acorda(None, self.prop, "sms", AcordComunicare.Mod.APLICATIE)
        Mesaj.objects.create(canal="sms", destinatar="0722111222", persoana=self.prop)
        self.client.force_login(self.u_pres)
        for url in (f"/persoane/{self.prop.pk}/", "/apartamente/", "/mesaje/"):
            r = self.client.get(url)
            self.assertContains(r, GRUPAT, msg_prefix=url)
            # Only the audit log keeps the raw number: its entries are records, shown as they were written.
            inregistrari = r.content.decode().count("(0722111222)")
            self.assertContains(r, "0722111222", count=inregistrari, msg_prefix=url)
        self.client.force_login(self.u_prop)
        self.assertContains(self.client.get("/profil/"), GRUPAT)
        # The recorded consent keeps the number exactly as it was agreed to.
        acord = self.prop.acord_activ("sms")
        self.assertEqual(acord.contact, "0722111222")
        self.assertIn("0722111222", acord.text)

    def test_contul_din_linkul_de_resetare(self):
        self.u_prop.email = None
        self.u_prop.save()
        _r, token = ResetareParola.creeaza(self.u_prop, "sms")
        self.assertContains(self.client.get(f"/parola-noua/{token}/"), f"<strong>{GRUPAT}</strong>")

    def test_formularul_nu_schimba_valoarea_stocata(self):
        self.client.force_login(self.u_pres)
        acorda(None, self.prop, "sms", AcordComunicare.Mod.APLICATIE)
        url = f"/persoane/{self.prop.pk}/editeaza/"
        self.assertContains(self.client.get(url), 'value="0722 111 222"')
        self.client.post(url, {"prenume": "Ion", "nume": "Stan", "email": "ion@exemplu.ro",
                               "telefon": "0722 111 222", "observatii": ""})
        self.prop.refresh_from_db()
        self.assertEqual(self.prop.telefon, "0722111222")
        self.assertIsNotNone(self.prop.acord_activ("sms"))  # same number: the consent isn't withdrawn

    def test_numarul_copiat_din_pagina_merge_la_autentificare(self):
        self.assertTrue(self.client.login(username=GRUPAT, password=PAROLA))

    def test_numarul_gresit_ramane_cum_a_fost_scris(self):
        form = PersoanaForm(data={"prenume": "Ion", "nume": "Stan", "telefon": "0722-11"})
        self.assertFalse(form.is_valid())
        self.assertIn('value="0722-11"', str(form["telefon"]))

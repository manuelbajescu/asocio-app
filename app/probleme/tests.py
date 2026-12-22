import io
import json
import shutil
import tempfile
from unittest import mock

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import override_settings

from accounts.models import Mesaj
from asociatie.models import Eveniment, Mandat
from asociatie.tests import Baza as BazaAsociatie
from core.statistici import statistici

from .models import Problema
from .servicii import MAX_PE_ZI, pagina_sigura

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 40


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", ASOCIO_SLUG="bloc-test",
                   ASOCIO_BASE_URL="https://test.asocio.ro", ASOCIO_SUPPORT_EMAIL="suport@exemplu.ro",
                   ASOCIO_VERSION="sha-1a2b3c4")
class Baza(BazaAsociatie):
    def setUp(self):
        super().setUp()
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        s = override_settings(MEDIA_ROOT=media)
        s.enable()
        self.addCleanup(s.disable)

    def trimite(self, user, **date):
        self.client.force_login(user)
        return self.client.post("/probleme/noua/", {"text": "Nu pot deschide\ndocumentul.", **date},
                                HTTP_USER_AGENT="Firefox Test")

    def comanda(self, *args):
        out = io.StringIO()
        call_command("probleme", *args, stdout=out)
        return out.getvalue()


class RaportareTests(Baza):
    def test_problema_aplicatiei_ajunge_pe_email_cu_context_si_captura(self):
        r = self.trimite(self.u_prop, destinatie="app", de="/documente/?q=Popescu",
                         captura=SimpleUploadedFile("Ion acasa.png", PNG))
        self.assertRedirects(r, "/probleme/")
        p = Problema.objects.get()
        self.assertEqual((p.autor_nume, p.rol, p.pagina, p.versiune, p.browser, p.email_stare),
                         ("Ion Stan", "proprietar", "/documente/", "sha-1a2b3c4", "Firefox Test", "trimis"))
        m = mail.outbox[0]
        self.assertEqual((m.to, m.reply_to), (["suport@exemplu.ro"], ["ion@exemplu.ro"]))
        self.assertEqual(m.subject, "[bloc-test] Problemă: Nu pot deschide documentul.")
        self.assertIn("https://test.asocio.ro/documente/", m.body)
        self.assertNotIn("Popescu", m.body)
        self.assertEqual(m.attachments[0][1:], (PNG, "image/png"))
        self.assertNotIn("acasa", m.attachments[0][0])
        self.assertFalse(Mesaj.objects.exists())  # not on the association's bill

    def test_problema_din_bloc_ajunge_doar_la_presedinte(self):
        self.trimite(self.u_prop, destinatie="bloc")
        self.assertEqual([m.to for m in mail.outbox], [["ana@exemplu.ro"]])
        self.assertIn("https://test.asocio.ro/probleme/", mail.outbox[0].body)
        self.assertEqual(Mesaj.objects.get().scop, "sesizare")
        self.assertEqual(self.comanda("urmatoarea"), "")
        self.assertEqual(statistici()["probleme_noi"], 0)

    def test_emailul_esuat_nu_pierde_raportul(self):
        with mock.patch("probleme.servicii.EmailMessage.send", side_effect=OSError("SMTP")), \
                self.assertLogs("probleme.servicii", "ERROR"):
            r = self.trimite(self.u_prop, destinatie="app")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Problema.objects.get().email_stare, "eroare")
        self.assertContains(self.client.get("/probleme/"), "suport@exemplu.ro")
        self.assertEqual(statistici()["probleme_noi"], 1)

    def test_presedintele_raporteaza_doar_despre_aplicatie(self):
        self.client.force_login(self.u_pres)
        self.assertNotContains(self.client.get("/probleme/noua/"), 'value="bloc"')
        self.trimite(self.u_pres, destinatie="bloc")
        self.assertEqual(Problema.objects.get().destinatie, "app")

    @override_settings(ASOCIO_SUPPORT_EMAIL="")
    def test_fara_adresa_de_suport_ramane_doar_presedintele(self):
        self.client.force_login(self.u_prop)
        self.assertNotContains(self.client.get("/probleme/noua/"), 'value="app"')
        self.trimite(self.u_prop, destinatie="app")
        self.assertEqual(Problema.objects.get().destinatie, "bloc")
        self.client.force_login(self.u_pres)
        self.assertRedirects(self.client.get("/probleme/noua/"), "/probleme/")

    def test_captura_verificata_dupa_continut(self):
        r = self.trimite(self.u_prop, destinatie="app", captura=SimpleUploadedFile("x.png", b"<svg onload=1>"))
        self.assertContains(r, "Alege o imagine PNG")
        r = self.trimite(self.u_prop, destinatie="app",
                         captura=SimpleUploadedFile("x.png", PNG + b"0" * 5 * 1024 * 1024))
        self.assertContains(r, "peste 5 MB")
        self.assertFalse(Problema.objects.exists())

    def test_limita_pe_zi(self):
        for _ in range(MAX_PE_ZI + 1):
            r = self.trimite(self.u_prop, destinatie="app")
        self.assertContains(r, "în ultimele 24 de ore")
        self.assertEqual(Problema.objects.count(), MAX_PE_ZI)

    def test_cere_autentificare(self):
        for url in ("/probleme/", "/probleme/noua/"):
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_pagina_fara_tokenuri_si_fara_adrese_straine(self):
        self.assertEqual(pagina_sigura("/p/secret-abc/"), "/p/…/")
        self.assertEqual(pagina_sigura("/inrolare/secret-abc/"), "/inrolare/…/")
        self.assertEqual(pagina_sigura("/sedinte/?x=1#y"), "/sedinte/")
        for cale in ("https://rau.ro/", "//rau.ro", "/nu-exista/secret", "", None):
            self.assertEqual(pagina_sigura(cale), "")

    def test_meniul_trimite_pagina_curenta(self):
        self.client.force_login(self.u_prop)
        self.assertContains(self.client.get("/documente/"), "/probleme/noua/?de=/documente/")


class AccesTests(Baza):
    def test_cine_vede_captura(self):
        for destinatie, presedinte in (("app", 404), ("bloc", 200)):
            self.trimite(self.u_prop, destinatie=destinatie, captura=SimpleUploadedFile("x.png", PNG))
            url = f"/probleme/{Problema.objects.latest('pk').pk}/captura/"
            r = self.client.get(url)
            self.assertEqual((r.status_code, r["Content-Type"]), (200, "image/png"))
            r.close()
            self.client.force_login(self.u_cenz)
            self.assertEqual(self.client.get(url).status_code, 404)
            self.client.force_login(self.u_pres)
            r = self.client.get(url)
            self.assertEqual(r.status_code, presedinte)
            r.close()

    def test_presedintele_vede_si_rezolva_doar_sesizarile_din_bloc(self):
        self.trimite(self.u_prop, destinatie="bloc", text="Becul de la etajul 3")
        self.trimite(self.u_prop, destinatie="app", text="Eroare la vot")
        bloc, app = Problema.objects.get(destinatie="bloc"), Problema.objects.get(destinatie="app")
        self.assertEqual(self.client.post(f"/probleme/{bloc.pk}/rezolvata/").status_code, 403)
        self.client.force_login(self.u_cenz)
        self.assertNotContains(self.client.get("/probleme/"), "Becul")
        self.client.force_login(self.u_pres)
        self.assertContains(self.client.get("/"), "O sesizare nerezolvată")
        r = self.client.get("/probleme/")
        self.assertContains(r, "Becul de la etajul 3")
        self.assertNotContains(r, "Eroare la vot")
        self.assertEqual(self.client.post(f"/probleme/{app.pk}/rezolvata/").status_code, 404)
        self.client.post(f"/probleme/{bloc.pk}/rezolvata/")
        bloc.refresh_from_db()
        self.assertEqual(bloc.rezolvata_de, self.u_pres)
        self.assertTrue(Eveniment.objects.filter(actiune="sesizare_rezolvata").exists())
        self.assertNotContains(self.client.get("/"), "O sesizare nerezolvată")
        self.client.post(f"/probleme/{bloc.pk}/rezolvata/")
        bloc.refresh_from_db()
        self.assertIsNone(bloc.rezolvata_la)


class ConsolaTests(Baza):
    def test_predarea_in_doi_pasi(self):
        self.trimite(self.u_prop, destinatie="app", text="Prima", captura=SimpleUploadedFile("x.png", PNG))
        self.trimite(self.u_prop, destinatie="app", text="A doua")
        self.assertEqual(statistici()["probleme_noi"], 2)
        d = json.loads(self.comanda("urmatoarea"))
        self.assertEqual((d["text"], d["autor_nume"], d["captura"]["tip"]), ("Prima", "Ion Stan", "image/png"))
        self.assertEqual(json.loads(self.comanda("urmatoarea"))["cod"], d["cod"])  # not confirmed yet
        self.comanda("preluata", d["cod"])
        d2 = json.loads(self.comanda("urmatoarea"))
        self.assertEqual((d2["text"], d2["captura"]), ("A doua", None))
        self.comanda("preluata", d2["cod"])
        self.assertEqual(self.comanda("urmatoarea"), "")

    def test_starea_din_consola_se_vede_la_cel_care_a_raportat(self):
        self.trimite(self.u_prop, destinatie="app")
        p = Problema.objects.get()
        self.assertContains(self.client.get("/probleme/"), '<span class="chip">trimis</span>')
        for stare, eticheta in (("in_lucru", "în lucru"), ("rezolvata", "rezolvată"), ("noua", "trimis")):
            self.comanda("stare", str(p.cod), stare)
            self.assertContains(self.client.get("/probleme/"), f">{eticheta}</span>")
        with self.assertRaises(CommandError):
            self.comanda("stare", str(p.cod), "altceva")

    def test_consola_nu_schimba_sesizarile_din_bloc(self):
        self.trimite(self.u_prop, destinatie="bloc")
        self.comanda("stare", str(Problema.objects.get().cod), "rezolvata")
        self.assertEqual(Problema.objects.get().stare_suport, "noua")

    def test_captura_lipsa_nu_blocheaza_coada(self):
        self.trimite(self.u_prop, destinatie="app", captura=SimpleUploadedFile("x.png", PNG))
        Problema.objects.update(captura="probleme/lipsa.png")
        with self.assertLogs("probleme.servicii", "WARNING"):
            self.assertIsNone(json.loads(self.comanda("urmatoarea"))["captura"])

    @override_settings(ASOCIO_DEMO=True)
    def test_demo_nu_preda_nimic(self):
        self.trimite(self.u_prop, destinatie="app")
        self.assertEqual(Problema.objects.get().email_stare, "simulat")
        self.assertEqual(self.comanda("urmatoarea"), "")

    def test_fara_presedinte_sesizarea_asteapta(self):
        Mandat.objects.all().delete()
        self.trimite(self.u_prop, destinatie="bloc")
        self.assertEqual(len(mail.outbox), 0)
        self.assertTrue(Problema.objects.exists())

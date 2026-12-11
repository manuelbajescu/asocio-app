import re

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import RequestFactory, override_settings

from asociatie.models import Eveniment
from sedinte.tests import Baza as BazaSedinte
from verificare.models import Verificare
from verificare.servicii import verifica_lant

from .models import Document, Informare, Notificare


def ultimul_cod():
    m = re.search(r"\b(\d{6})\b", mail.outbox[-1].body)
    return m.group(1)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SMS_PROVIDER="console",
                   ASOCIO_BASE_URL="https://test.asocio.ro")
class Baza(BazaSedinte):
    def document_publicat(self, **kw):
        self.client.force_login(self.u_pres)
        date = {"titlu": "Regulamentul condominiului", "categorie": "regulament", "emitent": "comitet",
                "destinatari": "proprietari", "cere_confirmare": "on", "text": "Art. 1. Liniștea în bloc."}
        date.update(kw)
        r = self.client.post("/documente/nou/", date)
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context.get("form").errors)
        doc = Document.objects.latest("pk")
        self.client.post(f"/documente/{doc.pk}/publica/", {"electronic": "1"})
        doc.refresh_from_db()
        self.client.logout()
        return doc

    def informarea(self, doc, persoana):
        return Informare.objects.get(versiune=doc.versiune_publicata(), persoana=persoana)


class PublicareTest(Baza):
    def test_ciorna_e_vizibila_doar_conducerii(self):
        self.client.force_login(self.u_pres)
        self.client.post("/documente/nou/", {"titlu": "Contract curățenie", "categorie": "contract",
                                             "emitent": "comitet", "destinatari": "proprietari", "text": "x"})
        doc = Document.objects.get()
        self.assertEqual(doc.stare, "ciorna")
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get(f"/documente/{doc.pk}/").status_code, 403)
        self.assertEqual(self.client.get("/documente/nou/").status_code, 403)
        self.client.force_login(self.u_cenz)
        self.assertEqual(self.client.get(f"/documente/{doc.pk}/").status_code, 200)

    def test_publicare_fixeaza_lista_si_trimite_doar_cu_acord(self):
        mail.outbox.clear()
        doc = self.document_publicat()
        v = doc.versiune_publicata()
        self.assertEqual(doc.stare, "publicat")
        self.assertEqual(len(v.amprenta), 64)
        # 5 owners (pres, prop, 2 co-owners, fara); not the external auditor
        self.assertEqual(v.informari.count(), 5)
        self.assertFalse(v.informari.filter(persoana=self.cenz).exists())
        notif = Notificare.objects.all()
        self.assertEqual({(n.informare.persoana_id, n.canal) for n in notif},
                         {(self.prop.pk, "email"), (self.prop.pk, "sms")})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("https://test.asocio.ro/d/", mail.outbox[0].body)

    def test_pagina_conducere_arata_kpi_si_filtre(self):
        doc = self.document_publicat()
        self.client.force_login(self.u_pres)
        r = self.client.get(f"/documente/{doc.pk}/?f=nedeschis")
        self.assertContains(r, "Luat la cunoștință")
        self.assertContains(r, "Trimite reamintire (5)")
        self.assertEqual(len(r.context["randuri"]), 5)

    def test_reamintire_nu_se_repeta_in_12_ore(self):
        doc = self.document_publicat()
        self.client.force_login(self.u_pres)
        n = Notificare.objects.count()
        self.client.post(f"/documente/{doc.pk}/reamintire/")
        self.assertEqual(Notificare.objects.count(), n)  # just received it at publication
        Notificare.objects.update(trimis_la=doc.publicat_la.replace(year=2020))
        self.client.post(f"/documente/{doc.pk}/reamintire/")
        self.assertEqual(Notificare.objects.count(), n + 2)
        self.assertEqual(Notificare.objects.filter(tip="reamintire").count(), 2)


class ConfirmareVerificataTest(Baza):
    def test_fara_cod_nu_se_confirma(self):
        doc = self.document_publicat()
        self.client.force_login(self.u_prop)
        self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "cod", "cod": "123456"})
        self.assertIsNone(self.informarea(doc, self.prop).confirmat_la)
        # not without the "I have read" checkbox either
        r = self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "trimite", "canal": "email"})
        self.assertContains(r, "Bifează întâi")
        self.assertFalse(Verificare.objects.exists())

    def test_flux_complet_cu_cod_pe_email(self):
        doc = self.document_publicat()
        self.client.force_login(self.u_prop)
        mail.outbox.clear()
        r = self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "trimite", "canal": "email", "bifa": "1"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(mail.outbox[0].to, ["ion@exemplu.ro"])
        self.assertIn("Regulamentul condominiului", mail.outbox[0].body)
        cod = ultimul_cod()
        v = Verificare.objects.get()
        self.assertNotIn(cod, v.cod_hash)
        r = self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "cod", "cod": "000000" if cod != "000000" else "111111"})
        self.assertContains(r, "Codul nu e corect")
        self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "cod", "cod": cod})
        inf = self.informarea(doc, self.prop)
        self.assertIsNotNone(inf.confirmat_la)
        self.assertEqual(inf.mod, "aplicatie")
        v.refresh_from_db()
        self.assertEqual(inf.verificare, v)
        self.assertEqual(v.hash_continut, doc.versiune_publicata().amprenta)
        self.assertEqual(v.nr_lant, 1)
        self.assertEqual(v.utilizator, self.u_prop)
        self.assertIsNotNone(v.folosita_la)
        self.assertTrue(Eveniment.objects.filter(actiune="document_confirmat").exists())
        # the proof is visible to the owner, not to another owner
        self.assertContains(self.client.get(f"/documente/{doc.pk}/informari/{inf.pk}/dovada/"), v.cod_dovada)

    def test_versiune_noua_invalideaza_codul_in_asteptare(self):
        doc = self.document_publicat()
        self.client.force_login(self.u_prop)
        self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "trimite", "canal": "email", "bifa": "1"})
        cod = ultimul_cod()
        self.client.force_login(self.u_pres)
        r = self.client.post(f"/documente/{doc.pk}/versiune-noua/", {"text": "Art. 1. Liniștea, modificat.",
                                                                     "nota": "Ore noi de liniște"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(doc.versiune_publicata().numar, 2)
        self.client.force_login(self.u_prop)
        # the code was for v1; there is no pending verification for v2
        self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "cod", "cod": cod})
        self.assertIsNone(self.informarea(doc, self.prop).confirmat_la)
        self.assertFalse(Verificare.objects.filter(verificata_la__isnull=False).exists())

    def test_hash_diferit_refuza(self):
        from verificare import servicii as vs
        doc = self.document_publicat()
        v_doc = doc.versiune_publicata()
        req = RequestFactory().post("/")
        req.user = self.u_prop
        v, cod = vs.trimite_cod(req, self.prop, canal="email", scop="x", obiect="document:x", descriere="test",
                                hash_continut=v_doc.amprenta)
        with self.assertRaises(vs.EroareVerificare):
            vs.confirma(req, v, cod, "f" * 64)

    def test_linkul_din_email_marcheaza_deschis_dar_cere_cod(self):
        doc = self.document_publicat()
        token = re.search(r"/d/([^/\s]+)/", mail.outbox[-1].body).group(1)
        r = self.client.get(f"/d/{token}/")
        self.assertContains(r, "Am luat la cunoștință")
        inf = self.informarea(doc, self.prop)
        self.assertIsNotNone(inf.deschis_la)
        self.client.post(f"/d/{token}/", {"pas": "trimite", "canal": "email", "bifa": "1"})
        self.client.post(f"/d/{token}/", {"pas": "cod", "cod": ultimul_cod()})
        inf.refresh_from_db()
        self.assertIsNotNone(inf.confirmat_la)
        self.assertTrue(inf.prin_link)
        self.assertIsNone(inf.verificare.utilizator)

    def test_limita_de_coduri_pe_ora(self):
        doc = self.document_publicat()
        self.client.force_login(self.u_prop)
        for _ in range(6):
            self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "trimite", "canal": "email", "bifa": "1"})
        r = self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "trimite", "canal": "email", "bifa": "1"})
        self.assertContains(r, "prea multe coduri")

    @override_settings(ASOCIO_DEMO=True)
    def test_demo_arata_codul_pe_ecran(self):
        doc = self.document_publicat()
        self.client.force_login(self.u_prop)
        self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "trimite", "canal": "sms", "bifa": "1"})
        r = self.client.get(f"/documente/{doc.pk}/?vezi=cititor")
        self.assertContains(r, "Instanță demo")
        cod = r.context["vp"].cod_demo
        self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "cod", "cod": cod})
        self.assertEqual(self.informarea(doc, self.prop).verificare.canal, "sms")


class LantSiHartieTest(Baza):
    def _confirma(self, doc, u, persoana):
        self.client.force_login(u)
        self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "trimite", "canal": "email", "bifa": "1"})
        self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "cod", "cod": ultimul_cod()})
        return self.informarea(doc, persoana)

    def test_lantul_detecteaza_modificari(self):
        doc = self.document_publicat()
        a = self._confirma(doc, self.u_prop, self.prop)
        b = self._confirma(doc, self.u_pres, self.pres)
        self.assertEqual(b.verificare.hash_anterior, a.verificare.hash_dovada)
        self.assertEqual(verifica_lant(), (2, []))
        call_command("verifica_dovezi", stdout=open("/dev/null", "w"))
        Verificare.objects.filter(pk=a.verificare.pk).update(ip="10.0.0.99")
        n, probleme = verifica_lant()
        self.assertTrue(any("modificat" in p for p in probleme))

    def test_borderou_pe_hartie(self):
        doc = self.document_publicat()
        inf = self.informarea(doc, self.co1)
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.post(f"/documente/{doc.pk}/informari/{inf.pk}/hartie/").status_code, 403)
        self.client.force_login(self.u_pres)
        self.assertContains(self.client.get(f"/documente/{doc.pk}/borderou/?doar=neconfirmati"), "RUSU")
        self.client.post(f"/documente/{doc.pk}/informari/{inf.pk}/hartie/", {"data": "2026-12-05"})
        inf.refresh_from_db()
        self.assertEqual((inf.mod, str(inf.hartie_data)), ("hartie", "2026-12-05"))
        self.client.post(f"/documente/{doc.pk}/borderou/semnat/",
                         {"scan": SimpleUploadedFile("b.pdf", b"%PDF-1.4 x", content_type="application/pdf")})
        self.assertTrue(doc.versiune_publicata().borderou_scan)
        r = self.client.get(f"/documente/{doc.pk}/")
        self.assertEqual(r.context["st"]["hartie"], 1)

    def test_proprietarul_vede_doar_documentele_lui(self):
        intern = self.document_publicat(titlu="Ofertă interne", destinatari="conducere")
        public = self.document_publicat(titlu="Raportul cenzorului", categorie="raport_cenzor")
        self.client.force_login(self.u_prop)
        r = self.client.get("/documente/")
        self.assertContains(r, "Raportul cenzorului")
        self.assertNotContains(r, "Ofertă interne")
        self.assertEqual(self.client.get(f"/documente/{intern.pk}/").status_code, 403)
        self.assertEqual(self.client.get(f"/documente/{public.pk}/").status_code, 200)


class SemnaturaOlografaTest(Baza):
    """Documents that ask for a handwritten signature drawn on screen, on top of the one-time code."""

    def setUp(self):
        super().setUp()
        from verificare import exemplu_semnatura
        from verificare.semnatura import data_url
        self.png = exemplu_semnatura.genereaza(seed=7)
        self.semnatura = data_url(self.png)
        self.gol = data_url(exemplu_semnatura.genereaza(gol=True))

    def semneaza(self, doc, semnatura):
        self.client.force_login(self.u_prop)
        mail.outbox.clear()
        return self.client.post(f"/documente/{doc.pk}/confirma/",
                                {"pas": "trimite", "canal": "email", "bifa": "1", "semnatura": semnatura})

    def test_semnatura_ceruta_doar_cu_confirmare(self):
        self.client.force_login(self.u_pres)
        r = self.client.post("/documente/nou/", {"titlu": "Acord", "categorie": "hotarare", "emitent": "adunare",
                                                 "destinatari": "proprietari", "cere_semnatura": "on", "text": "x"})
        self.assertContains(r, "bifează și confirmarea")
        self.assertFalse(Document.objects.exists())

    def test_fara_semnatura_sau_cu_chenar_gol_nu_se_trimite_codul(self):
        doc = self.document_publicat(cere_semnatura="on")
        for valoare, mesaj in (("", "Semnează în chenar"), (self.gol, "prea scurtă"),
                               ("data:image/png;base64,AAAA", "nu a putut fi citită"),
                               ("data:image/jpeg;base64,/9j/", "nu a putut fi citită")):
            r = self.semneaza(doc, valoare)
            self.assertContains(r, mesaj)
        self.assertFalse(Verificare.objects.exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_flux_complet_semnatura_legata_de_cod_si_de_lant(self):
        from verificare.models import Semnatura, sha256
        from verificare.semnatura import hash_cu_semnatura
        doc = self.document_publicat(cere_semnatura="on")
        self.client.force_login(self.u_prop)
        r = self.client.get(f"/documente/{doc.pk}/")
        self.assertContains(r, "data-semnatura")
        self.assertContains(r, "Semnez și iau la cunoștință")
        r = self.semneaza(doc, self.semnatura)
        self.assertEqual(r.status_code, 302)
        self.assertIn("Semnez și am luat la cunoștință", mail.outbox[0].body)
        # the code page shows the signature being confirmed
        r = self.client.get(f"/documente/{doc.pk}/?vezi=cititor")
        self.assertContains(r, "Semnătura pe care o confirmi")
        self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "cod", "cod": ultimul_cod()})
        inf = self.informarea(doc, self.prop)
        self.assertIsNotNone(inf.confirmat_la)
        s = Semnatura.objects.get()
        self.assertEqual(bytes(s.imagine), self.png)
        self.assertEqual(s.verificare, inf.verificare)
        amprenta = doc.versiune_publicata().amprenta
        self.assertEqual(inf.verificare.hash_continut, hash_cu_semnatura(amprenta, sha256(self.png)))
        self.assertEqual(inf.nivel, ("confirmat", "Semnat"))
        self.assertEqual(verifica_lant(), (1, []))
        # the owner sees it, the president sees it in the proof and on the paper sheet
        r = self.client.get(f"/documente/{doc.pk}/?vezi=cititor")
        self.assertContains(r, "Ai semnat și ai luat la cunoștință")
        self.assertContains(r, 'class="semnatura-img"')
        self.client.force_login(self.u_pres)
        r = self.client.get(f"/documente/{doc.pk}/informari/{inf.pk}/dovada/")
        self.assertContains(r, "Semnătura olografă")
        self.assertTrue(r.context["potrivire"])
        self.assertTrue(r.context["sem_integra"])
        r = self.client.get(f"/documente/{doc.pk}/borderou/")
        self.assertContains(r, "semnat olograf în aplicație")
        self.assertContains(r, "data:image/png;base64,")
        self.assertEqual(Eveniment.objects.filter(actiune="document_confirmat").last().descriere.count("semnat olograf"), 1)

    def test_imaginea_inlocuita_se_vede(self):
        from verificare.models import Semnatura
        from verificare import exemplu_semnatura
        doc = self.document_publicat(cere_semnatura="on")
        self.semneaza(doc, self.semnatura)
        self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "cod", "cod": ultimul_cod()})
        Semnatura.objects.update(imagine=exemplu_semnatura.genereaza(seed=99))
        n, probleme = verifica_lant()
        self.assertEqual(len(probleme), 1)
        self.assertIn("imaginea semnăturii", probleme[0])
        inf = self.informarea(doc, self.prop)
        self.client.force_login(self.u_pres)
        r = self.client.get(f"/documente/{doc.pk}/informari/{inf.pk}/dovada/")
        self.assertFalse(r.context["sem_integra"])

    def test_semnatura_pierduta_din_sesiune_cere_reluarea(self):
        doc = self.document_publicat(cere_semnatura="on")
        self.semneaza(doc, self.semnatura)
        cod = ultimul_cod()
        s = self.client.session
        for k in [k for k in s.keys() if k.endswith(":semnatura")]:
            del s[k]
        s.save()
        self.client.post(f"/documente/{doc.pk}/confirma/", {"pas": "cod", "cod": cod})
        self.assertIsNone(self.informarea(doc, self.prop).confirmat_la)
        self.assertFalse(Verificare.objects.get().in_asteptare)

    def test_prin_linkul_primit(self):
        from verificare.models import Semnatura
        doc = self.document_publicat(cere_semnatura="on")
        notif = Notificare.objects.filter(informare__persoana=self.prop, canal="email").first()
        token = re.search(r"/d/([^/\s]+)/", mail.outbox[0].body).group(1)
        self.assertEqual(Notificare.din_token(token), notif)
        mail.outbox.clear()
        r = self.client.post(f"/d/{token}/", {"pas": "trimite", "canal": "email", "bifa": "1",
                                              "semnatura": self.semnatura})
        self.assertEqual(r.status_code, 302)
        self.client.post(f"/d/{token}/", {"pas": "cod", "cod": ultimul_cod()})
        inf = self.informarea(doc, self.prop)
        self.assertTrue(inf.prin_link)
        self.assertEqual(Semnatura.objects.get().verificare, inf.verificare)

    def test_document_fara_semnatura_nu_arata_chenarul(self):
        doc = self.document_publicat()
        self.client.force_login(self.u_prop)
        r = self.client.get(f"/documente/{doc.pk}/")
        self.assertNotContains(r, "data-semnatura")
        self.assertNotContains(r, "Doar pentru documentele care cer semnătură")

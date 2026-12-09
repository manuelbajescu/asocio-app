import io
import json
from unittest import mock

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from accounts.models import Invitatie, Mesaj, User
from accounts.sms import BirdSMS, SMSLinkSMS
from accounts.telefon import e164, normalizeaza

from . import permisiuni, servicii
from .models import AcordComunicare, Apartament, CodConfirmare, Eveniment, Mandat, Persoana, Proprietate, Scara

PAROLA = "o-parola-buna-77"


def cont(persoana, parola=PAROLA):
    u = User.objects.create(username=f"u{persoana.pk}", email=persoana.email or None,
                            telefon=persoana.telefon or None, first_name=persoana.prenume)
    u.set_password(parola)
    u.save()
    persoana.utilizator = u
    persoana.save()
    return u


class Baza(TestCase):
    def setUp(self):
        self.sc = Scara.objects.create(denumire="A")
        self.ap1 = Apartament.objects.create(scara=self.sc, numar="1", cota_parte="50")
        self.ap2 = Apartament.objects.create(scara=self.sc, numar="2", cota_parte="50")
        self.pres = Persoana.objects.create(prenume="Ana", nume="Popescu", email="ana@exemplu.ro")
        Proprietate.objects.create(persoana=self.pres, apartament=self.ap1)
        Mandat.objects.create(persoana=self.pres, rol="presedinte")
        self.u_pres = cont(self.pres)
        self.prop = Persoana.objects.create(prenume="Ion", nume="Stan", email="ion@exemplu.ro", telefon="0722111222")
        Proprietate.objects.create(persoana=self.prop, apartament=self.ap2)
        self.u_prop = cont(self.prop)
        self.cenz = Persoana.objects.create(prenume="Elena", nume="Radu", email="elena@exemplu.ro")
        Mandat.objects.create(persoana=self.cenz, rol="cenzor")
        self.u_cenz = cont(self.cenz)


class PermisiuniTests(Baza):
    def test_roluri_din_mandate_si_proprietati(self):
        self.assertEqual(permisiuni.roluri(self.u_pres), {"presedinte", "proprietar"})
        self.assertEqual(permisiuni.roluri(self.u_prop), {"proprietar"})
        self.assertEqual(permisiuni.roluri(self.u_cenz), {"cenzor"})

    def test_matrice(self):
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get("/apartamente/").status_code, 403)
        self.assertEqual(self.client.get("/acorduri/").status_code, 403)
        self.assertEqual(self.client.get("/profil/").status_code, 200)
        self.assertEqual(self.client.get("/asociatie/").status_code, 200)
        self.client.force_login(self.u_cenz)
        r = self.client.get("/apartamente/")
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "ion@exemplu.ro")  # the auditor doesn't see contacts
        self.assertEqual(self.client.get("/apartamente/nou/").status_code, 403)
        self.client.force_login(self.u_pres)
        self.assertContains(self.client.get("/apartamente/"), "ion@exemplu.ro")

    def test_anonim_e_trimis_la_autentificare(self):
        r = self.client.get("/apartamente/")
        self.assertRedirects(r, "/autentificare/?next=/apartamente/")

    def test_comitetul_doar_dintre_proprietari(self):
        self.client.force_login(self.u_pres)
        r = self.client.post("/roluri/", {"rol": "comitet", "persoana": self.cenz.pk, "data_inceput": "2026-01-10"})
        self.assertContains(r, "nu e proprietar")
        r = self.client.post("/roluri/", {"rol": "presedinte", "ext_prenume": "Dan", "ext_nume": "Extern",
                                          "data_inceput": "2026-01-10"})
        self.assertContains(r, "Doar cenzorul poate fi din afara")
        with self.assertRaises(ValueError):
            servicii.adauga_mandat(None, self.cenz, "presedinte", self.pres.mandate.get().data_inceput)
        self.assertEqual(Mandat.objects.filter(rol="presedinte", data_sfarsit__isnull=True).get().persoana, self.pres)

    def test_cenzor_din_exterior(self):
        self.client.force_login(self.u_pres)
        r = self.client.post("/roluri/", {"rol": "cenzor", "ext_prenume": "Dan", "ext_nume": "Expert",
                                          "ext_email": "dan@expert.ro", "ext_telefon": "0744 555 666",
                                          "data_inceput": "2026-01-10", "hotarare": "Hotărârea AG nr. 1"})
        self.assertRedirects(r, "/roluri/")
        p = Persoana.objects.get(nume="Expert")
        self.assertEqual((p.email, p.telefon), ("dan@expert.ro", "0744555666"))
        self.assertFalse(p.proprietati.exists())
        self.assertNotIn(p, Persoana.proprietari_actuali())
        self.assertContains(self.client.get("/roluri/"), "Din afara asociației")
        # can be invited and only gets the auditor role
        _, token, _ = servicii.invita(None, p)
        self.client.logout()
        self.client.post(f"/inrolare/{token}/", {"parola1": PAROLA, "parola2": PAROLA})
        p.refresh_from_db()
        self.assertEqual(permisiuni.roluri(p.utilizator), {"cenzor"})
        self.assertEqual(p.utilizator.rol, "cenzor")

    def test_cenzor_extern_cu_contact_duplicat(self):
        self.client.force_login(self.u_pres)
        r = self.client.post("/roluri/", {"rol": "cenzor", "ext_prenume": "Dan", "ext_nume": "Expert",
                                          "ext_email": "ion@exemplu.ro", "data_inceput": "2026-01-10"})
        self.assertContains(r, "deja folosită")
        self.assertFalse(Persoana.objects.filter(nume="Expert").exists())

    def test_mandat_nou_de_presedinte_il_incheie_pe_cel_vechi(self):
        servicii.adauga_mandat(None, self.prop, "presedinte", self.pres.mandate.get().data_inceput)
        self.assertFalse(self.pres.mandate_active().exists())
        self.u_prop.refresh_from_db()
        self.assertEqual(self.u_prop.rol, "presedinte")


class ApartamenteTests(Baza):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.u_pres)

    def test_adauga_apartament_si_proprietar(self):
        r = self.client.post("/apartamente/nou/", {"scara_noua": "B", "numar": "10", "cota_parte": "1,5"})
        ap = Apartament.objects.get(numar="10")
        self.assertRedirects(r, f"/apartamente/{ap.pk}/")
        self.assertEqual(ap.scara.denumire, "B")
        r = self.client.post(f"/apartamente/{ap.pk}/proprietar/", {
            "p-prenume": "Maria", "p-nume": "Ene", "p-email": "Maria@Exemplu.ro", "p-telefon": "+40 744 000 111",
            "pr-tip": "proprietar", "pr-data_inceput": "2024-01-10", "pr-contact_principal": "on"})
        p = Persoana.objects.get(nume="Ene")
        self.assertRedirects(r, f"/persoane/{p.pk}/")
        self.assertEqual((p.email, p.telefon), ("maria@exemplu.ro", "0744000111"))

    def test_contact_duplicat_respins(self):
        r = self.client.post(f"/apartamente/{self.ap2.pk}/proprietar/", {
            "p-prenume": "X", "p-nume": "Y", "p-email": "ion@exemplu.ro", "pr-tip": "proprietar",
            "pr-data_inceput": "2024-01-10"})
        self.assertContains(r, "deja folosită")

    def test_import_csv(self):
        csv = ("scara;apartament;etaj;camere;suprafata;cota_parte;prenume;nume;email;telefon;calitate\n"
               "B;5;1;2;50,5;2,25;Dan;Mihai;dan@exemplu.ro;0733 000 001;proprietar\n"
               "B;5;;;;;Ioana;Mihai;;0733000002;coproprietar\n")
        r = self.client.post("/apartamente/import/", {"fisier": SimpleUploadedFile("a.csv", csv.encode())})
        self.assertRedirects(r, "/apartamente/")
        ap = Apartament.objects.get(scara__denumire="B", numar="5")
        self.assertEqual(str(ap.cota_parte), "2.2500")
        self.assertEqual(ap.proprietati_active().count(), 2)
        # re-importing does not duplicate
        self.client.post("/apartamente/import/", {"fisier": SimpleUploadedFile("a.csv", csv.encode())})
        self.assertEqual(ap.proprietati_active().count(), 2)

    def test_import_cu_erori_nu_salveaza_nimic(self):
        csv = "apartament;cota_parte\n7;1,5\n8;abc\n"
        r = self.client.post("/apartamente/import/", {"fisier": SimpleUploadedFile("a.csv", csv.encode())})
        self.assertContains(r, "Rândul 3")
        self.assertFalse(Apartament.objects.filter(numar="7").exists())

    def test_proprietate_incheiata(self):
        pr = self.prop.proprietati.get()
        self.client.post(f"/proprietati/{pr.pk}/incheie/")
        pr.refresh_from_db()
        self.assertIsNotNone(pr.data_sfarsit)


@override_settings(ASOCIO_BASE_URL="https://bloc.asocio.ro")
class InvitatiiTests(Baza):
    def setUp(self):
        super().setUp()
        self.nou = Persoana.objects.create(prenume="Radu", nume="Vlad", email="radu@exemplu.ro")
        Proprietate.objects.create(persoana=self.nou, apartament=self.ap2, tip="coproprietar")
        self.fara = Persoana.objects.create(prenume="Fara", nume="Contact")
        Proprietate.objects.create(persoana=self.fara, apartament=self.ap2, tip="coproprietar")
        self.client.force_login(self.u_pres)

    def test_invitatie_individuala_si_inrolare_legata_de_persoana(self):
        self.assertEqual(self.nou.stare_inrolare[0], "neinvitat")
        self.client.post(f"/persoane/{self.nou.pk}/invita/", {"canal": "email"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(self.nou.stare_inrolare[0], "invitat")
        token = mail.outbox[0].body.split("/inrolare/")[1].split("/")[0]
        self.client.logout()
        r = self.client.post(f"/inrolare/{token}/", {"parola1": PAROLA, "parola2": PAROLA})
        self.assertRedirects(r, "/profil/")
        self.nou.refresh_from_db()
        self.assertIsNotNone(self.nou.utilizator)
        self.assertEqual(self.nou.stare_inrolare[0], "inrolat")
        self.assertEqual(permisiuni.roluri(self.nou.utilizator), {"proprietar"})
        self.assertTrue(Eveniment.objects.filter(actiune="inrolare", persoana=self.nou).exists())
        self.assertEqual(Mesaj.objects.filter(persoana=self.nou).count(), 1)

    def test_retrimiterea_anuleaza_linkul_vechi(self):
        _, t1, _ = servicii.invita(None, self.nou)
        _, t2, _ = servicii.invita(None, self.nou)
        self.client.logout()
        self.assertEqual(self.client.get(f"/inrolare/{t1}/").status_code, 410)
        self.assertEqual(self.client.get(f"/inrolare/{t2}/").status_code, 200)

    def test_invitatii_in_grup(self):
        r = self.client.post("/invitatii/trimite/", {"toti": "1"})
        self.assertRedirects(r, "/apartamente/")
        self.assertEqual(len(mail.outbox), 1)  # only Radu: the others are enrolled or have no contact
        self.assertEqual(Invitatie.objects.get().persoana, self.nou)

    def test_redirect_doar_in_aplicatie(self):
        r = self.client.post("/invitatii/trimite/", {"persoane": [], "inapoi": "https://evil.example/"})
        self.assertRedirects(r, "/apartamente/")
        r = self.client.post("/invitatii/trimite/", {"persoane": [], "inapoi": "/apartamente/?scara=A"})
        self.assertRedirects(r, "/apartamente/?scara=A")

    def test_inrolarea_nu_preia_contul_altcuiva(self):
        self.nou.email = "ion@exemplu.ro"  # Ion's account
        self.nou.save()
        _, token, _ = servicii.invita(None, self.nou)
        self.client.logout()
        r = self.client.post(f"/inrolare/{token}/", {"parola1": PAROLA, "parola2": PAROLA})
        self.assertContains(r, "Există deja un cont")
        self.assertTrue(User.objects.get(email="ion@exemplu.ro").check_password(PAROLA))
        self.assertIsNone(Persoana.objects.get(pk=self.nou.pk).utilizator)

    @override_settings(ASOCIO_DEMO=True)
    def test_demo_arata_linkul(self):
        r = self.client.post(f"/persoane/{self.nou.pk}/invita/", {"canal": "email"}, follow=True)
        self.assertContains(r, "https://bloc.asocio.ro/inrolare/")
        self.assertEqual(Mesaj.objects.get().stare, "simulat")


class AcordTests(Baza):
    def test_acord_in_aplicatie_cu_cod(self):
        self.client.force_login(self.u_prop)
        r = self.client.post("/profil/acord/sms/", {"accept": "on"})
        self.assertRedirects(r, "/profil/acord/sms/confirma/")
        cod_obj = CodConfirmare.objects.get()
        self.assertEqual(cod_obj.contact, "0722111222")
        with mock.patch("asociatie.models.secrets.randbelow", return_value=123456):
            servicii.trimite_cod(self.prop, "sms")
        # the old code was cancelled, the session points to the new one
        s = self.client.session
        s["cod_acord"] = CodConfirmare.objects.latest("creat_la").pk
        s.save()
        r = self.client.post("/profil/acord/sms/confirma/", {"cod": "000000"})
        self.assertContains(r, "Codul nu e corect")
        r = self.client.post("/profil/acord/sms/confirma/", {"cod": "123456"})
        self.assertRedirects(r, "/profil/")
        a = self.prop.acord_activ("sms")
        self.assertEqual((a.mod, a.contact, a.versiune_text), ("aplicatie", "0722111222", 1))
        self.assertIn("0722111222", a.text)
        # withdrawal
        self.client.post("/profil/acord/sms/retrage/")
        self.assertIsNone(self.prop.acord_activ("sms"))
        self.assertEqual(AcordComunicare.objects.count(), 1)  # history is kept

    def test_cod_blocat_dupa_incercari(self):
        obj, cod = CodConfirmare.genereaza(self.prop, "email", self.prop.email)
        for _ in range(CodConfirmare.INCERCARI_MAXIME):
            obj.verifica("999999" if cod != "999999" else "000000")
        self.assertFalse(obj.verifica(cod))

    @override_settings(ASOCIO_DEMO=True)
    def test_demo_arata_codul(self):
        self.client.force_login(self.u_prop)
        r = self.client.post("/profil/acord/email/", {"accept": "on"}, follow=True)
        self.assertContains(r, "Codul tău este")

    def test_acord_pe_hartie_si_document_protejat(self):
        self.client.force_login(self.u_pres)
        pdf = SimpleUploadedFile("acord.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        r = self.client.post(f"/persoane/{self.prop.pk}/acord-hartie/",
                             {"canal": "email", "data_semnarii": "2026-12-01", "document": pdf})
        self.assertRedirects(r, f"/persoane/{self.prop.pk}/")
        a = self.prop.acord_activ("email")
        self.assertEqual(a.mod, "hartie")
        self.assertEqual(self.client.get(f"/acorduri/{a.pk}/document/").status_code, 200)
        alt = Persoana.objects.create(prenume="Alt", nume="Om", email="alt@exemplu.ro")
        Proprietate.objects.create(persoana=alt, apartament=self.ap2)
        self.client.force_login(cont(alt))
        self.assertEqual(self.client.get(f"/acorduri/{a.pk}/document/").status_code, 403)
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get(f"/acorduri/{a.pk}/document/").status_code, 200)
        a.document.delete()

    def test_fisier_care_nu_e_pdf_respins(self):
        self.client.force_login(self.u_pres)
        f = SimpleUploadedFile("acord.pdf", b"<html>", content_type="application/pdf")
        r = self.client.post(f"/persoane/{self.prop.pk}/acord-hartie/",
                             {"canal": "email", "data_semnarii": "2026-12-01", "document": f})
        self.assertContains(r, "nu pare a fi")

    def test_schimbarea_contactului_retrage_acordul(self):
        servicii.acorda(None, self.prop, "email", AcordComunicare.Mod.APLICATIE)
        self.client.force_login(self.u_pres)
        self.client.post(f"/persoane/{self.prop.pk}/editeaza/", {
            "prenume": "Ion", "nume": "Stan", "email": "ion.nou@exemplu.ro", "telefon": "0722111222"})
        self.assertIsNone(self.prop.acord_activ("email"))
        self.u_prop.refresh_from_db()
        self.assertEqual(self.u_prop.email, "ion.nou@exemplu.ro")


class TelefonSiSMSTests(TestCase):
    def test_normalizare(self):
        self.assertEqual(normalizeaza("+40 722-123.456"), "0722123456")
        self.assertEqual(normalizeaza("0040722123456"), "0722123456")
        self.assertEqual(e164("0722 123 456"), "+40722123456")

    def test_login_cu_telefon_in_alt_format(self):
        u = User.objects.create(username="x", telefon="0722111222")
        u.set_password(PAROLA)
        u.save()
        self.assertTrue(self.client.login(username="+40 722 111 222", password=PAROLA))

    @override_settings(SMS_API_KEY="bk_eu1_test", SMS_SENDER="Asocio", SMS_BIRD_PROFILE="")
    def test_bird_payload(self):
        b = BirdSMS()
        self.assertEqual(b.url, "https://eu1.platform.bird.com/v1/sms/messages")
        self.assertEqual(b.payload("0722123456", "salut"),
                         {"to": "+40722123456", "text": "salut", "category": "transactional", "from": "Asocio"})
        raspuns = mock.MagicMock()
        raspuns.__enter__.return_value.read.return_value = json.dumps({"id": "sms_01", "status": "accepted"}).encode()
        with mock.patch("urllib.request.urlopen", return_value=raspuns) as m:
            self.assertEqual(b.send("0722123456", "salut"), "sms_01")
        self.assertEqual(m.call_args.args[0].headers["Authorization"], "Bearer bk_eu1_test")

    @override_settings(SMS_API_USER="conn", SMS_API_KEY="pw")
    def test_smslink(self):
        b = SMSLinkSMS()
        ok = mock.MagicMock()
        ok.__enter__.return_value.read.return_value = b"MESSAGE;1;98765;Mesaj trimis"
        with mock.patch("urllib.request.urlopen", return_value=ok):
            self.assertEqual(b.send("+40722123456", "salut"), "98765")
        err = mock.MagicMock()
        err.__enter__.return_value.read.return_value = b"ERROR;3;Parola gresita"
        with mock.patch("urllib.request.urlopen", return_value=err):
            with self.assertRaises(Exception):
                b.send("0722123456", "salut")


@override_settings(ASOCIO_DEMO=True, MEDIA_ROOT="/tmp/asocio-test-media")
class DemoTests(TestCase):
    def test_reset_demo(self):
        from django.core.management import call_command
        call_command("reset_demo", stdout=io.StringIO())
        self.assertGreaterEqual(Apartament.objects.count(), 30)
        u = User.objects.get(email="presedinte@demo.asocio.ro")
        self.assertIn("presedinte", permisiuni.roluri(u))
        self.assertEqual(permisiuni.roluri(User.objects.get(email="cenzor@demo.asocio.ro")), {"cenzor"})
        self.assertTrue(self.client.login(username="proprietar@demo.asocio.ro", password="demo-asocio-2026"))
        self.assertEqual(self.client.get("/profil/").status_code, 200)
        self.client.force_login(u)
        for url in ["/", "/apartamente/", "/acorduri/", "/roluri/", "/asociatie/", "/jurnal/", "/profil/",
                    f"/persoane/{u.persoana.pk}/", f"/apartamente/{Apartament.objects.first().pk}/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

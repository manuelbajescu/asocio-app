"""Password reset for active accounts: self-service and sent by the president."""
import re
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.test import override_settings
from django.utils import timezone

from accounts.models import Mesaj, ResetareParola
from asociatie.models import Eveniment

from .tests import PAROLA, Baza, cont

PAROLA_NOUA = "o-parola-noua-9876"


def _token(text):
    return re.search(r"/parola-noua/([\w-]+)/", text).group(1)


@override_settings(ASOCIO_BASE_URL="https://exemplu.asocio.ro")
class ResetareSinguraTests(Baza):
    def test_flux_complet_email(self):
        r = self.client.post("/parola-uitata/", {"identificator": "ION@exemplu.ro"})
        self.assertRedirects(r, "/parola-uitata/trimis/")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["ion@exemplu.ro"])
        token = _token(mail.outbox[0].body)
        self.assertNotIn(token, ResetareParola.objects.get().token_hash)

        m = Mesaj.objects.get()
        self.assertEqual((m.canal, m.scop, m.persoana), ("email", "resetare_parola", self.prop))

        self.assertContains(self.client.get(f"/parola-noua/{token}/"), "ion@exemplu.ro")
        r = self.client.post(f"/parola-noua/{token}/", {"parola1": PAROLA_NOUA, "parola2": PAROLA_NOUA})
        self.assertRedirects(r, "/", fetch_redirect_response=False)
        self.u_prop.refresh_from_db()
        self.assertTrue(self.u_prop.check_password(PAROLA_NOUA))
        # single use
        self.assertEqual(self.client.get(f"/parola-noua/{token}/").status_code, 410)
        self.client.logout()
        self.assertTrue(self.client.login(username="0722111222", password=PAROLA_NOUA))
        self.assertTrue(Eveniment.objects.filter(actiune="resetare_parola", persoana=self.prop).exists())

    def test_telefon_trimite_sms(self):
        with mock.patch("accounts.notify.send_sms", return_value="id-1") as sms:
            self.client.post("/parola-uitata/", {"identificator": "+40 722 111 222"})
        telefon, text = sms.call_args.args
        self.assertEqual(telefon, "0722111222")
        self.assertIn("/parola-noua/", text)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(Mesaj.objects.get().canal, "sms")

    def test_cont_inexistent_acelasi_raspuns(self):
        r = self.client.post("/parola-uitata/", {"identificator": "nimeni@exemplu.ro"})
        self.assertRedirects(r, "/parola-uitata/trimis/")
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(ResetareParola.objects.exists())

    def test_cont_neinrolat_nu_primeste_link(self):
        self.u_prop.set_unusable_password()
        self.u_prop.save()
        self.client.post("/parola-uitata/", {"identificator": "ion@exemplu.ro"})
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(PASSWORD_RESET_MAX_PER_DAY=2)
    def test_limita_pe_zi(self):
        for _ in range(4):
            self.client.post("/parola-uitata/", {"identificator": "ion@exemplu.ro"})
        self.assertEqual(len(mail.outbox), 2)

    def test_link_nou_anuleaza_vechiul(self):
        self.client.post("/parola-uitata/", {"identificator": "ion@exemplu.ro"})
        self.client.post("/parola-uitata/", {"identificator": "ion@exemplu.ro"})
        vechi, nou = _token(mail.outbox[0].body), _token(mail.outbox[1].body)
        self.assertEqual(self.client.get(f"/parola-noua/{vechi}/").status_code, 410)
        self.assertEqual(self.client.get(f"/parola-noua/{nou}/").status_code, 200)

    def test_link_expirat(self):
        self.client.post("/parola-uitata/", {"identificator": "ion@exemplu.ro"})
        ResetareParola.objects.update(expira_la=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.client.get(f"/parola-noua/{_token(mail.outbox[0].body)}/").status_code, 410)

    def test_parola_veche_merge_pana_la_folosire(self):
        self.client.post("/parola-uitata/", {"identificator": "ion@exemplu.ro"})
        self.assertTrue(self.client.login(username="ion@exemplu.ro", password=PAROLA))

    def test_mesaj_in_limba_destinatarului(self):
        self.u_prop.limba = "en"
        self.u_prop.save()
        self.client.post("/parola-uitata/", {"identificator": "ion@exemplu.ro"})
        self.assertIn("new password", mail.outbox[0].body)
        token = _token(mail.outbox[0].body)
        self.assertContains(self.client.get(f"/parola-noua/{token}/"), "Choose a new password")

    def test_login_are_link(self):
        self.assertContains(self.client.get("/autentificare/"), "/parola-uitata/")

    @override_settings(ASOCIO_DEMO=True)
    def test_demo_simulat(self):
        self.client.post("/parola-uitata/", {"identificator": "ion@exemplu.ro"})
        self.assertEqual(Mesaj.objects.get().stare, Mesaj.Stare.SIMULAT)


@override_settings(ASOCIO_BASE_URL="https://exemplu.asocio.ro")
class ResetarePresedinteTests(Baza):
    def test_presedintele_trimite_link(self):
        self.client.force_login(self.u_pres)
        r = self.client.post(f"/persoane/{self.prop.pk}/reseteaza-parola/", {"canal": "email"})
        self.assertRedirects(r, f"/persoane/{self.prop.pk}/")
        self.assertEqual(mail.outbox[0].to, ["ion@exemplu.ro"])
        self.assertIn("Președintele", mail.outbox[0].body)
        rp = ResetareParola.objects.get()
        self.assertEqual(rp.creata_de, self.u_pres)
        # the president's link does not count toward the self-service limit, and the old password still works
        self.assertTrue(self.u_prop.check_password(PAROLA))

    def test_sms(self):
        self.client.force_login(self.u_pres)
        with mock.patch("accounts.notify.send_sms", return_value="id-1") as sms:
            self.client.post(f"/persoane/{self.prop.pk}/reseteaza-parola/", {"canal": "sms"})
        self.assertIn("/parola-noua/", sms.call_args.args[1])

    def test_canal_fara_contact(self):
        self.client.force_login(self.u_pres)
        self.client.post(f"/persoane/{self.cenz.pk}/reseteaza-parola/", {"canal": "sms"})
        self.assertFalse(ResetareParola.objects.exists())

    def test_doar_presedintele(self):
        self.client.force_login(self.u_cenz)
        r = self.client.post(f"/persoane/{self.prop.pk}/reseteaza-parola/", {"canal": "email"})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(ResetareParola.objects.exists())

    def test_butonul_apare_pe_pagina_persoanei(self):
        self.client.force_login(self.u_pres)
        self.assertContains(self.client.get(f"/persoane/{self.prop.pk}/"), "reseteaza-parola")

    def test_persoana_fara_cont(self):
        from asociatie.models import Persoana

        p = Persoana.objects.create(prenume="Dan", nume="Ilie", email="dan@exemplu.ro")
        self.client.force_login(self.u_pres)
        self.client.post(f"/persoane/{p.pk}/reseteaza-parola/", {"canal": "email"})
        self.assertFalse(ResetareParola.objects.exists())

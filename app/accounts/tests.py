from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core import mail
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from .models import Invitatie, Mesaj, User


@override_settings(ASOCIO_BASE_URL="https://exemplu.asocio.ro")
class InrolareTests(TestCase):
    def test_flux_complet_email(self):
        inv, token = Invitatie.creeaza(email="ion@example.com", nume="Ion Pop", apartament="12")
        self.assertNotEqual(inv.token_hash, token)
        self.assertEqual(inv.link(token), f"https://exemplu.asocio.ro/inrolare/{token}/")

        r = self.client.get(f"/inrolare/{token}/")
        self.assertContains(r, "Apartamentul 12")

        r = self.client.post(f"/inrolare/{token}/", {"parola1": "o-parola-buna-77", "parola2": "o-parola-buna-77"})
        self.assertRedirects(r, "/profil/")
        user = User.objects.get(email="ion@example.com")
        self.assertTrue(user.check_password("o-parola-buna-77"))
        self.assertEqual(user.first_name, "Ion")

        # single-use link
        self.assertEqual(self.client.get(f"/inrolare/{token}/").status_code, 410)

        # login with the email
        self.client.logout()
        ok = self.client.login(username="ion@example.com", password="o-parola-buna-77")
        self.assertTrue(ok)

    def test_link_expirat(self):
        inv, token = Invitatie.creeaza(telefon="0722000000", canal="sms")
        inv.expira_la = timezone.now() - timedelta(minutes=1)
        inv.save()
        self.assertEqual(self.client.get(f"/inrolare/{token}/").status_code, 410)

    def test_parole_diferite(self):
        _, token = Invitatie.creeaza(email="a@example.com")
        r = self.client.post(f"/inrolare/{token}/", {"parola1": "o-parola-buna-77", "parola2": "alta-parola-88"})
        self.assertContains(r, "Parolele nu coincid")
        self.assertFalse(User.objects.exists())

    def test_comanda_invita_trimite_email(self):
        call_command("invita", email="presedinte@example.com", rol="presedinte", stdout=open("/dev/null", "w"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("/inrolare/", mail.outbox[0].body)
        self.assertIn("Contul tău de președinte", mail.outbox[0].body)
        self.assertNotIn("te-a adăugat", mail.outbox[0].body)

    @override_settings(ASOCIO_DOMAIN="asocio.example")
    def test_antetele_emailului_folosesc_domeniul_real(self):
        call_command("invita", email="ion@example.com", apartament="12", stdout=StringIO())
        msg = mail.outbox[0].message()
        self.assertTrue(msg["Message-ID"].endswith("@asocio.example>"))
        self.assertEqual(msg["Auto-Submitted"], "auto-generated")
        self.assertIn("te-a adăugat în Asocio pentru apartamentul 12", mail.outbox[0].body)

    def test_comanda_invita_esueaza_daca_emailul_nu_pleaca(self):
        out = StringIO()
        with (
            patch("accounts.notify.EmailMessage.send", side_effect=OSError("535 Incorrect authentication data")),
            self.assertLogs("accounts.notify", level="ERROR"),
            self.assertRaisesMessage(CommandError, "535 Incorrect authentication data"),
        ):
            call_command("invita", email="presedinte@example.com", rol="presedinte", stdout=out)
        self.assertNotIn("Invitație trimisă", out.getvalue())
        self.assertEqual(Mesaj.objects.get().stare, Mesaj.Stare.EROARE)

    def test_login_cu_telefon(self):
        u = User.objects.create(username="x", telefon="0722111222")
        u.set_password("o-parola-buna-77")
        u.save()
        self.assertTrue(self.client.login(username="0722111222", password="o-parola-buna-77"))

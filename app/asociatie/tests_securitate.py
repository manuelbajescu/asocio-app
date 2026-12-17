"""Security hardening: contact-change quarantine, login throttling, client IP, CSV cells, headers."""
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.utils import timezone

from accounts.models import IncercareLogin, Mesaj, ResetareParola
from core.csv_sigur import celula
from verificare import servicii as vs

from .audit import ip_client
from .tests import PAROLA, Baza


class CarantinaContactTests(Baza):
    def _schimba_emailul(self, email="atacator@exemplu.ro"):
        self.client.force_login(self.u_pres)
        with mock.patch("accounts.notify.send_sms", return_value="id-1") as sms:
            self.client.post(f"/persoane/{self.prop.pk}/editeaza/", {
                "prenume": "Ion", "nume": "Stan", "email": email, "telefon": "0722111222"})
        self.prop.refresh_from_db()
        return sms

    def _cerere(self, user):
        req = RequestFactory().post("/")
        req.user = user
        return req

    def test_contactul_vechi_e_anuntat(self):
        sms = self._schimba_emailul()
        self.assertIsNotNone(self.prop.contact_schimbat_la)
        self.assertEqual(mail.outbox[-1].to, ["ion@exemplu.ro"])  # the OLD address
        self.assertIn("Ana", mail.outbox[-1].body)  # who made the change
        self.assertEqual(sms.call_args.args[0], "0722111222")
        self.assertEqual(Mesaj.objects.filter(scop="contact_schimbat").count(), 2)

    def test_fara_coduri_in_carantina(self):
        self._schimba_emailul()
        with self.assertRaises(vs.EroareVerificare):
            vs.trimite_cod(self._cerere(self.u_prop), self.prop, canal="email", scop="vot", obiect="vot:1:1",
                           descriere="test", hash_continut="0" * 64)

    def test_fara_resetare_in_carantina(self):
        self._schimba_emailul()
        self.client.post(f"/persoane/{self.prop.pk}/reseteaza-parola/", {"canal": "email"})
        self.client.logout()
        self.client.post("/parola-uitata/", {"identificator": "atacator@exemplu.ro"})
        self.assertFalse(ResetareParola.objects.exists())

    def test_dupa_carantina_codurile_merg(self):
        self._schimba_emailul()
        self.prop.contact_schimbat_la = timezone.now() - timedelta(hours=73)
        self.prop.save()
        v, cod = vs.trimite_cod(self._cerere(self.u_prop), self.prop, canal="email", scop="vot", obiect="vot:1:1",
                                descriere="test", hash_continut="0" * 64)
        self.assertEqual(v.contact, "atacator@exemplu.ro")

    def test_persoana_fara_cont_nu_intra_in_carantina(self):
        self.prop.utilizator = None
        self.prop.save()
        self._schimba_emailul()
        self.assertIsNone(self.prop.contact_schimbat_la)
        self.assertFalse(Mesaj.objects.filter(scop="contact_schimbat").exists())


@override_settings(LOGIN_MAX_FAILURES_PER_ACCOUNT=3, LOGIN_MAX_FAILURES_PER_IP=5)
class LimitareLoginTests(Baza):
    def _login(self, user="ion@exemplu.ro", parola="gresita", ip="203.0.113.1"):
        return self.client.post("/autentificare/", {"username": user, "password": parola}, REMOTE_ADDR=ip)

    def test_cont_blocat_dupa_esecuri_chiar_cu_parola_buna(self):
        for _ in range(3):
            self.assertEqual(self._login().status_code, 200)
        r = self._login(parola=PAROLA)
        self.assertEqual(r.status_code, 429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_ip_blocat_pe_conturi_diferite(self):
        for i in range(5):
            self._login(user=f"x{i}@exemplu.ro")
        self.assertEqual(self._login(user="ana@exemplu.ro", parola=PAROLA).status_code, 429)
        self.assertEqual(self._login(user="ana@exemplu.ro", parola=PAROLA, ip="203.0.113.2").status_code, 302)

    def test_succesul_sterge_esecurile(self):
        self._login()
        self._login()
        self.assertEqual(self._login(parola=PAROLA).status_code, 302)
        self.assertFalse(IncercareLogin.objects.filter(identificator="ion@exemplu.ro").exists())

    def test_fereastra_expira(self):
        for _ in range(3):
            self._login()
        IncercareLogin.objects.update(cand=timezone.now() - timedelta(minutes=16))
        self.assertEqual(self._login(parola=PAROLA).status_code, 302)


class IpClientTests(SimpleTestCase):
    def test_ultimul_element_din_x_forwarded_for(self):
        req = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="1.2.3.4, 198.51.100.7", REMOTE_ADDR="172.18.0.2")
        self.assertEqual(ip_client(req), "198.51.100.7")

    def test_fara_antet(self):
        self.assertEqual(ip_client(RequestFactory().get("/", REMOTE_ADDR="172.18.0.2")), "172.18.0.2")


class CsvTests(SimpleTestCase):
    def test_formule_neutralizate(self):
        for v in ("=HYPERLINK(\"x\")", "+1", "-2", "@SUM(A1)", "\tx"):
            self.assertEqual(celula(v), "'" + v)
        self.assertEqual(celula("Ion Stan"), "Ion Stan")
        self.assertEqual(celula(3), 3)


class AnteteTests(Baza):
    def test_csp_si_permissions_policy(self):
        r = self.client.get("/autentificare/")
        self.assertIn("script-src 'self'", r["Content-Security-Policy"])
        self.assertIn("frame-ancestors 'none'", r["Content-Security-Policy"])
        self.assertIn("camera=()", r["Permissions-Policy"])

    def test_admin_django_oprit(self):
        self.assertEqual(self.client.get("/admin/").status_code, 404)

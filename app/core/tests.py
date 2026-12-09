from django.test import TestCase, override_settings
from django.urls import reverse


class CoreTests(TestCase):
    def test_home(self):
        r = self.client.get("/")
        self.assertContains(r, "Asocio")

    def test_un_singur_buton_de_login(self):
        # Pe pagina de start și pe pagina de login nu dublăm butonul din antet.
        for url in ("/", reverse("login")):
            r = self.client.get(url, follow=True)
            self.assertNotContains(r, 'aria-label="Cont"')
            self.assertContains(r, "Intră în cont", count=1)

    def test_healthz(self):
        self.assertEqual(self.client.get("/healthz").json(), {"status": "ok"})

    @override_settings(ASOCIO_DEMO=True)
    def test_banner_demo(self):
        self.assertContains(self.client.get("/"), "Instanță demo")


class StatisticiTests(TestCase):
    """Indicatorii pentru monitorizare: doar numărători, fără date personale."""

    def test_instanta_goala(self):
        from core.statistici import statistici

        s = statistici()
        self.assertEqual(s["apartamente"], 0)
        self.assertEqual(s["utilizatori_activi_30z"], 0)
        self.assertEqual(s["mesaje_pe_luni"], [])

    def test_comanda_json_fara_date_personale(self):
        import json
        from io import StringIO

        from django.core.management import call_command
        from django.utils import timezone

        from accounts.models import Mesaj, User
        from asociatie.models import Apartament

        Apartament.objects.create(numar="1")
        u = User.objects.create_user(username="ion", email="ion@example.com", password="x" * 12)
        u.last_login = timezone.now()
        u.save()
        Mesaj.objects.create(canal="sms", destinatar="+40700000000", stare=Mesaj.Stare.TRIMIS, segmente=2)
        out = StringIO()
        call_command("statistici", stdout=out)
        self.assertNotIn("ion@example.com", out.getvalue())
        self.assertNotIn("+40700000000", out.getvalue())
        s = json.loads(out.getvalue())
        self.assertEqual((s["apartamente"], s["conturi"], s["utilizatori_activi_30z"]), (1, 1, 1))
        self.assertEqual(s["mesaje_pe_luni"][0]["sms"], 1)
        self.assertEqual(s["mesaje_pe_luni"][0]["segmente"], 2)

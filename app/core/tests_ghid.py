from pathlib import Path

from django.conf import settings
from django.urls import reverse

from asociatie.tests import Baza

from .ghiduri import GHIDURI


class GhidTests(Baza):
    def test_cere_autentificare(self):
        r = self.client.get(reverse("ghid"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("login"), r["Location"])

    def test_ghidurile_rolurilor_proprii_primele(self):
        self.client.force_login(self.u_pres)
        r = self.client.get(reverse("ghid"))
        self.assertEqual([g.rol for g in r.context["ale_mele"]], ["presedinte", "proprietar"])
        self.assertEqual([g.rol for g in r.context["celelalte"]], ["comitet", "cenzor"])
        self.assertContains(r, "Pentru rolurile tale")
        self.assertContains(r, "ghid-presedinte.pdf")

    def test_cenzor_din_afara_asociatiei(self):
        self.client.force_login(self.u_cenz)
        r = self.client.get(reverse("ghid"))
        self.assertEqual([g.rol for g in r.context["ale_mele"]], ["cenzor"])
        self.assertContains(r, "Pentru rolul tău")

    def test_link_in_meniu_si_in_profil(self):
        self.client.force_login(self.u_prop)
        self.assertContains(self.client.get("/"), reverse("ghid"))
        self.assertContains(self.client.get(reverse("profil")), "Deschide ghidurile")

    def test_pdf_pentru_fiecare_rol(self):
        static = Path(settings.BASE_DIR) / "core" / "static"
        for g in GHIDURI:
            pdf = static / g.fisier
            self.assertTrue(pdf.exists(), pdf)
            self.assertEqual(pdf.read_bytes()[:5], b"%PDF-")

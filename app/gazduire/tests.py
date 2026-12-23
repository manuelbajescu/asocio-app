import tempfile
from pathlib import Path

from django.test import override_settings

from asociatie.models import Asociatie, Eveniment
from asociatie.tests import Baza
from core.statistici import statistici

from .models import Acceptare
from .servicii import citeste, curent
from .templatetags.acord import text_acord

TEXT = '---\nversiune: "{v}"\ndata: 2026-12-23\n---\n<h2>1. Părțile</h2>\n<p>{t}</p>\n'


class AcordTests(Baza):
    def setUp(self):
        super().setUp()
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.fisier = Path(d.name) / "acord.html"
        self._scrie("1", "Firma Exemplu SRL")
        s = override_settings(HOSTING_AGREEMENT_FILE=str(self.fisier))
        s.enable()
        self.addCleanup(s.disable)

    def _scrie(self, v, t):
        self.fisier.write_text(TEXT.format(v=v, t=t), encoding="utf-8")

    def _accepta(self, **kw):
        return self.client.post("/acord-date/", {"amprenta": curent().amprenta, "accept": "1", **kw})

    def test_presedintele_accepta_la_prima_intrare(self):
        Asociatie.objects.update_or_create(pk=1, defaults={"denumire": "Asociația Test", "cif": "123", "adresa": "Str. X 1"})
        self.client.force_login(self.u_pres)
        self.assertRedirects(self.client.get("/"), "/acord-date/")
        self.assertRedirects(self.client.get("/sedinte/"), "/acord-date/")
        for libera in ("/profil/", "/asociatie/", "/asociatie/editeaza/", "/ghid/"):
            self.assertEqual(self.client.get(libera).status_code, 200, libera)
        self.assertRedirects(self._accepta(), "/")
        x = Acceptare.objects.get()
        self.assertEqual((x.versiune, x.nume, x.acceptat_de), ("1", self.pres.nume_complet, self.u_pres))
        self.assertIn("Firma Exemplu SRL", x.text)
        self.assertEqual(x.asociatia["cif"], "123")
        self.assertTrue(x.ip)
        self.assertTrue(Eveniment.objects.filter(actiune="acord_gazduire").exists())
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertContains(self.client.get("/asociatie/"), "Versiunea 1, acceptată de")

    def test_doar_presedintele_accepta(self):
        for u in (self.u_prop, self.u_cenz):
            self.client.force_login(u)
            self.assertEqual(self.client.get("/").status_code, 200)
            self.assertNotContains(self.client.get("/acord-date/"), 'name="accept"')
            self._accepta()
        self.assertFalse(Acceptare.objects.exists())
        self.client.logout()
        self.assertEqual(self.client.get("/acord-date/").status_code, 302)

    def test_fara_bifa_sau_cu_alt_text_nu_se_accepta(self):
        self.client.force_login(self.u_pres)
        self.assertContains(self._accepta(accept=""), "Bifează căsuța")
        self.assertContains(self._accepta(amprenta="0" * 64), "s-a schimbat între timp")
        self.assertFalse(Acceptare.objects.exists())

    def test_versiunea_noua_anunta_dar_nu_blocheaza(self):
        self.client.force_login(self.u_pres)
        self._accepta()
        self._scrie("2", "Firma Exemplu SRL, text revizuit")
        self.assertContains(self.client.get("/"), "are o versiune nouă")
        self.client.force_login(self.u_prop)
        self.assertNotContains(self.client.get("/"), "are o versiune nouă")
        self.client.force_login(self.u_pres)
        self._accepta()
        self.assertNotContains(self.client.get("/"), "are o versiune nouă")
        self.assertEqual(Acceptare.objects.count(), 2)
        veche = Acceptare.objects.get(versiune="1")
        r = self.client.get(f"/acord-date/acceptat/{veche.pk}/")
        self.assertContains(r, "Firma Exemplu SRL")
        self.assertNotContains(r, "text revizuit")

    def test_o_singura_acceptare_pe_versiune(self):
        self.client.force_login(self.u_pres)
        self._accepta()
        self._accepta()
        self.assertEqual(Acceptare.objects.count(), 1)

    def test_textul_necompletat_nu_se_arata(self):
        self._scrie("1", "[de completat: denumirea firmei]")
        self.client.force_login(self.u_pres)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/acord-date/").status_code, 404)
        self.assertNotContains(self.client.get("/asociatie/"), "Acordul de prelucrare a datelor")

    def test_fisier_lipsa_sau_gresit(self):
        self.client.force_login(self.u_pres)
        self.fisier.write_text("fără antet", encoding="utf-8")
        self.assertEqual(self.client.get("/").status_code, 200)
        self.fisier.unlink()
        self.assertEqual(self.client.get("/").status_code, 200)
        with self.assertRaises(ValueError):
            citeste("---\nversiune: 1\ndata: ieri\n---\n<p>x</p>")

    @override_settings(HOSTING_AGREEMENT_FILE="")
    def test_fara_gazduitor_nu_se_cere_nimic(self):
        self.client.force_login(self.u_pres)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/acord-date/").status_code, 404)

    @override_settings(ASOCIO_DEMO=True)
    def test_demo_nu_e_blocat(self):
        self.client.force_login(self.u_pres)
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/acord-date/").status_code, 200)

    def test_statisticile_nu_spun_cine(self):
        self.assertIsNone(statistici()["acord"])
        self.client.force_login(self.u_pres)
        self._accepta()
        self.assertEqual(set(statistici()["acord"]), {"versiune", "amprenta", "acceptat_la"})

    def test_din_text_ramane_doar_formatarea(self):
        self.assertEqual(
            text_acord('<h2 id="a" onclick="x()">A &amp; B</h2><script>rau()</script><p style="x">1 &lt; 2<img src=x></p>'),
            '<h2 id="a">A &amp; B</h2><p>1 &lt; 2</p>')

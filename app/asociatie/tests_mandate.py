"""Correcting an active mandate: start date and election decision, with the old and new values in the audit log."""
from datetime import date, timedelta

from django.utils import timezone

from .models import Eveniment, Mandat
from .tests import Baza


class EditeazaMandatTests(Baza):
    def setUp(self):
        super().setUp()
        self.m = self.pres.mandate.get()
        self.m.data_inceput, self.m.hotarare = date(2026, 3, 20), "Înrolat la crearea instanței"
        self.m.save()
        self.url = f"/roluri/{self.m.pk}/editeaza/"
        self.client.force_login(self.u_pres)

    def _post(self, data, hotarare="Hotărârea AG nr. 1", **extra):
        return self.client.post(self.url, {"data_inceput": data, "hotarare": hotarare, **extra})

    def test_presedintele_isi_corecteaza_mandatul(self):
        self.assertContains(self.client.get("/roluri/"), f'href="{self.url}"')
        self.assertContains(self.client.get(self.url), 'value="2026-03-20"')
        # The person and the role are not editable here, even if posted.
        self.assertRedirects(self._post("2025-02-10", rol="cenzor", persoana=self.prop.pk), "/roluri/")
        self.m.refresh_from_db()
        self.assertEqual((self.m.data_inceput, self.m.hotarare), (date(2025, 2, 10), "Hotărârea AG nr. 1"))
        self.assertEqual((self.m.persoana, self.m.rol, self.m.data_sfarsit), (self.pres, "presedinte", None))
        e = Eveniment.objects.get(actiune="mandat_corectat")
        self.assertEqual((e.utilizator, e.persoana), (self.u_pres, self.pres))
        for text in ("20.03.2026", "10.02.2025", "Înrolat la crearea instanței", "Hotărârea AG nr. 1"):
            self.assertIn(text, e.descriere)
        self.assertContains(self.client.get("/jurnal/"), "10.02.2025")
        self.assertContains(self.client.get("/registre/?r=mand"), "10.02.2025")

    def test_fara_schimbari_nu_scrie_in_jurnal(self):
        self.assertRedirects(self._post("2026-03-20", "Înrolat la crearea instanței"), "/roluri/")
        self.assertFalse(Eveniment.objects.filter(actiune="mandat_corectat").exists())

    def test_nu_in_viitor(self):
        maine = timezone.localdate() + timedelta(days=1)
        self.assertContains(self._post(maine.isoformat()), "nu poate începe în viitor")
        self.m.refresh_from_db()
        self.assertEqual(self.m.data_inceput, date(2026, 3, 20))

    def test_mandatul_presedintelui_dinainte_se_muta_odata(self):
        vechi = Mandat.objects.create(persoana=self.prop, rol="presedinte", data_inceput=date(2024, 1, 10),
                                      data_sfarsit=date(2026, 3, 20))
        comitet = Mandat.objects.create(persoana=self.prop, rol="comitet", data_inceput=date(2024, 1, 10),
                                        data_sfarsit=date(2026, 3, 20))
        for zi in (date(2025, 2, 10), date(2025, 6, 1)):  # earlier, then later: no overlap and no gap
            self._post(zi.isoformat())
            vechi.refresh_from_db()
            self.assertEqual(vechi.data_sfarsit, zi)
        self.assertEqual(Eveniment.objects.filter(actiune="mandat_corectat", persoana=self.prop).count(), 2)
        comitet.refresh_from_db()
        self.assertEqual(comitet.data_sfarsit, date(2026, 3, 20))
        self.assertContains(self._post("2023-12-01"), "a fost președinte de la 10.01.2024")

    def test_doar_presedintele_si_doar_mandate_in_vigoare(self):
        for u in (self.u_prop, self.u_cenz):
            self.client.force_login(u)
            self.assertNotContains(self.client.get("/roluri/"), "/editeaza/")
            self.assertEqual(self._post("2025-02-10").status_code, 403)
        self.client.force_login(self.u_pres)
        incheiat = Mandat.objects.create(persoana=self.prop, rol="comitet", data_inceput=date(2024, 1, 10),
                                         data_sfarsit=date(2025, 1, 10))
        self.assertEqual(self.client.get(f"/roluri/{incheiat.pk}/editeaza/").status_code, 404)

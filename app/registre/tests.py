import tempfile
from datetime import date

from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from asociatie.models import Eveniment, Mandat, Persoana
from sedinte.models import Hotarare, ProcesVerbal, Sedinta
from sedinte.tests import Baza as BazaSedinte
from sedinte.tests import cont

from . import servicii
from .models import Corespondenta, EvenimentTehnic, InscriereImobil, Inregistrare, Operatie


class Baza(BazaSedinte):
    def setUp(self):
        super().setUp()
        self.com = Persoana.objects.create(prenume="Dan", nume="Comitet", email="dan@exemplu.ro")
        Mandat.objects.create(persoana=self.com, rol="comitet")
        self.u_com = cont(self.com)

    def inscrie(self, ap, nume="Stan", prenume="Ion", serie="ZZ", numar="912345"):
        self.client.force_login(self.u_pres)
        r = self.client.post(f"/registre/cartea-de-imobil/{ap.pk}/inscrie/", {
            "nume": nume, "prenume": prenume, "act_tip": "CI", "act_serie": serie, "act_numar": numar,
            "data_mutare": "2020-05-01", "fel_adresa": "domiciliu", "domiciliu_act": "Localitate, ap. 2"})
        self.assertEqual(r.status_code, 302)
        return InscriereImobil.objects.latest("pk")

    def pv_publicat(self, tip="ag_ordinara"):
        s = Sedinta.objects.create(tip=tip, data_ora=timezone.now(), stare="incheiata")
        pv = ProcesVerbal.objects.create(sedinta=s, continut="PV", stare="publicat")
        h = Hotarare.objects.create(proces_verbal=pv, tip="hotarare_ag" if tip != "comitet" else "decizie_comitet",
                                    numar=Hotarare.objects.count() + 1, text="Se aprobă bugetul.")
        inr = Inregistrare.adauga("pv", proces_verbal=pv, obiect=f"PV {tip}", inregistrat_de=self.u_pres)
        return inr, h


class CarteaDeImobilTests(Baza):
    def test_acces_doar_presedinte_si_proprietarul_apartamentului(self):
        i = self.inscrie(self.ap[1])
        self.inscrie(self.ap[3], nume="Toma", numar="955555")
        # The owner of apt. 2 sees their page, but not the others'.
        self.client.force_login(self.u_prop)
        r = self.client.get("/registre/cartea-de-imobil/")
        self.assertContains(r, "STAN ION")
        self.assertNotContains(r, "912345")  # the ID is masked by default
        self.assertNotContains(r, "<b>TOMA")
        self.assertContains(self.client.get("/registre/cartea-de-imobil/?acte=1"), "912345")
        self.assertEqual(self.client.get(f"/registre/cartea-de-imobil/?ap={self.ap[3].pk}").status_code, 403)
        self.assertEqual(self.client.get(f"/registre/cartea-de-imobil/tipar/?ap={self.ap[3].pk}").status_code, 403)
        self.assertEqual(self.client.get("/registre/cartea-de-imobil/tipar/?ap=toate").status_code, 403)
        self.assertEqual(self.client.get(f"/registre/cartea-de-imobil/tipar/?ap={self.ap[1].pk}").status_code, 200)
        self.assertEqual(self.client.post(f"/registre/cartea-de-imobil/inscrieri/{i.pk}/plecare/",
                                          {"data_plecare": "2024-01-01"}).status_code, 403)
        # The committee and the auditor (no apartment) have no access.
        for u in (self.u_com, self.u_cenz):
            self.client.force_login(u)
            self.assertEqual(self.client.get("/registre/cartea-de-imobil/").status_code, 403)
            self.assertNotContains(self.client.get("/registre/"), "Cartea de imobil")
        # The president sees everything and prints all pages.
        self.client.force_login(self.u_pres)
        self.assertContains(self.client.get(f"/registre/cartea-de-imobil/?ap={self.ap[3].pk}"), "TOMA")
        r = self.client.get("/registre/cartea-de-imobil/tipar/?ap=toate")
        self.assertContains(r, "912345")
        self.assertContains(r, "APARTAMENTUL nr. 4")
        # Every view and export goes into the audit log.
        self.assertTrue(Eveniment.objects.filter(actiune="carte_imobil_acte", utilizator=self.u_prop).exists())
        self.assertTrue(Eveniment.objects.filter(actiune="carte_imobil_export", utilizator=self.u_pres).exists())

    def test_plecare_si_corectura_cu_istoric(self):
        i = self.inscrie(self.ap[1], nume="Stna")
        r = self.client.post(f"/registre/cartea-de-imobil/inscrieri/{i.pk}/corecteaza/", {
            "nume": "Stan", "prenume": "Ion", "act_tip": "CI", "act_serie": "ZZ", "act_numar": "912345",
            "data_mutare": "2020-05-01", "fel_adresa": "domiciliu", "domiciliu_act": "Localitate, ap. 2",
            "motiv": "Nume scris greșit"})
        self.assertEqual(r.status_code, 302)
        self.client.post(f"/registre/cartea-de-imobil/inscrieri/{i.pk}/plecare/", {"data_plecare": "2024-01-01"})
        i.refresh_from_db()
        self.assertEqual((i.nume, i.data_plecare), ("Stan", date(2024, 1, 1)))
        ops = list(i.operatii())
        self.assertEqual([o.tip for o in ops], ["inscriere", "corectura", "plecare"])
        self.assertEqual(ops[1].continut, {"inainte": {"nume": "Stna"}, "dupa": {"nume": "Stan"}})
        self.assertEqual(ops[1].motiv, "Nume scris greșit")
        self.assertEqual(servicii.verifica()[1], [])
        # Departure can't be before moving in; can't be recorded twice.
        self.assertEqual(self.client.post(f"/registre/cartea-de-imobil/inscrieri/{i.pk}/plecare/",
                                          {"data_plecare": "2024-02-01"}).status_code, 404)


class LantTests(Baza):
    def test_modificarea_directa_se_vede(self):
        i = self.inscrie(self.ap[1])
        self.assertEqual(servicii.verifica()[1], [])
        InscriereImobil.objects.filter(pk=i.pk).update(act_numar="000000")
        self.assertTrue(any("act_numar" in p for p in servicii.verifica()[1]))
        InscriereImobil.objects.filter(pk=i.pk).update(act_numar="912345")
        Operatie.objects.filter(nr=1).update(motiv="altceva")
        self.assertTrue(any("modificat după înregistrare" in p for p in servicii.verifica()[1]))

    def test_pv_hotarari_mentiune_si_stare(self):
        inr, h = self.pv_publicat()
        self.assertEqual(Operatie.objects.filter(obiect__in=[inr.ref, f"hotarare:{h.pk}"]).count(), 2)
        self.client.force_login(self.u_pres)
        self.client.post(f"/registre/pv/{inr.pk}/mentiune/", {"text": "Numele corect este Ion Stan."})
        r = self.client.post(f"/registre/hotarari/{h.pk}/stare/", {"stare": "abrogata", "prin": "", "motiv": ""})
        self.assertEqual(r.status_code, 200)  # "by which act" is mandatory when repealing
        self.client.post(f"/registre/hotarari/{h.pk}/stare/", {"stare": "abrogata", "prin": "Hot. AG nr. 9/2027"})
        h.refresh_from_db()
        self.assertEqual(h.stare, "abrogata")
        r = self.client.get("/registre/?r=hot")
        self.assertContains(r, "prin Hot. AG nr. 9/2027")
        r = self.client.get("/registre/")
        self.assertContains(r, "Numele corect este Ion Stan.")
        self.assertContains(r, "Corectat")
        self.assertEqual(servicii.verifica()[1], [])
        # The committee can't correct the single register.
        self.client.force_login(self.u_com)
        self.assertEqual(self.client.post(f"/registre/pv/{inr.pk}/mentiune/", {"text": "x"}).status_code, 403)


class CarteaTehnicaSiCorespondentaTests(Baza):
    def test_evenimente_numerotate_si_actualizare_stare(self):
        self.client.force_login(self.u_com)
        for titlu in ("Infiltrații la acoperiș", "Revizie gaz"):
            r = self.client.post("/registre/cartea-tehnica/evenimente/nou/", {
                "data": "2026-10-01", "categorie": "constatare", "titlu": titlu, "stare": "deschis"})
            self.assertEqual(r.status_code, 302)
        self.assertEqual(sorted(EvenimentTehnic.objects.values_list("numar", flat=True)), [1, 2])
        ev = EvenimentTehnic.objects.get(numar=1)
        r = self.client.post(f"/registre/cartea-tehnica/evenimente/{ev.pk}/corecteaza/", {
            "data": "2026-10-01", "categorie": "constatare", "titlu": ev.titlu, "stare": "rezolvat",
            "data_rezolvare": "2026-11-01", "motiv": "Reparat"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(ev.corecturi().get().tip, "date")  # a status change is an update, not a correction
        self.assertContains(self.client.get(f"/registre/cartea-tehnica/evenimente/{ev.pk}/"), "Rezolvat")
        # The owner sees the technical book but can't write to it.
        self.client.force_login(self.u_prop)
        self.assertContains(self.client.get("/registre/?r=teh"), "Infiltrații la acoperiș")
        self.assertEqual(self.client.get("/registre/cartea-tehnica/evenimente/nou/").status_code, 403)
        self.assertEqual(servicii.verifica()[1], [])

    def test_corespondenta_numerotata_pe_an(self):
        self.client.force_login(self.u_pres)
        for zi in ("2025-12-30", "2026-01-05", "2026-01-06"):
            self.client.post("/registre/corespondenta/nou/", {
                "directie": "intrare", "data": zi, "corespondent": "Primăria (exemplu)", "obiect": "Adresă"})
        self.assertEqual(list(Corespondenta.objects.order_by("an", "numar").values_list("an", "numar")),
                         [(2025, 1), (2026, 1), (2026, 2)])
        c = Corespondenta.objects.get(an=2026, numar=2)
        r = self.client.post(f"/registre/corespondenta/{c.pk}/corecteaza/", {
            "directie": "intrare", "data": "2027-01-01", "corespondent": "x", "obiect": "y", "motiv": "z"})
        self.assertEqual(r.status_code, 200)  # the year can't be changed
        # Internal records are not for owners.
        self.client.force_login(self.u_prop)
        self.assertNotContains(self.client.get("/registre/?r=cor"), "Primăria (exemplu)")
        self.assertEqual(self.client.get("/registre/cor/tipar/").status_code, 403)

    def test_pagini_si_exporturi(self):
        self.pv_publicat()
        self.pv_publicat("comitet")
        self.inscrie(self.ap[1])
        for u, coduri in [(self.u_pres, ["pv", "hot", "teh", "imob", "prop", "mand", "imp", "cor"]),
                          (self.u_cenz, ["pv", "hot", "teh", "prop", "mand", "imp", "cor"]),
                          (self.u_prop, ["pv", "hot", "teh", "imob", "mand"])]:
            self.client.force_login(u)
            for r in coduri:
                self.assertEqual(self.client.get(f"/registre/?r={r}").status_code, 200, (u, r))
                if r != "imob":
                    self.assertEqual(self.client.get(f"/registre/{r}/tipar/").status_code, 200, (u, r))
        # The owner sees the public extract: without the committee's minutes.
        self.assertNotContains(self.client.get("/registre/"), "PV comitet")


@override_settings(ASOCIO_DEMO=True, MEDIA_ROOT=tempfile.mkdtemp())
class DemoTests(BazaSedinte):
    def test_reset_demo_lasa_lantul_intact(self):
        call_command("reset_demo", verbosity=0)
        n, probleme = servicii.verifica()
        self.assertEqual(probleme, [])
        self.assertGreater(n, 50)
        self.assertTrue(InscriereImobil.objects.filter(apartament__numar="14", data_plecare__isnull=False).exists())
        self.assertFalse(InscriereImobil.objects.exclude(act_serie__in=["ZZ", ""]).exists())  # fictional series

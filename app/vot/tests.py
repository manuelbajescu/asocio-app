from decimal import Decimal

from django.core import mail
from django.core.management import call_command
from django.test import override_settings

from asociatie.models import Eveniment
from documente.tests import ultimul_cod
from sedinte.models import Hotarare, Participant, ProcesVerbal, PunctOrdineZi, Sedinta
from sedinte.tests import Baza as BazaSedinte
from verificare.models import Verificare
from verificare.servicii import verifica_lant

from . import numarare, reguli, servicii
from .models import Vot, VotPunct


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SMS_PROVIDER="console",
                   ASOCIO_BASE_URL="https://test.asocio.ro")
class Baza(BazaSedinte):
    def setUp(self):
        super().setUp()
        self.s = self.ag()
        self.pt = self.s.puncte.get()
        self.pt.descriere = "Bugetul propus de comitet"
        self.pt.save()
        self.convoaca(self.s)
        self.client.post(f"/sedinte/{self.s.pk}/incepe/")
        self.s.refresh_from_db()
        self.prezent(self.prop, "fizic")
        self.prezent(self.pres, "online")
        self.prezent(self.co1, "fizic")

    def prezent(self, persoana, cum):
        p = Participant.objects.get(sedinta=self.s, persoana=persoana)
        self.client.force_login(self.u_pres)
        self.client.post(f"/sedinte/{self.s.pk}/participanti/{p.pk}/prezenta/", {"prezenta": cum})
        return p

    def url(self, sufix=""):
        return f"/sedinte/{self.s.pk}/vot/{self.pt.pk}/{sufix}"

    def deschide(self):
        self.client.force_login(self.u_pres)
        self.client.post(self.url("deschide/"))
        return VotPunct.objects.get(punct=self.pt)

    def voteaza(self, user, optiune, canal="email"):
        self.client.force_login(user)
        self.client.post(self.url("buletin/"), {"pas": "trimite", "optiune": optiune, "canal": canal})
        return self.client.post(self.url("buletin/"), {"pas": "cod", "cod": ultimul_cod()})


class VotDinAplicatieTest(Baza):
    def test_votul_cere_cod_si_se_leaga_de_verificare(self):
        vp = self.deschide()
        self.client.force_login(self.u_prop)
        r = self.client.get(self.url("buletin/"))
        self.assertContains(r, "Trimite votul")
        self.assertContains(r, "ap. 2")
        mail.outbox.clear()
        self.client.post(self.url("buletin/"), {"pas": "trimite", "optiune": "pentru", "canal": "email"})
        self.assertEqual(Vot.objects.count(), 0)  # fără cod, nu există vot
        self.assertIn("votul Pentru la pct. 1 Bugetul pe 2027 (ap. 2)", mail.outbox[-1].body)
        self.client.post(self.url("buletin/"), {"pas": "cod", "cod": ultimul_cod()})
        v = Vot.objects.get()
        self.assertEqual((v.optiune, v.cale, v.apartament, v.cota), ("pentru", "aplicatie", self.ap[1], Decimal("25")))
        self.assertIsNotNone(v.verificare.folosita_la)
        self.assertEqual(v.verificare.scop, "vot")
        self.assertEqual(v.hash_continut, servicii.hash_vot(vp, v.participant, "pentru"))
        self.assertEqual(verifica_lant(), (1, []))
        self.assertTrue(Eveniment.objects.filter(actiune="vot", persoana=self.prop).exists())
        r = self.client.get(self.url("buletin/"))
        self.assertContains(r, "Vot înregistrat")
        self.assertContains(r, v.verificare.cod_dovada)

    def test_codul_e_legat_de_optiunea_aleasa(self):
        self.deschide()
        self.client.force_login(self.u_prop)
        self.client.post(self.url("buletin/"), {"pas": "trimite", "optiune": "pentru", "canal": "email"})
        vp = VotPunct.objects.get()
        sesiune = self.client.session
        sesiune[f"vot_optiune:{vp.pk}"] = "impotriva"  # opțiunea schimbată după trimiterea codului
        sesiune.save()
        self.client.post(self.url("buletin/"), {"pas": "cod", "cod": ultimul_cod()})
        self.assertEqual(Vot.objects.count(), 0)

    def test_schimbarea_votului_pastreaza_istoricul(self):
        self.deschide()
        self.voteaza(self.u_prop, "pentru")
        r = self.client.get(self.url("buletin/?schimba=1"))
        self.assertContains(r, "Trimite votul")
        self.voteaza(self.u_prop, "abtinere")
        vechi, nou = Vot.objects.order_by("pk")
        self.assertIsNotNone(vechi.anulat_la)
        self.assertEqual(vechi.inlocuit_de, nou)
        self.assertEqual(nou.optiune, "abtinere")
        self.assertEqual(VotPunct.objects.get().voturi_valabile().count(), 1)

    def test_absentul_nu_poate_vota(self):
        self.deschide()
        u = __import__("sedinte.tests", fromlist=["cont"]).cont(self.fara)
        self.client.force_login(u)
        r = self.client.get(self.url("buletin/"))
        self.assertContains(r, "trebuie să fii înregistrat prezent")
        self.assertNotContains(r, "Trimite votul")
        self.client.post(self.url("buletin/"), {"pas": "trimite", "optiune": "pentru", "canal": "email"})
        self.assertEqual(Verificare.objects.count(), 0)

    def test_vot_inchis_nu_mai_primeste_voturi(self):
        vp = self.deschide()
        self.client.post(self.url("inchide/"))
        self.client.force_login(self.u_prop)
        self.client.post(self.url("buletin/"), {"pas": "trimite", "optiune": "pentru", "canal": "email"})
        self.assertEqual(Verificare.objects.count(), 0)
        vp.refresh_from_db()
        self.assertTrue(vp.inchis)


class ConducereTest(Baza):
    def test_proprietarul_nu_conduce_votul(self):
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.post(self.url("deschide/")).status_code, 403)
        self.assertRedirects(self.client.get(self.url()), self.url("buletin/"))

    def test_votul_se_deschide_doar_in_sedinta(self):
        s2 = self.ag()
        pt2 = s2.puncte.get()
        self.client.force_login(self.u_pres)
        self.client.post(f"/sedinte/{s2.pk}/vot/{pt2.pk}/deschide/")
        self.assertFalse(VotPunct.objects.filter(punct=pt2).exists())

    def test_consemnare_in_sala_dar_nu_peste_votul_cu_cod(self):
        self.deschide()
        self.voteaza(self.u_prop, "pentru")
        self.client.force_login(self.u_pres)
        self.client.post(self.url("consemneaza/"), {"unitate": f"a{self.ap[2].pk}", "optiune": "impotriva"})
        self.client.post(self.url("consemneaza/"), {"unitate": f"a{self.ap[1].pk}", "optiune": "impotriva"})
        self.client.post(self.url("consemneaza/"), {"unitate": f"a{self.ap[3].pk}", "optiune": "pentru"})  # absent
        valabile = {v.apartament.numar: (v.optiune, v.cale) for v in VotPunct.objects.get().voturi_valabile()}
        self.assertEqual(valabile, {"2": ("pentru", "aplicatie"), "3": ("impotriva", "sala")})
        r = self.client.get(self.url())
        self.assertContains(r, "Rezultat parțial")
        self.assertContains(r, "Votul absenților, în scris")

    def test_numarare_inchidere_si_amprenta(self):
        vp = self.deschide()
        self.voteaza(self.u_prop, "pentru")
        self.voteaza(self.u_pres, "pentru")
        self.client.force_login(self.u_pres)
        self.client.post(self.url("consemneaza/"), {"unitate": f"a{self.ap[2].pk}", "optiune": "impotriva"})
        self.client.post(self.url("inchide/"))
        vp.refresh_from_db()
        rez = numarare.calculeaza(vp)
        self.assertEqual((rez.total, rez.prezenti, rez.n["pentru"], rez.n["impotriva"]), (4, 3, 2, 1))
        self.assertEqual(rez.c["pentru"], Decimal("50"))
        self.assertEqual(rez.pe_cale, {"sala": 1, "aplicatie_sala": 1, "aplicatie_online": 1, "reprezentant": 0})
        self.assertTrue(vp.adoptat)  # 2 din 3 prezenți
        self.assertEqual(servicii.verifica_amprente(), (1, []))
        Vot.objects.filter(cale="sala").update(optiune="pentru")
        self.assertEqual(len(servicii.verifica_amprente()[1]), 1)

    def test_incheierea_sedintei_inchide_votul_si_completeaza_pv(self):
        self.deschide()
        self.voteaza(self.u_prop, "pentru")
        self.voteaza(self.u_pres, "pentru")
        self.client.force_login(self.u_pres)
        self.client.post(f"/sedinte/{self.s.pk}/incheie/")
        vp = VotPunct.objects.get()
        self.assertTrue(vp.inchis)
        pv = ProcesVerbal.objects.get(sedinta=self.s)
        self.assertIn("Rezultatul votului, numărat în aplicație", pv.continut)
        h = Hotarare.objects.get(proces_verbal=pv)
        self.assertEqual(h.rezultat_vot, "2 pentru, 0 împotrivă, 0 abțineri, din 3 apartamente prezente")
        call_command("verifica_dovezi", verbosity=0)


class ReguliTest(Baza):
    def test_majoritati(self):
        r = numarare.Rezultat(majoritate="simpla", total=4, prezenti=3, cota_totala=Decimal(100),
                              cota_prezenta=Decimal(75))
        r.n.update(pentru=2, impotriva=0, abtinere=0)
        self.assertEqual(reguli.BAZA_MAJORITATE_SIMPLA, "prezenti")
        self.assertTrue(r.adoptat)
        r.majoritate = "absoluta"
        self.assertFalse(r.adoptat)  # 2 din 4 nu e peste jumătate
        r.n["pentru"] = 3
        self.assertTrue(r.adoptat)
        r.majoritate = "doua_treimi"
        self.assertTrue(r.adoptat)  # 3 ≥ 2/3 din 4
        r.numarare, r.c["pentru"] = "ambele", Decimal(60)
        self.assertFalse(r.adoptat)  # 60% cote < 2/3

    def test_comitetul_voteaza_pe_membri(self):
        s = Sedinta.objects.create(tip="comitet", data_ora=self.s.data_ora, locatie="Birou")
        pt = PunctOrdineZi.objects.create(sedinta=s, ordine=1, titlu="Contract curățenie")
        self.client.force_login(self.u_pres)
        self.client.post(f"/sedinte/{s.pk}/convoaca/", {"electronic": "1"})
        self.client.post(f"/sedinte/{s.pk}/incepe/")
        p = Participant.objects.get(sedinta=s, persoana=self.pres)
        self.client.post(f"/sedinte/{s.pk}/participanti/{p.pk}/prezenta/", {"prezenta": "fizic"})
        self.client.post(f"/sedinte/{s.pk}/vot/{pt.pk}/deschide/")
        vp = VotPunct.objects.get(punct=pt)
        self.assertEqual(vp.numarare, "membri")
        self.client.post(f"/sedinte/{s.pk}/vot/{pt.pk}/consemneaza/", {"unitate": f"p{p.pk}", "optiune": "pentru"})
        rez = numarare.calculeaza(vp)
        self.assertEqual((rez.total, rez.prezenti, rez.n["pentru"]), (1, 1, 1))  # cenzorul nu votează
        self.assertTrue(rez.adoptat)
        self.assertIsNone(Vot.objects.get().apartament)

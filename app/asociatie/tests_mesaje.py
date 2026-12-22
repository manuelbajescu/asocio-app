"""Monthly log of messages sent (email, SMS) for the president."""
from datetime import date, datetime

from django.test import override_settings
from django.utils import timezone

from accounts.models import Mesaj
from accounts.notify import trimite
from accounts.sms import lungime_sms

from .mesaje import istoric, sumar_luna
from .tests import Baza


def _la(an, luna, zi=10):
    return timezone.make_aware(datetime(an, luna, zi, 12, 0))


class SegmenteTests(Baza):
    def test_gsm_si_ucs2(self):
        self.assertEqual(lungime_sms("a" * 160), ("GSM-7", 160, 1))
        self.assertEqual(lungime_sms("a" * 161)[2], 2)
        self.assertEqual(lungime_sms("a" * 306)[2], 2)
        self.assertEqual(lungime_sms("a" * 307)[2], 3)
        self.assertEqual(lungime_sms("ș" * 70), ("UCS-2", 70, 1))
        self.assertEqual(lungime_sms("ș" * 71)[2], 2)
        self.assertEqual(lungime_sms("€" * 80), ("GSM-7", 160, 1))  # extended character = 2 positions

    @override_settings(SMS_PROVIDER="console")
    def test_trimite_scoate_diacriticele_si_numara_segmentele(self):
        m = trimite("sms", "0722111222", "Ședința asociației: „convocare” " + "x" * 140, scop="convocare")
        self.assertEqual(m.caractere, 172)
        self.assertEqual(m.segmente, 2)  # no diacritics: GSM 7-bit, 153 per segment
        e = trimite("email", "ion@exemplu.ro", "Ședință " * 100, subiect="Convocare", scop="convocare")
        self.assertEqual(e.segmente, 1)


class EvidentaTests(Baza):
    def setUp(self):
        super().setUp()
        for cand, canal, scop, seg, stare in [
            (_la(2026, 11), "email", "convocare", 1, "trimis"),
            (_la(2026, 11), "sms", "convocare", 2, "trimis"),
            (_la(2026, 11), "sms", "cod_vot", 1, "simulat"),
            (_la(2026, 11), "sms", "reamintire_convocare", 3, "eroare"),
            (_la(2026, 11, 30), "email", "document", 1, "trimis"),
            (_la(2026, 10), "email", "inrolare", 1, "trimis"),
        ]:
            m = Mesaj.objects.create(canal=canal, destinatar="x", scop=scop, segmente=seg, stare=stare,
                                     persoana=self.prop)
            Mesaj.objects.filter(pk=m.pk).update(creat_la=cand)

    def test_sumar_pe_luna_fara_erori(self):
        s = sumar_luna(date(2026, 11, 1))
        self.assertEqual((s["email"], s["sms"], s["segmente"], s["erori"], s["simulate"]), (2, 2, 3, 1, 1))
        self.assertEqual((s["erori_email"], s["erori_sms"]), (0, 1))
        pe_scop = {r["scop"]: r for r in s["scopuri"]}
        self.assertEqual(pe_scop["convocare"]["segmente"], 2)
        self.assertNotIn("reamintire_convocare", pe_scop)
        self.assertEqual(pe_scop["cod_vot"]["eticheta"], "Cod: vot")

    def test_istoric_include_lunile_goale(self):
        Mesaj.objects.filter(scop="inrolare").update(creat_la=_la(2026, 8))
        r = istoric(date(2026, 11, 1), luni=12)  # doesn't go back before the first message (August)
        self.assertEqual([x["cheie"] for x in r], ["2026-11", "2026-10", "2026-09", "2026-08"])
        self.assertEqual([(x["email"], x["sms"]) for x in r], [(2, 2), (0, 0), (0, 0), (1, 0)])

    def test_pagina_doar_pentru_presedinte(self):
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get("/mesaje/").status_code, 403)
        self.client.force_login(self.u_cenz)
        self.assertEqual(self.client.get("/mesaje/").status_code, 403)
        self.client.force_login(self.u_pres)
        r = self.client.get("/mesaje/?luna=2026-11")
        self.assertContains(r, "noiembrie 2026")
        self.assertContains(r, "Convocare la ședință")
        r = self.client.get("/mesaje/?luna=2026-11&canal=sms&stare=eroare")
        self.assertContains(r, "Reamintire convocare")
        self.assertNotContains(r, "Cod: vot</td>")
        self.assertEqual(self.client.get("/mesaje/?luna=nu-e-luna").status_code, 404)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_export_csv(self):
        self.client.force_login(self.u_pres)
        r = self.client.get("/mesaje/export.csv?luna=2026-11&canal=sms")
        self.assertEqual(r["Content-Type"], "text/csv; charset=utf-8")
        linii = r.content.decode("utf-8-sig").strip().splitlines()
        self.assertEqual(len(linii), 4)  # header + 3 SMS (including the failed one)
        self.assertIn("Segmente SMS", linii[0])


class CodAscunsTests(Baza):
    def test_codul_nu_ajunge_in_evidenta(self):
        m = trimite("email", "ion@exemplu.ro", "codul 123456", subiect="Codul tău de confirmare Asocio: 123456",
                    scop="cod_vot", persoana=self.prop)
        self.assertNotIn("123456", m.subiect)
        self.client.force_login(self.u_pres)
        self.assertNotContains(self.client.get("/mesaje/"), "123456")


class FailedByChannelTests(Baza):
    def test_dashboard_card_names_the_failed_channel(self):
        """Failed emails must not read as failed SMS on the dashboard card, nor count as sent."""
        for _ in range(2):
            Mesaj.objects.create(canal="email", destinatar="x@exemplu.ro", scop="inrolare", stare="eroare")
        self.client.force_login(self.u_pres)
        r = self.client.get("/")
        self.assertContains(r, "2 e-mailuri eșuate")
        self.assertNotContains(r, "SMS eșuat")
        self.assertEqual(r.context["mesaje_luna"]["email"], 0)
        r = self.client.get("/mesaje/")
        self.assertContains(r, "2 e-mail · 0 SMS")

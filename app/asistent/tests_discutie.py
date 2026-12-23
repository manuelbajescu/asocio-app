"""The conversation: what the model gets, what it can and can't do, what the president sees, the server's own service."""
import io
import json
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone

from asociatie import servicii as servicii_asociatie
from asociatie.models import Apartament, Eveniment, Persoana, Proprietate
from sedinte.models import PunctOrdineZi, Sedinta

from . import demo, discutie, servicii, situatie, unelte
from .furnizori import Folosire
from .models import Ciorna, Consum, Discutie, Mesaj, Poza, SetariAsistent
from .pagini import PAGINI, linkuri
from .tests import poza_jpeg
from .tests_sarcini import BazaSarcini, formular

SERVICIU = override_settings(ASSISTANT_GATEWAY_URL="http://releu:8001", ASSISTANT_GATEWAY_TOKEN="bloc.semn")
CAMPURI = {"tip": "comitet", "data": "2027-01-12", "ora": "19:00", "locatie": "", "fizic": True, "online": False,
           "link_online": "", "descriere": ""}


def raspuns(text="Bine.", **alte):
    return {"text": text, "recomandari": [], "raspunsuri": [], "pagini": [], **alte}


def unealta(nume, **date):
    return [{"type": "thinking", "thinking": "", "signature": "semn"},
            {"type": "tool_use", "id": f"toolu_{nume}", "name": nume, "input": date}]


def sedinta_noua(ciorna="", randuri=(), **campuri):
    f = formular({**CAMPURI, **campuri}, randuri)
    del f["found"]
    return unealta("ciorna_sedinta", ciorna=ciorna, **f)


class BazaDiscutie(BazaSarcini):
    def spune(self, text="Salut", **alte):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post("/asistent/discutie/trimite/", {"text": text, **alte}, headers={"X-Asistent": "1"})

    def lucreaza_la(self, *pasi, folosire=None):
        """Run the background command. A list is a step with tool calls, a dict the final answer, a string an error."""
        def pas(x):
            f = folosire or Folosire(1000, 500, Decimal("0.01"))
            if isinstance(x, str):
                return [], None, f, x
            if isinstance(x, dict):
                return [{"type": "text", "text": json.dumps(x)}], x, f, ""
            return x, None, f, ""

        self.vazute = []  # the history is one growing list: keep what each step was given
        with mock.patch("asistent.discutie.Anthropic") as f:
            f.return_value.prin_serviciu = bool(servicii.adresa_serviciu())
            raspunsuri = iter([pas(x) for x in pasi])

            def discuta(_instructiuni, _unelte, mesaje, *_a):
                self.vazute.append(json.loads(json.dumps(mesaje)))
                return next(raspunsuri)

            f.return_value.discuta.side_effect = discuta
            call_command("asistent_raspunde", str(Discutie.objects.latest("pk").pk))
        return self.fereastra()

    def fereastra(self):
        return self.client.get("/asistent/discutie/", headers={"X-Asistent": "1"})


class FereastraTests(BazaDiscutie):
    def test_pe_orice_pagina_doar_la_presedinte(self):
        for cale in ("/", "/sedinte/", "/documente/", "/apartamente/"):
            self.assertContains(self.client.get(cale), "data-ch-deschide", count=1)
        pagina = self.client.get("/asistent/")
        self.assertNotContains(pagina, "data-ch-deschide")
        self.assertContains(pagina, 'id="ch"', count=1)
        self.client.force_login(self.u_prop)
        self.assertNotContains(self.client.get("/"), 'id="ch"')
        for cale in ("trimite/", "noua/", "reincearca/"):
            self.assertEqual(self.client.post("/asistent/discutie/" + cale, {"text": "x"}).status_code, 403)
        self.client.force_login(self.u_pres)
        self.porneste(activ=False)
        self.assertNotContains(self.client.get("/"), 'id="ch"')

    def test_la_deschidere_recomanda_fara_sa_intrebe_furnizorul(self):
        s = Sedinta.objects.create(tip="comitet", data_ora=timezone.now() + timedelta(days=3))
        r = self.fereastra()
        self.assertContains(r, "Convoacă ședința din")
        self.assertContains(r, f'href="/sedinte/{s.pk}/"')
        self.popen.assert_not_called()

    def test_intrebare_si_raspuns(self):
        r = self.spune("Ce am de <b>făcut</b>?", cale="/sedinte/")
        self.assertContains(r, "data-ch-stare=\"lucru\"")
        self.assertContains(r, "&lt;b&gt;făcut")
        self.assertIn("asistent_raspunde", self.popen.call_args.args[0])
        self.assertContains(self.spune("Și încă ceva"), "Așteaptă răspunsul")
        r = self.lucreaza_la(unealta("vezi_situatia"), raspuns(
            "Pregătește <i>adunarea</i>.\nAi timp.", raspunsuri=["Da"], pagini=["sedinte", "inexistenta"], recomandari=[
                {"titlu": "Adunarea", "motiv": "Trece anul.", "sursa": "sedinte", "cerere": "Pregătește adunarea."}]))
        self.assertContains(r, "&lt;i&gt;adunarea&lt;/i&gt;")
        for x in ('data-ch-spune="Da"', 'data-ch-adauga="Pregătește adunarea."', 'href="/sedinte/"'):
            self.assertContains(r, x)
        prima, doua = self.vazute
        self.assertIn("The president is on the page: sedinte.", prima[0]["content"][0]["text"])
        self.assertEqual(doua[:1], prima)  # append-only
        self.assertEqual(doua[1]["content"][0]["type"], "thinking")
        self.assertIn("Association:", doua[2]["content"][0]["content"])
        self.assertEqual(Consum.objects.filter(rezervat=False).count(), 2)
        self.assertFalse(Eveniment.objects.filter(descriere__contains="făcut").exists())
        # the next message continues the same history
        self.spune("Da")
        self.lucreaza_la(raspuns())
        self.assertEqual(self.vazute[0][:4], [*doua, self.vazute[0][3]])

    def test_discutia_e_doar_a_celui_care_o_poarta(self):
        self.spune("Secret")
        alt = get_user_model().objects.create_user("alt", password="x")
        self.assertIsNone(discutie.curenta(alt))

    def test_esecul_se_reia_fara_urme(self):
        self.spune("Întâi")
        r = self.lucreaza_la(unealta("vezi_situatia"), "aglomerat")
        self.assertContains(r, "Furnizorul e aglomerat")
        self.assertEqual(Discutie.objects.get().istoric, [])
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post("/asistent/discutie/reincearca/", headers={"X-Asistent": "1"})
        self.assertContains(self.lucreaza_la(raspuns("Gata acum.")), "Gata acum.")
        self.assertEqual(len(self.vazute[0]), 1)

    def test_proces_intrerupt_discutie_noua_si_reluare(self):
        self.spune("Unu")
        Discutie.objects.update(actualizata_la=timezone.now() - timedelta(minutes=5))
        self.assertContains(self.fereastra(), "Încearcă din nou")
        self.client.post("/asistent/discutie/noua/", headers={"X-Asistent": "1"})
        self.assertNotContains(self.fereastra(), "Unu")
        self.spune("Doi")
        Discutie.objects.filter(stare="asteptare").update(stare="libera", actualizata_la=timezone.now() - timedelta(hours=13))
        self.assertNotContains(self.fereastra(), "Doi")

    def test_mesaj_gol_si_fara_javascript(self):
        self.assertContains(self.spune("  "), "Scrie un mesaj sau adaugă o poză.")
        self.assertFalse(Discutie.objects.exists())
        self.assertRedirects(self.client.post("/asistent/discutie/trimite/", {"text": "Salut"}), "/asistent/")
        self.assertContains(self.client.get("/asistent/"), "Salut")

    def test_limita_lunara(self):
        self.porneste(limita_usd=1)
        Consum.objects.create(model="x", cost_usd=Decimal("0.95"))
        self.spune()
        self.assertContains(self.lucreaza_la(raspuns()), "limita lunară")
        self.assertEqual(self.vazute, [])

    def test_paginile_din_raspunsuri_exista(self):
        for url, _eticheta in linkuri(PAGINI):
            self.assertEqual(self.client.get(url).status_code, 200, url)


class CiorneTests(BazaDiscutie):
    def test_ciorna_se_face_se_schimba_si_se_salveaza_doar_de_presedinte(self):
        self.spune("Sedinta de comitet, 12 ianuarie ora 19:00")
        r = self.lucreaza_la(sedinta_noua(), raspuns("Unde o țineți?"))
        c = Ciorna.objects.get()
        self.assertIn("Missing, ask for it: locatie", self.vazute[1][2]["content"][0]["content"])
        self.assertContains(r, f'href="/asistent/ciorne/{c.cod}/"')
        self.assertContains(r, "marți, 12 ianuarie 2027")
        self.assertContains(r, "de completat")
        self.assertFalse(Sedinta.objects.exists())

        # the president edits by hand; the assistant is told, and changes the same draft
        self.trimite(c, actiune="pastreaza", ora="18:30")
        self.spune("Tot în sala de la parter. Trece și liftul.")
        r = self.lucreaza_la(sedinta_noua(str(c.cod), [{"titlu": "Liftul", "descriere": "", "tip": "vot"}], ora="18:30",
                                          locatie="Sala de la parter"), raspuns("Am trecut."))
        self.assertIn("after the president's own edits", self.vazute[0][-1]["content"][0]["text"])
        self.assertIn("18:30", self.vazute[0][-1]["content"][0]["text"])
        self.assertEqual(Ciorna.objects.get().date["campuri"]["locatie"], "Sala de la parter")
        self.assertContains(r, "data-ch-ciorna", count=1)  # only under the last message
        self.assertContains(r, "1. Liftul")

        self.trimite(c)
        s = Sedinta.objects.get()
        self.assertEqual((s.stare, s.locatie, s.puncte.count()), ("ciorna", "Sala de la parter", 1))
        r = self.fereastra()
        self.assertContains(r, "Ședința a fost creată ca ciornă.")
        self.assertContains(r, "Ce urmează?")
        self.spune("Ce urmează?")
        self.lucreaza_la(sedinta_noua(str(c.cod)), raspuns())
        self.assertIn("no longer exists", self.vazute[0][-1]["content"][0]["text"])
        self.assertIn("no longer exists", self.vazute[1][-1]["content"][0]["content"])
        self.assertEqual(Ciorna.objects.count(), 0)

    def test_o_forma_veche_a_paginii_nu_se_salveaza(self):
        self.spune("Ședință")
        self.lucreaza_la(sedinta_noua(), raspuns())
        c = Ciorna.objects.get()
        veche = unelte.amprenta(c)
        self.spune("Mai târziu")
        self.lucreaza_la(sedinta_noua(str(c.cod), ora="20:00"), raspuns())
        r = self.client.post(f"/asistent/ciorne/{c.cod}/", {"versiune": veche, "actiune": "salveaza", "ora": "19:00"},
                             follow=True)
        self.assertContains(r, "Ciorna s-a schimbat între timp")
        self.assertFalse(Sedinta.objects.exists())
        self.assertEqual(Ciorna.objects.get().date["campuri"]["ora"], "20:00")

    def test_stearsa_de_presedinte(self):
        self.spune("Ședință")
        self.lucreaza_la(sedinta_noua(), raspuns())
        self.client.post(f"/asistent/ciorne/{Ciorna.objects.get().cod}/renunta/")
        self.assertContains(self.fereastra(), "Ai șters ciorna: ședință nouă.")

    def test_poza_pleaca_fara_metadate_si_trece_la_ciorna(self):
        self.spune("Ia de aici", poze=[SimpleUploadedFile("Ion.jpg", poza_jpeg())])
        r = self.lucreaza_la(sedinta_noua(), raspuns())
        imagine = self.vazute[0][0]["content"][0]
        self.assertEqual(imagine["source"]["media_type"], "image/jpeg")
        p = Poza.objects.get()
        self.assertEqual((p.ciorna, p.pregatita), (Ciorna.objects.get(), True))
        self.assertContains(r, f"/asistent/poze/{p.pk}/")
        self.assertNotIn("base64", json.dumps(Discutie.objects.get().istoric))
        # once deleted, the conversation goes on without it, and without the reasoning tied to it
        self.client.post(f"/asistent/ciorne/{p.ciorna.cod}/renunta/")
        self.assertEqual(self.fisiere(), [])
        self.spune("Mai departe")
        self.lucreaza_la(raspuns())
        self.assertNotIn("thinking", json.dumps(self.vazute[0]))
        self.assertIn("deleted since", self.vazute[0][0]["content"][0]["text"])

    def test_unelte_gresite_nu_opresc_raspunsul(self):
        self.spune("x")
        self.lucreaza_la(unealta("sterge_tot"), unealta("ciorna_sedinta", ciorna="", campuri="x"),
                         unealta("ciorna_pv", ciorna="", sedinta="7", puncte=[]), unealta("vezi_sedinta", sedinta="x"), raspuns())
        rezultate = [m["content"][0] for m in self.vazute[-1] if m["content"][0]["type"] == "tool_result"]
        self.assertEqual([x["is_error"] for x in rezultate], [True, True, True, False])
        self.assertFalse(Ciorna.objects.exists())

    def test_nicio_unealta_nu_schimba_evidenta(self):
        """The registry of tools is the whole of what the model can do: lookups and drafts."""
        nume = {u["name"] for u in unelte.definitii()}
        self.assertEqual({n for n in nume if not n.startswith("ciorna_")}, set(unelte.CAUTARI))
        self.assertEqual(json.dumps(unelte.definitii()), json.dumps(unelte.definitii()))

    def test_curatenie(self):
        self.spune("x", poze=[SimpleUploadedFile("x.jpg", poza_jpeg())])
        Mesaj.objects.update(creat_la=timezone.now() - timedelta(days=8))
        servicii.curata()
        self.assertEqual((self.fisiere(), Discutie.objects.count()), ([], 1))
        Discutie.objects.update(actualizata_la=timezone.now() - timedelta(days=31))
        servicii.curata()
        self.assertFalse(Discutie.objects.exists())


class CautariTests(BazaDiscutie):
    def test_contactele_doar_pentru_cei_cautati(self):
        ap = Apartament.objects.create(numar="88")
        p = Persoana.objects.create(prenume="Elena", nume="Țurcanu", telefon="0722000088", email="elena@exemplu.ro")
        Proprietate.objects.create(persoana=p, apartament=ap, data_inceput="2020-01-01")
        for cautare in ("turcanu", "Elena Țurcanu", "88"):
            self.assertIn("elena@exemplu.ro", situatie.proprietari(cautare), cautare)
        self.assertNotIn("@", situatie.proprietari(""))
        self.assertNotIn("Țurcanu", situatie.generala())
        for i in range(7):
            x = Persoana.objects.create(prenume=f"P{i}", nume="Țurcanu", telefon=f"072200010{i}")
            Proprietate.objects.create(persoana=x, apartament=ap, data_inceput="2020-01-01")
        self.assertNotIn("0722", situatie.proprietari("turcanu").replace(" ", ""))

    def test_sedinta_fara_nume_de_participanti(self):
        s = self.sedinta_incheiata()
        s.participanti.create(persoana=self.prop, prezenta="personal")
        text = situatie.sedinta(str(s.pk))
        self.assertIn("Contractul de curățenie", text)
        self.assertNotIn(self.prop.nume, text)
        self.assertIn("Contractul", situatie.cauta("contract"))
        self.assertIsNone(situatie.sedinta("999"))

    def test_semnalele(self):
        self.assertEqual(situatie.semnale(), [])
        s = self.sedinta_incheiata()
        viitoare = Sedinta.objects.create(tip="comitet", data_ora=timezone.now() + timedelta(days=2))
        PunctOrdineZi.objects.create(sedinta=viitoare, ordine=1, titlu="Parcarea", stare="propus")
        titluri = " ".join(x["titlu"] for x in situatie.semnale())
        for x in ("Convoacă ședința", "Termină procesul-verbal", "Răspunde la propunerile"):
            self.assertIn(x, titluri)
        self.assertIn(f"/sedinte/{s.pk}/?tab=pv", [x["url"] for x in situatie.semnale()])

    def test_pagina_curenta_fara_secrete(self):
        self.assertEqual(discutie.pagina("/sedinte/12/"), "sedinta 12")
        for cale in ("/activare/token-secret/", "/nu-exista/", "x", ""):
            self.assertEqual(discutie.pagina(cale), "", cale)


@SERVICIU
class ServiciuTests(BazaDiscutie):
    """The server's own service holds the key: the president only turns the assistant on."""

    def setUp(self):
        super().setUp()
        self.stare = {"model": "claude-opus-5-6", "limita": "5.00", "folosit": "1.25", "cont": "a1"}
        self.porneste(serviciu_acceptat=True, pornit_de=self.u_pres, cheie_criptata="", cheie_sfarsit="", cheie_de=None)
        p = mock.patch("asistent.servicii.urllib.request.urlopen", side_effect=self.deschide)
        self.urlopen = p.start()
        self.addCleanup(p.stop)

    def deschide(self, cerere, timeout):
        if self.stare is None:
            raise OSError("cazut")
        return io.BytesIO(json.dumps(self.stare).encode())

    def test_pornire_cu_acord_fara_cheie(self):
        self.porneste(activ=True, serviciu_acceptat=False, pornit_de=None)  # it was on with the president's own key
        self.assertFalse(servicii.activ())
        r = self.client.get("/asistent/setari/")
        self.assertNotContains(r, 'name="cheie"')
        self.assertNotContains(r, "limita_usd")
        self.assertContains(r, "1,25 $")
        self.assertContains(self.client.post("/asistent/setari/stare/", {"activ": "1", "date": "on"}), 'name="cost"')
        self.assertFalse(servicii.activ())
        self.client.post("/asistent/setari/stare/", {"activ": "1", "date": "on", "cost": "on"})
        self.assertTrue(servicii.activ())
        self.assertIn("costul pentru asociație", Eveniment.objects.filter(actiune="asistent_setari").first().descriere)
        self.assertEqual(self.client.post("/asistent/setari/cheie/", {"cheie": "x"}).status_code, 404)

    def test_se_opreste_cu_mandatul_celui_care_l_a_pornit(self):
        servicii_asociatie.adauga_mandat(None, self.prop, "presedinte", timezone.localdate(), "")
        self.assertFalse(servicii.activ())

    def test_cererea_foloseste_semnul_instantei_si_nu_numara_aici(self):
        self.spune()
        with mock.patch("asistent.furnizori.Anthropic.__init__", return_value=None):
            self.lucreaza_la(raspuns())
        s = SetariAsistent.curente()
        self.assertEqual(servicii.cheia(s), "bloc.semn")
        self.assertEqual(self.urlopen.call_args.args[0].headers["Authorization"], "Bearer bloc.semn")
        self.assertFalse(Consum.objects.exists())
        # another provider account: the reasoning signed for the first one is left out
        d = Discutie.objects.get()
        d.istoric[-1]["content"].insert(0, {"type": "thinking", "thinking": "", "signature": "x"})
        d.save()
        self.stare["cont"] = "b2"
        self.spune("Iar")
        self.lucreaza_la(raspuns())
        self.assertNotIn("thinking", json.dumps(self.vazute[0]))

    def test_serviciul_cazut(self):
        self.stare = None
        with self.assertLogs("asistent.servicii", "WARNING"):
            self.assertContains(self.client.get("/asistent/setari/"), "Nu am putut citi acum consumul")
            self.spune()
            self.assertContains(self.lucreaza_la(raspuns()), "din motive care țin de Asocio")
        self.assertEqual(self.vazute, [])


class DiscutieDemoTests(BazaDiscutie):
    @override_settings(ASOCIO_DEMO=True)
    def test_doar_replicile_pregatite(self):
        self.spune("numele meu adevărat")
        self.assertFalse(Mesaj.objects.exists())
        r = self.fereastra()
        self.assertContains(r, demo.CE_AM)
        self.spune(demo._incepe())
        self.spune("\n".join([demo.RECOMANDARI[0]["cerere"], demo.ACOLO_LIFT]))
        self.spune(demo.VOTAM)
        r = self.spune(demo.MUTA)
        self.assertContains(r, "18:30")
        c = Ciorna.objects.get()
        self.assertEqual([(x["titlu"], x["tip"]) for x in c.randuri], [
            ("Contractul de curățenie pe 2027", "vot"), (demo.LIFT, "vot")])
        for replica in (demo.CE_AM, demo.INTREBARE):
            self.assertEqual(self.spune(replica).status_code, 200)
        self.trimite(c)
        self.assertEqual(Sedinta.objects.get().puncte.count(), 2)
        self.assertContains(self.spune(demo.MUTA), "Ciorna nu mai există")
        self.popen.assert_not_called()

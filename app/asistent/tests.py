import io
import json
import shutil
import tempfile
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import anthropic
from django.contrib.staticfiles import finders
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from django.utils import timezone
from PIL import Image

from asociatie import servicii as servicii_asociatie
from asociatie.models import Apartament, Eveniment, Mandat, Persoana, Proprietate, Scara
from asociatie.tests import PAROLA, Baza as BazaAsociatie

from . import criptare, imagini, lista, servicii
from .demo import raspuns_demo
from .furnizori import Anthropic, Folosire, cost
from .models import Ciorna, Consum, Poza, SetariAsistent

CHEIE = "sk-ant-api03-cheie-de-test-4f2A"


def poza_jpeg(marime=(800, 600), exif=True) -> bytes:
    im, out = Image.new("RGB", marime, "white"), io.BytesIO()
    date = Image.Exif()
    if exif:
        date[0x0112] = 6  # turned 90 degrees
        date[0x0110] = "Telefonul lui Ion"
        date.get_ifd(0x8825)[1] = "N"  # GPS
    im.save(out, "JPEG", exif=date)
    return out.getvalue()


def rand(ap="10", nume="Marin", prenume="Elena", scara="A", neclar=(), **alte):
    return {"scara": scara, "apartament": ap, "nume": nume, "prenume": prenume, "calitate": "proprietar",
            "neclar": [{"camp": c, "variante": v} for c, v in neclar], **alte}


def raspuns(*randuri):
    return {"este_lista": True, "observatii": "", "randuri": list(randuri)}


class Baza(BazaAsociatie):
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        s = override_settings(MEDIA_ROOT=self.media)
        s.enable()
        self.addCleanup(s.disable)
        p = mock.patch("asistent.servicii.subprocess.Popen")
        self.popen = p.start()
        self.addCleanup(p.stop)
        self.client.force_login(self.u_pres)

    def porneste(self, **setari):
        s = SetariAsistent.curente()
        s.activ, s.cheie_criptata, s.cheie_sfarsit = True, criptare.cripteaza(CHEIE), CHEIE[-4:]
        s.cheie_de, s.cheie_verificata_la = self.u_pres, timezone.now()
        for k, v in setari.items():
            setattr(s, k, v)
        s.save()
        return s

    def incarca(self, *fisiere, **date):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post("/asistent/import/", {
                "poze": [SimpleUploadedFile("acasa la Ion.jpg", f) for f in fisiere or [poza_jpeg()]], **date})

    def lucreaza(self, rasp=None, folosire=None, eroare=""):
        """Run the background command with the provider's answer replaced."""
        folosire = folosire or Folosire(9000, 5000, Decimal("0.136"))
        with mock.patch("asistent.servicii.Anthropic") as furnizor:
            furnizor.return_value.citeste.return_value = (rasp, folosire, eroare)
            call_command("asistent_lucreaza")
        return furnizor

    def ciorna(self, *randuri):
        return Ciorna.objects.create(stare="gata", date=lista.curata(raspuns(*randuri)), creata_de=self.u_pres)

    def fisiere(self):
        return [p for p in Path(self.media).rglob("*") if p.is_file()]


class SetariTests(Baza):
    def adauga(self, eroare="", **date):
        with mock.patch("asistent.views.servicii.verifica_cheia", return_value=eroare) as v:
            r = self.client.post("/asistent/setari/cheie/", {"cheie": CHEIE, "parola": PAROLA, **date})
        return r, v

    def test_oprit_la_inceput_si_doar_pentru_presedinte(self):
        self.assertNotContains(self.client.get("/"), 'href="/asistent/"')
        self.assertRedirects(self.client.get("/asistent/"), "/asistent/setari/")
        self.assertContains(self.client.get("/apartamente/import/"), "/asistent/setari/")
        self.porneste()
        self.assertContains(self.client.get("/"), 'href="/asistent/"')
        for u in (self.u_prop, self.u_cenz):
            self.client.force_login(u)
            for cale in ("/asistent/", "/asistent/setari/", "/asistent/import/"):
                self.assertEqual(self.client.get(cale).status_code, 403, cale)
            self.assertNotContains(self.client.get("/asociatie/"), "/asistent/")

    @override_settings(ASSISTANT_ENABLED=False)
    def test_serverul_il_poate_opri(self):
        self.porneste()
        self.assertEqual(self.client.get("/asistent/").status_code, 404)
        self.assertEqual(self.client.get("/asistent/setari/").status_code, 404)
        self.assertNotContains(self.client.get("/"), "/asistent/")

    def test_cheia_se_pastreaza_criptata_si_nu_se_mai_afiseaza(self):
        r, _ = self.adauga()
        self.assertRedirects(r, "/asistent/setari/")
        s = SetariAsistent.curente()
        self.assertNotIn(CHEIE, s.cheie_criptata)
        self.assertEqual(servicii.cheia(s), CHEIE)
        self.assertFalse(s.activ)  # turning it on is a separate step
        pagina = self.client.get("/asistent/setari/")
        self.assertNotContains(pagina, CHEIE)
        self.assertContains(pagina, "••••4f2A")
        self.assertFalse(Eveniment.objects.filter(descriere__contains=CHEIE).exists())
        self.assertTrue(Eveniment.objects.filter(actiune="asistent_cheie", utilizator=self.u_pres).exists())
        with override_settings(SECRET_KEY="alt-secret"):
            self.assertIsNone(servicii.cheia(s))
        with override_settings(ASSISTANT_ENCRYPTION_KEY="separat"):
            self.assertIsNone(servicii.cheia(s))

    def test_cheia_cere_parola_si_verificare(self):
        r, v = self.adauga(parola="gresita-de-tot")
        self.assertContains(r, "Parola nu e corectă.")
        self.assertNotContains(r, CHEIE)
        v.assert_not_called()
        self.adauga(cheie="sk-altceva")[1].assert_not_called()
        r, _ = self.adauga(eroare="cheie_invalida")
        self.assertContains(r, "nu acceptă cheia")
        self.assertEqual(SetariAsistent.curente().cheie_criptata, "")

    def test_parola_gresita_se_limiteaza(self):
        for _ in range(5):
            self.adauga(parola="gresita-de-tot")
        r, v = self.adauga()
        self.assertContains(r, "Prea multe încercări")
        v.assert_not_called()

    def test_pornit_doar_cu_cheie_si_oprirea_o_pastreaza(self):
        self.client.post("/asistent/setari/stare/", {"activ": "1"})
        self.assertFalse(servicii.activ())
        self.porneste(activ=False)
        r = self.client.post("/asistent/setari/stare/", {"activ": "1"})
        self.assertContains(r, 'name="date"')  # the data note has to be accepted
        self.assertNotContains(r, 'name="cost"')
        self.assertFalse(servicii.activ())
        self.client.post("/asistent/setari/stare/", {"activ": "1", "date": "on"})
        self.assertTrue(servicii.activ())
        self.client.post("/asistent/setari/stare/", {"activ": "0"})
        s = SetariAsistent.curente()
        self.assertEqual((s.activ, servicii.cheia(s)), (False, CHEIE))
        self.client.post("/asistent/setari/cheie/sterge/")
        self.assertEqual(SetariAsistent.curente().cheie_criptata, "")

    def test_preferinte_in_jurnal(self):
        self.porneste()
        self.client.post("/asistent/setari/", {"model": "economic", "limita_usd": "12"})
        s = SetariAsistent.curente()
        self.assertEqual((s.model, s.limita_usd), ("economic", 12))
        self.assertIn("din 5 $ în 12 $", Eveniment.objects.filter(actiune="asistent_setari").first().descriere)
        r = self.client.post("/asistent/setari/", {"model": "economic", "limita_usd": "0"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(SetariAsistent.curente().limita_usd, 12)

    def test_cheia_dispare_cand_se_schimba_presedintele(self):
        self.porneste()
        servicii_asociatie.adauga_mandat(None, self.prop, "presedinte", timezone.localdate(), "")
        s = SetariAsistent.curente()
        self.assertEqual((s.activ, s.cheie_criptata, s.cheie_de), (False, "", None))
        self.assertIn("s-a încheiat mandatul", Eveniment.objects.filter(actiune="asistent_cheie").first().descriere)

    def test_corectarea_unui_mandat_vechi_nu_atinge_cheia(self):
        self.porneste()
        Mandat.objects.create(persoana=self.prop, rol="presedinte", data_inceput="2020-01-01", data_sfarsit="2021-01-01")
        self.assertEqual(servicii.cheia(SetariAsistent.curente()), CHEIE)

    def test_verificarea_nu_pune_cheia_in_linia_de_comanda(self):
        with mock.patch("asistent.servicii.subprocess.run") as run:
            run.return_value = SimpleNamespace(returncode=0, stdout="fara_acces\n")
            self.assertEqual(servicii.verifica_cheia(CHEIE, "precis"), "fara_acces")
        self.assertNotIn(CHEIE, " ".join(run.call_args.args[0]))
        self.assertEqual(run.call_args.kwargs["input"], CHEIE)


class ImaginiTests(SimpleTestCase):
    def test_poza_iese_dreapta_mica_si_fara_metadate(self):
        out = imagini.pregateste(io.BytesIO(poza_jpeg((4000, 3000))))
        im = Image.open(io.BytesIO(out))
        self.assertGreater(im.height, im.width)
        self.assertLessEqual(imagini.tokeni(*im.size), imagini.MAX_PETICE)
        self.assertGreater(im.height, 2000)
        self.assertEqual(len(im.getexif()), 0)
        self.assertNotIn(b"Telefonul", out)

    def test_heic_si_png_transparent(self):
        import pillow_heif

        pillow_heif.register_heif_opener()
        for tip, mod in (("HEIF", "RGB"), ("PNG", "RGBA")):
            f = io.BytesIO()
            Image.new(mod, (300, 200)).save(f, tip)
            self.assertEqual(imagini.extensie(f), imagini.FORMATE[tip])
            im = Image.open(io.BytesIO(imagini.pregateste(f)))
            self.assertEqual((im.format, im.size), ("JPEG", (300, 200)))
        self.assertEqual(im.getpixel((5, 5)), (255, 255, 255))

    def test_altceva_decat_o_poza(self):
        gif = io.BytesIO()
        Image.new("RGB", (5, 5)).save(gif, "GIF")
        for continut in (b"%PDF-1.4", b"", b"<svg/>", gif.getvalue()):
            with self.assertRaises(imagini.PozaInvalida):
                imagini.extensie(io.BytesIO(continut))


class CitireTests(Baza):
    def test_de_la_poza_la_ciorna(self):
        self.porneste()
        r = self.incarca(poza_jpeg(), poza_jpeg(), scara="A")
        c = Ciorna.objects.get()
        self.assertRedirects(r, f"/asistent/ciorne/{c.cod}/")
        self.assertIn("asistent_lucreaza", self.popen.call_args.args[0])
        self.assertContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), "Pregătesc ciorna")
        self.assertEqual(self.client.get(f"/asistent/poze/{c.poze.first().pk}/").status_code, 404)  # not cleaned yet

        furnizor = self.lucreaza(raspuns(rand(scara="", telefon="0722 000 010")))
        furnizor.assert_called_once_with(CHEIE, "claude-opus-5-6", "")
        poze = furnizor.return_value.citeste.call_args.args[2]
        self.assertEqual(len(poze), 2)
        self.assertNotIn(b"Telefonul", poze[0])
        c.refresh_from_db()
        self.assertEqual((c.stare, c.randuri[0]["scara"], c.randuri[0]["telefon"]), ("gata", "A", "0722000010"))
        self.assertEqual(len(self.fisiere()), 2)  # the originals, with their location, are gone
        self.assertNotIn(b"Telefonul", b"".join(p.read_bytes() for p in self.fisiere()))
        self.assertFalse(any("Ion" in p.name for p in self.fisiere()))
        consum = Consum.objects.get()
        self.assertEqual((consum.cost_usd, consum.rezervat), (Decimal("0.136"), False))
        r = self.client.get(f"/asistent/poze/{c.poze.first().pk}/")
        self.assertEqual((r["Content-Type"], r["Cache-Control"]), ("image/jpeg", "private, no-store"))
        self.assertFalse(Persoana.objects.filter(nume="Marin").exists())
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get(f"/asistent/poze/{c.poze.first().pk}/").status_code, 403)
        self.assertEqual(self.client.get(f"/asistent/ciorne/{c.cod}/").status_code, 403)

    def test_fisiere_refuzate(self):
        self.porneste()
        self.assertContains(self.incarca(b"%PDF-1.4"), "nu e o poză")
        self.assertContains(self.incarca(*[poza_jpeg()] * 7), "cel mult 6")
        self.assertFalse(Ciorna.objects.exists())

    def test_eroare_reincercare_si_renuntare(self):
        self.porneste()
        self.incarca()
        self.lucreaza(None, Folosire(), "aglomerat")
        c = Ciorna.objects.get()
        self.assertContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), "aglomerat")
        self.assertFalse(Consum.objects.exists())  # nothing processed, nothing counted
        self.client.post(f"/asistent/ciorne/{c.cod}/reincearca/")
        self.lucreaza({"este_lista": False, "observatii": "", "randuri": []})
        self.assertContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), "Nu am găsit o listă")
        self.assertEqual(Consum.objects.count(), 1)
        self.client.post(f"/asistent/ciorne/{c.cod}/renunta/")
        self.assertFalse(Ciorna.objects.exists())
        self.assertEqual(self.fisiere(), [])

    def test_limita_lunara_opreste_cererea(self):
        self.porneste(limita_usd=1)
        self.incarca()
        Consum.objects.create(model="x", cost_usd=Decimal("0.95"))
        furnizor = self.lucreaza(raspuns(rand()))
        furnizor.return_value.citeste.assert_not_called()
        self.assertEqual(Ciorna.objects.get().eroare, "limita")

    def test_raspunsul_nu_poate_costa_mai_mult_decat_a_ramas(self):
        self.porneste(limita_usd=1)
        self.incarca()
        Consum.objects.create(model="x", cost_usd=Decimal("0.70"))
        Consum.objects.create(model="x", cost_usd=Decimal("50"), creat_la=timezone.now() - timedelta(days=40))
        max_iesire = self.lucreaza(raspuns(rand())).return_value.citeste.call_args.args[4]
        self.assertLess(cost("necunoscut", servicii.TOKENI_TEXT, max_iesire), Decimal("0.30"))

    def test_oprit_sau_fara_mandat_nu_trimite(self):
        for schimbare in ({"activ": False}, {"cheie_de": self.u_prop}):
            Ciorna.objects.all().delete()
            self.porneste()
            self.incarca()
            self.porneste(**schimbare)
            self.lucreaza(raspuns(rand())).assert_not_called()
            self.assertEqual(Ciorna.objects.get().eroare, "oprit")

    def test_procesul_intrerupt_se_vede(self):
        self.porneste()
        c = Ciorna.objects.create(stare="in_lucru", pornita_la=timezone.now() - timedelta(minutes=5))
        self.assertIsNone(servicii.ia_urmatoarea())
        servicii.expira()
        c.refresh_from_db()
        self.assertEqual(c.stare, "in_lucru")
        Ciorna.objects.update(pornita_la=timezone.now() - timedelta(minutes=20))
        self.assertContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), "s-a întrerupt")

    def test_curatenie(self):
        self.porneste()
        self.incarca()
        self.lucreaza(raspuns(rand()))
        Ciorna.objects.update(creata_la=timezone.now() - timedelta(days=8))
        self.client.get("/")
        self.assertEqual((Ciorna.objects.count(), Poza.objects.count(), self.fisiere()), (1, 0, []))
        Ciorna.objects.update(creata_la=timezone.now() - timedelta(days=31))
        self.client.get("/")
        self.assertFalse(Ciorna.objects.exists())


class AnalizaTests(Baza):
    def analiza(self, *randuri):
        return lista.analizeaza(lista.curata(raspuns(*randuri))["randuri"])

    def test_cine_e_deja_in_aplicatie(self):
        # Same apartment and name, whatever the order, case or diacritics
        v = self.analiza(rand("2", "ION", "Stán"), rand("1", "", ""))
        self.assertEqual([(x["exista"], x["de_importat"]) for x in v], [(True, False)] * 2)

    def test_contactul_altcuiva_opreste_importul(self):
        v = self.analiza(rand(telefon="0722 111 222"), rand("11", "Stan", "Ion", telefon="+40722111222"),
                         rand("12", telefon="0722000012"), rand("13", "Dobre", "Ana", telefon="0722000012"))
        self.assertIn("Ion Stan", v[0]["erori"]["telefon"])
        self.assertEqual((v[1]["blocat"], v[1]["persoana_noua"]), (False, False))
        self.assertFalse(v[2]["blocat"])
        self.assertIn("telefon", v[3]["erori"])

    def test_apartament_cu_alt_proprietar_cere_confirmare(self):
        v = self.analiza(rand("2"))[0]
        self.assertTrue(v["blocat"])
        self.assertEqual(v["intrebari"][0]["cheie"], f"coprop-{self.ap2.pk}")

    def test_formatul_campurilor(self):
        v = self.analiza(rand(telefon="0722 00", email="fara-arond", camere="II", suprafata="mare", cota_parte="101"),
                         rand("14", scara=""), rand("", "Fara", "Numar"))
        self.assertEqual(set(v[0]["erori"]), {"telefon", "email", "camere", "suprafata", "cota_parte"})
        self.assertEqual(set(v[1]["erori"]), {"scara"})
        self.assertEqual(set(v[2]["erori"]), {"apartament"})

    def test_dublura_in_lista(self):
        v = self.analiza(rand(), rand())
        self.assertEqual([x["de_importat"] for x in v], [True, False])

    def test_raspunsul_modelului_se_curata(self):
        r = lista.curata(raspuns(rand(nume="x" * 500, telefon="0722.000.010\x00", calitate="șef", rol="presedinte",
                                      neclar=[("telefon", ["0722 000 010", "0722 000 010", ""]), ("rol", ["a"])]),
                                 rand("", "", "", "")))["randuri"]
        self.assertEqual(len(r), 1)
        self.assertEqual((len(r[0]["nume"]), r[0]["telefon"], r[0]["calitate"]), (100, "0722000010", "proprietar"))
        self.assertNotIn("rol", r[0])
        self.assertEqual(r[0]["neclar"], [{"camp": "telefon", "variante": ["0722000010"]}])


class ImportTests(Baza):
    def setUp(self):
        super().setUp()
        self.porneste()

    def trimite(self, c, actiune="importa", **campuri):
        """The form as the browser sends it, from the rendered fields."""
        date = {"actiune": actiune}
        for i, r in enumerate(c.randuri):
            date.update({f"r{i}-prezent": "1", f"r{i}-inclus": "on", **{f"r{i}-{k}": r[k] for k in lista.CAMPURI}})
        date.update({k.replace("__", "-"): v for k, v in campuri.items()})
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(f"/asistent/ciorne/{c.cod}/", {k: v for k, v in date.items() if v is not None})

    def test_importul_asteapta_raspunsul_la_neclaritati(self):
        c = self.ciorna(rand(telefon="0722 000 072", neclar=[("telefon", ["0722 000 072", "0722 000 012"])]))
        self.assertContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), "Telefonul e neclar")
        self.assertContains(self.trimite(c), "Mai sunt rânduri de verificat")
        self.assertFalse(Persoana.objects.filter(nume="Marin").exists())
        r = self.trimite(c, r0__telefon="0722 000 012", r0__ok="telefon")
        self.assertRedirects(r, "/apartamente/")
        self.assertEqual(Persoana.objects.get(nume="Marin").telefon, "0722000012")
        self.assertFalse(Ciorna.objects.exists())
        self.assertRedirects(self.trimite(c), "/asistent/")  # a second click finds nothing to import

    def test_nu_schimba_ce_exista_si_nu_trimite_nimic(self):
        Apartament.objects.filter(pk=self.ap1.pk).update(suprafata_utila="50.00")
        c = self.ciorna(rand("1", "Popescu", "Ana", telefon="0722999999", cota_parte="99"),
                        rand("1", "Marin", "Elena", cota_parte="99", suprafata="77", etaj="3", scara="a"),
                        rand("20", "Dobre", "Dan"))
        self.trimite(c, "salveaza", r1__ok=f"coprop-{self.ap1.pk}")
        c.refresh_from_db()
        self.trimite(c)  # the confirmation was kept with the draft
        self.ap1.refresh_from_db()
        self.pres.refresh_from_db()
        self.assertEqual((self.ap1.cota_parte, self.ap1.suprafata_utila, self.ap1.etaj), (50, 50, "3"))
        self.assertEqual(self.pres.telefon, "")
        self.assertEqual(Scara.objects.count(), 1)
        self.assertEqual(Proprietate.objects.filter(apartament=self.ap1).count(), 2)
        self.assertFalse(Persoana.objects.get(nume="Dobre").invitatii.exists())
        self.assertIn("pregătit de asistent", Eveniment.objects.filter(actiune="import").get().descriere)

    def test_rand_lasat_deoparte(self):
        c = self.ciorna(rand(), rand("11", "Dobre", "Ana", neclar=[("nume", [])]))
        self.trimite(c, r1__inclus=None)
        self.assertTrue(Persoana.objects.filter(nume="Marin").exists())
        self.assertFalse(Persoana.objects.filter(nume="Dobre").exists())

    def test_textul_din_poza_nu_ajunge_html(self):
        c = self.ciorna(rand(nume="<script>x</script>"))
        self.assertNotContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), "<script>x")


@override_settings(ASOCIO_DEMO=True)
class DemoTests(Baza):
    def test_demo_fara_cheie_si_fara_incarcari(self):
        SetariAsistent.objects.create(pk=1, activ=True)
        Apartament.objects.create(scara=self.sc, numar="14")
        self.assertNotContains(self.client.get("/asistent/import/"), 'type="file"')
        self.assertEqual(self.client.post("/asistent/setari/cheie/", {"cheie": CHEIE}).status_code, 404)
        self.assertNotContains(self.client.get("/asistent/setari/"), 'name="cheie"')
        self.incarca()
        self.popen.assert_not_called()
        c = Ciorna.objects.get()
        self.assertContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), "2 de verificat")
        self.assertContains(self.client.get("/asistent/"), "2 de verificat")

    def test_raspunsul_demo_respecta_schema(self):
        for r in raspuns_demo()["randuri"]:
            self.assertLessEqual(set(r), {*lista.CAMPURI, "neclar"})

    def test_scriptul_exista(self):
        self.assertTrue(finders.find("asistent/verifica.js"))


class FurnizorTests(SimpleTestCase):
    """The real SDK against a fake transport: what leaves and how each answer is read."""

    unelte = None

    def citeste(self, *evenimente, status=200, corp=None):
        self.cereri = []
        http = anthropic.DefaultHttpxClient.__mro__[1].__module__  # httpx2, whatever the SDK is built on
        httpx = __import__(http.split(".")[0])

        def raspunde(cerere):
            self.cereri.append(cerere)
            if corp is not None:
                return httpx.Response(status, json=corp)
            sse = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in evenimente)
            return httpx.Response(200, text=sse, headers={"content-type": "text/event-stream"})

        f = Anthropic(CHEIE, "claude-opus-5-6")
        f.client = anthropic.Anthropic(api_key=CHEIE, max_retries=0, http_client=anthropic.DefaultHttpxClient(
            transport=httpx.MockTransport(raspunde)))
        self.furnizor = f
        if self.unelte:
            f.prin_serviciu = True
            return f.discuta("sistem", self.unelte, [{"role": "user", "content": "x"}], lista.SCHEMA, 7000)
        return f.citeste("sistem", "cerere", [b"poza"], lista.SCHEMA, 7000)

    def evenimente(self, text, stop="end_turn", **usage):
        return [
            {"type": "message_start", "message": {
                "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "content": [],
                "stop_reason": None, "stop_sequence": None, "usage": {"input_tokens": 1000, "output_tokens": 1}}},
            {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}},
            {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
             "usage": {"input_tokens": 1000, "output_tokens": 500, **usage}},
            {"type": "message_stop"}]

    def test_cererea_si_raspunsul(self):
        date, folosire, eroare = self.citeste(*self.evenimente(json.dumps(raspuns(rand()))))
        self.assertEqual((date["este_lista"], eroare), (True, ""))
        self.assertEqual((folosire.intrare, folosire.iesire, folosire.cost), (1000, 500, Decimal("0.014")))
        cerere = self.cereri[0]
        corp = json.loads(cerere.content)
        self.assertEqual((corp["model"], corp["max_tokens"], corp["fallbacks"]), ("claude-opus-5-6", 7000, "default"))
        self.assertNotIn("tools", corp)
        self.assertEqual(corp["output_config"]["format"]["type"], "json_schema")
        self.assertEqual(cerere.headers["anthropic-beta"], Anthropic.BETA_REZERVA)
        self.assertEqual(cerere.headers["authorization"], f"Bearer {CHEIE}")

    def test_raspunsuri_nefolosibile_se_numara_la_cost(self):
        for stop, cod in (("max_tokens", "prea_lunga"), ("refusal", "refuz"), ("schema_enforcement_failed", "raspuns")):
            date, folosire, eroare = self.citeste(*self.evenimente('{"este_lista": tr', stop))
            self.assertEqual((date, eroare, folosire.iesire), (None, cod, 500), stop)

    def test_raspuns_de_la_modelul_de_rezerva(self):
        iteratii = [{"type": "message", "model": "claude-opus-5-6", "input_tokens": 1000, "output_tokens": 0,
                     "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0},
                    {"type": "fallback_message", "model": "alt-model", "input_tokens": 1000, "output_tokens": 500,
                     "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}]
        _, folosire, _ = self.citeste(*self.evenimente("{}", iterations=iteratii))
        self.assertEqual(folosire.cost, Decimal("0.0215"))

    def test_erori(self):
        for status, mesaj, cod in ((401, "x", "cheie_invalida"), (403, "x", "fara_acces"), (404, "x", "fara_acces"),
                                   (400, "Your credit balance is too low", "fara_credit"), (400, "x", "respinsa"),
                                   (429, "x", "aglomerat"), (529, "x", "aglomerat")):
            with self.assertLogs("asistent.furnizori", "WARNING") as jurnal:
                r = self.citeste(status=status, corp={"type": "error", "error": {"type": "e", "message": mesaj}})
            self.assertEqual((r[0], r[1].intrare, r[2]), (None, 0, cod))
            self.assertNotIn(CHEIE, "".join(jurnal.output))

    def test_un_pas_de_discutie(self):
        self.unelte = [{"name": "vezi_situatia", "description": "x", "input_schema": {"type": "object"}}]
        ev = self.evenimente("{}", "tool_use", cache_read_input_tokens=20_000)
        ev[1:4] = [
            {"type": "content_block_start", "index": 0, "content_block": {"type": "thinking", "thinking": "", "signature": ""}},
            {"type": "content_block_delta", "index": 0, "delta": {"type": "signature_delta", "signature": "semn"}},
            {"type": "content_block_stop", "index": 0},
            {"type": "content_block_start", "index": 1, "content_block": {
                "type": "tool_use", "id": "toolu_1", "name": "vezi_situatia", "input": {}}},
            {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '{"a": 1}'}},
            {"type": "content_block_stop", "index": 1}]
        continut, date, folosire, eroare = self.citeste(*ev)
        self.assertEqual((date, eroare), (None, ""))
        self.assertEqual((continut[0]["signature"], continut[1]["input"]), ("semn", {"a": 1}))
        self.assertEqual(folosire.cost, Decimal("0.018"))  # the cached part at a twentieth of the price
        corp = json.loads(self.cereri[0].content)
        self.assertEqual(corp["tools"], self.unelte)
        self.assertEqual(corp["cache_control"], {"type": "ephemeral"})
        self.assertNotIn("tool_choice", corp)
        date = self.citeste(*self.evenimente('{"text": "Da."}'))[1]
        self.assertEqual(date, {"text": "Da."})
        for status, mesaj, cod in ((402, "asocio_limita", "limita_asocio"), (401, "x", "serviciu"), (429, "x", "aglomerat")):
            with self.assertLogs("asistent.furnizori", "WARNING"):
                r = self.citeste(status=status, corp={"type": "error", "error": {"type": "e", "message": mesaj}})
            self.assertEqual(r[3], cod)

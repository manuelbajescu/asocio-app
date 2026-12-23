"""The tasks beyond the owners' list: the free request, meetings, minutes, documents, records, registers."""
from datetime import timedelta
from html.parser import HTMLParser
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone, translation

from asociatie.models import Apartament, Eveniment, Persoana, Proprietate, Scara
from consultari.models import Consultare
from documente.models import Document
from registre.models import Corespondenta, EvenimentTehnic, Operatie
from registre.servicii import verifica
from sedinte.models import Hotarare, ProcesVerbal, PunctOrdineZi, Sedinta
from sedinte.servicii import genereaza_continut_pv
from vot.models import VotPunct

from .demo import EXEMPLE, ciorna_demo
from .furnizori import Folosire
from .models import Ciorna, Consum
from .sarcini import RASPUNS, SARCINI, dirijare
from .tests import Baza, poza_jpeg


def formular(campuri, randuri=(), **alte):
    return {"found": True, "campuri": campuri, "randuri": list(randuri), "neclar": [], "observatii": "", **alte}


def dirijat(sarcina, **alte):
    return {"sarcina": sarcina, "sedinta": "", "raspuns": "", "pagini": [], "observatii": "", **alte}


SEDINTA = formular({"tip": "comitet", "data": "2027-01-12", "ora": "19:00", "locatie": "Sala de la parter", "fizic": True,
                    "online": False, "link_online": "", "descriere": ""},
                   [{"titlu": "Liftul", "descriere": "", "tip": "informare"},
                    {"titlu": "Deszăpezirea", "descriere": "", "tip": "vot"}])


class BazaSarcini(Baza):
    def setUp(self):
        super().setUp()
        self.porneste()

    def cere(self, cale="/asistent/", **date):
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(cale, date)
        return r, Ciorna.objects.order_by("-pk").first()

    def raspunde(self, *raspunsuri, eroare=""):
        """Run the background command; the provider gives these answers in order."""
        with mock.patch("asistent.servicii.Anthropic") as f:
            f.return_value.citeste.side_effect = [(x, Folosire(1000, 500, 1), eroare) for x in raspunsuri]
            call_command("asistent_lucreaza")
        return f.return_value.citeste.call_args_list

    def pregatita(self, sarcina, raspuns, sedinta=None, text="cerere"):
        c = Ciorna(sarcina=sarcina, stare="gata", text=text, sedinta=sedinta, creata_de=self.u_pres)
        c.date = SARCINI[sarcina].curata(raspuns, c)
        c.save()
        return c

    def trimite(self, c, actiune="salveaza", fara=(), **schimbari):
        """Post the review page's own fields, as the browser would."""
        date = {}

        class P(HTMLParser):
            select = zona = None

            def handle_starttag(self, tag, attrs):
                a = dict(attrs)
                if tag == "input" and a.get("type") != "file" and "name" in a:
                    if a.get("type") != "checkbox" or "checked" in a:
                        date[a["name"]] = a.get("value", "on" if a.get("type") == "checkbox" else "")
                elif tag == "textarea":
                    self.zona = a["name"]
                    date[self.zona] = ""
                elif tag == "select":
                    self.select = a["name"]
                elif tag == "option" and self.select and ("selected" in a or self.select not in date):
                    date[self.select] = a.get("value", "")

            def handle_data(self, data):
                if self.zona:
                    date[self.zona] += data

            def handle_endtag(self, tag):
                if tag in ("select", "textarea"):
                    self.select = self.zona = None

        cale = f"/asistent/ciorne/{c.cod}/"
        P().feed(self.client.get(cale).content.decode())
        date = {k: v for k, v in date.items() if k not in fara}
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(cale, {**date, **schimbari, "actiune": actiune})

    def sedinta_incheiata(self, tip="comitet", puncte=(("Contractul de curățenie", "vot"), ("Diverse", "informare"))):
        s = Sedinta.objects.create(tip=tip, data_ora=timezone.now() - timedelta(days=2), stare="incheiata")
        for i, (titlu, t) in enumerate(puncte, 1):
            PunctOrdineZi.objects.create(sedinta=s, ordine=i, titlu=titlu, tip=t)
        pv = ProcesVerbal.objects.create(sedinta=s, continut=genereaza_continut_pv(s))
        Hotarare.objects.create(proces_verbal=pv, punct=s.puncte.first(), tip="decizie_comitet", text="Privind: Contractul. …")
        return s


class CerereTests(BazaSarcini):
    def test_cererea_libera_ajunge_la_sarcina_potrivita(self):
        r, c = self.cere(text="Ședință de comitet marți, 12 ianuarie, la 19:00, despre lift")
        self.assertRedirects(r, f"/asistent/ciorne/{c.cod}/")
        self.assertEqual(c.sarcina, "")
        apeluri = self.raspunde(dirijat("sedinta", observatii="Afișul se cere separat."), SEDINTA)
        self.assertEqual(len(apeluri), 2)
        self.assertIn("12 ianuarie", apeluri[1].args[1])
        c.refresh_from_db()
        self.assertEqual((c.sarcina, c.stare), ("sedinta", "gata"))
        self.assertIn("Afișul se cere separat.", c.date["observatii"])
        self.assertEqual(Consum.objects.filter(rezervat=False).count(), 2)
        self.assertFalse(Sedinta.objects.exists())
        self.assertNotIn("12 ianuarie", Eveniment.objects.filter(actiune="asistent_ciorna").first().descriere)

    def test_intrebarea_primeste_raspuns_cu_linkuri(self):
        _, c = self.cere(text="Cum trimit convocarea?")
        self.raspunde(dirijat(RASPUNS, raspuns="Din pagina ședinței. <b>x</b>", pagini=["sedinte", "acorduri", "inexistenta"]))
        r = self.client.get(f"/asistent/ciorne/{c.cod}/")
        self.assertContains(r, 'btn-primary" href="/sedinte/"')
        self.assertContains(r, "&lt;b&gt;x&lt;/b&gt;")
        self.assertEqual(Ciorna.objects.get().date["pagini"], ["sedinte", "acorduri"])
        self.assertContains(self.client.get("/asistent/"), "Răspuns")

    def test_paginile_din_raspunsuri_exista(self):
        for url, _eticheta in dirijare.linkuri(dirijare.PAGINI):
            self.assertIn(self.client.get(url).status_code, (200, 302), url)
        self.assertIn("- sedinta:", dirijare.instructiuni())

    def test_cererea_goala_si_poza_fara_text(self):
        r = self.client.post("/asistent/", {"text": "  "})
        self.assertContains(r, "Scrie ce ai nevoie sau adaugă o poză.")
        self.assertFalse(Ciorna.objects.exists())
        self.cere(text="", poze=[SimpleUploadedFile("x.jpg", poza_jpeg())])
        apeluri = self.raspunde(dirijat("corespondenta"), formular({"obiect": "Curățarea fațadei"}))
        self.assertEqual([len(a.args[2]) for a in apeluri], [1, 1])

    def test_reluarea_nu_mai_cauta_sarcina(self):
        _, c = self.cere(text="Anunț despre apă")
        self.raspunde(dirijat("document"), {"found": False})
        c.refresh_from_db()
        self.assertEqual((c.stare, c.eroare, c.sarcina), ("esuata", "nimic", "document"))
        self.client.post(f"/asistent/ciorne/{c.cod}/reincearca/")
        self.assertEqual(len(self.raspunde(formular({"titlu": "Apa", "text": "Se oprește apa."}))), 1)
        c.refresh_from_db()
        self.assertEqual(c.stare, "gata")

    def test_doar_presedintele(self):
        c = self.pregatita("sedinta", SEDINTA)
        for u in (self.u_prop, self.u_cenz):
            self.client.force_login(u)
            for cale in ("/asistent/nou/sedinta/", f"/asistent/ciorne/{c.cod}/"):
                self.assertEqual(self.client.post(cale, {"text": "x", "actiune": "salveaza"}).status_code, 403)
            self.assertNotContains(self.client.get("/sedinte/"), "Cu asistentul")
        self.client.force_login(self.u_pres)
        for cale, cod in (("/sedinte/", "sedinta"), ("/documente/", "document"), ("/consultari/", "consultare"),
                          ("/registre/?r=teh", "eveniment"), ("/registre/?r=cor", "corespondenta")):
            self.assertContains(self.client.get(cale), f"/asistent/nou/{cod}/")
        self.assertEqual(self.client.get("/asistent/nou/altceva/").status_code, 404)

    def test_schemele_cer_toate_campurile(self):
        """The provider accepts only closed objects with every property required."""
        s = self.sedinta_incheiata()

        def verifica(x):
            if isinstance(x, dict):
                if x.get("type") == "object":
                    self.assertFalse(x["additionalProperties"])
                    self.assertEqual(sorted(x["required"]), sorted(x["properties"]))
                for v in x.values():
                    verifica(v)

        verifica(dirijare.schema())
        for sarcina in SARCINI.values():
            verifica(sarcina.schema(Ciorna(sedinta=s)))


class FormulareTests(BazaSarcini):
    def test_sedinta_se_salveaza_doar_ca_ciorna(self):
        c = self.pregatita("sedinta", SEDINTA)
        r = self.trimite(c, fara=("r0-inclus",), **{"r1-titlu": "Deszăpezirea aleii"})
        s = Sedinta.objects.get()
        self.assertRedirects(r, f"/sedinte/{s.pk}/")
        self.assertEqual((s.stare, s.tip, s.locatie, s.creata_de), ("ciorna", "comitet", "Sala de la parter", self.u_pres))
        self.assertEqual(f"{timezone.localtime(s.data_ora):%Y-%m-%d %H:%M}", "2027-01-12 19:00")
        self.assertEqual([(p.titlu, p.tip, p.ordine) for p in s.puncte.all()], [("Deszăpezirea aleii", "vot", 1)])
        self.assertFalse(Ciorna.objects.exists())
        self.assertRedirects(self.trimite(c), "/asistent/")  # a second click

    def test_o_cerere_scurta_ajunge(self):
        """"Sedinta de comitet, 12 ianuarie ora 19:00": no place, no agenda, no photo."""
        gol = {"tip": "comitet", "data": "2027-01-12", "ora": "19:00", "locatie": "", "fizic": True, "online": False,
               "link_online": "", "descriere": ""}
        for found in (True, False):
            _, c = self.cere("/asistent/nou/sedinta/", text="Sedinta de comitet, 12 ianuarie ora 19:00")
            self.raspunde(formular(gol, found=found))
            r = self.client.get(f"/asistent/ciorne/{c.cod}/")
            self.assertContains(r, "Nu era scris, completează tu:")
            self.assertContains(r, "Adaugi punctele pe pagina ședinței")
            self.assertEqual(self.trimite(c).status_code, 302)
            s = Sedinta.objects.get()
            self.assertEqual((s.stare, s.tip, s.locatie, s.puncte.count()), ("ciorna", "comitet", "", 0))
            s.delete()

    def test_mesajul_cand_nu_e_destul(self):
        nimic = formular({"tip": ""}, found=False)
        _, c = self.cere("/asistent/nou/sedinta/", text="ceva")
        self.raspunde(nimic)
        r = self.client.get(f"/asistent/ciorne/{c.cod}/")
        self.assertContains(r, "Nu am înțeles din text")
        self.assertNotContains(r, "poze")
        self.assertNotContains(r, "poză")
        self.assertContains(r, "despre lift și deszăpezire")
        self.assertContains(self.client.get(f"/asistent/nou/sedinta/?din={c.cod}"), ">ceva</textarea>")
        self.assertEqual(self.client.get("/asistent/nou/sedinta/?din=x").status_code, 200)
        _, c = self.cere("/asistent/nou/sedinta/", text="", poze=[SimpleUploadedFile("x.jpg", poza_jpeg())])
        self.raspunde(formular({"data": "2027-01-12"}, found=False))
        self.assertContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), "Nu am găsit în poze")

    def test_ce_lipseste_se_cere_nu_se_ghiceste(self):
        c = self.pregatita("sedinta", formular({**SEDINTA["campuri"], "ora": "", "data": "marți"}, SEDINTA["randuri"]))
        r = self.client.get(f"/asistent/ciorne/{c.cod}/")
        self.assertContains(r, "Nu era scris, completează tu:")
        self.assertNotContains(r, 'value="19:00"')
        self.assertEqual(self.trimite(c).status_code, 200)
        self.assertFalse(Sedinta.objects.exists())
        self.trimite(c, actiune="pastreaza", ora="18:30")
        self.assertEqual(Ciorna.objects.get().date["lipsa"], ["data"])
        self.assertContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), 'value="18:30"')
        self.assertRedirects(self.trimite(c, data="2027-01-12"), f"/sedinte/{Sedinta.objects.get().pk}/")

    def test_document_consultare(self):
        c = self.pregatita("document", formular({"titlu": "Apa caldă", "categorie": "anunt", "emitent": "x",
                                                 "destinatari": "proprietari", "descriere": "", "text": "Joi.\n\n9-13."}))
        self.trimite(c)
        d = Document.objects.get()
        self.assertEqual((d.stare, d.categorie, d.versiune_curenta().text.replace("\r", "")), ("ciorna", "anunt", "Joi.\n\n9-13."))
        c = self.pregatita("consultare", formular({"titlu": "Camere?", "destinatari": "proprietari", "anonima": True}, [
            {"text": "Sunteți de acord?", "tip": "unic", "variante": ["Da", "Nu"], "obligatorie": True}]))
        self.trimite(c)
        x = Consultare.objects.get()
        self.assertEqual((x.stare, x.anonima), ("ciorna", True))
        self.assertEqual([o.text for o in x.intrebari.get().optiuni.all()], ["Da", "Nu"])

    def test_registre_cu_poza_atasata(self):
        azi = timezone.localdate().isoformat()
        c = self.pregatita("corespondenta", formular({"directie": "intrare", "data": azi, "corespondent": "Primăria",
                                                      "obiect": "Fațada"}))
        c.poze.create(pregatita=True).fisier.save("p.jpg", ContentFile(poza_jpeg(exif=False)))
        self.trimite(c)
        x = Corespondenta.objects.get()
        self.assertEqual((x.numar, x.corespondent), (1, "Primăria"))
        self.assertTrue(x.fisier)
        self.assertEqual(len(self.fisiere()), 1)  # the draft's own copy is gone
        scara = Scara.objects.create(denumire="Z")
        ap = Apartament.objects.create(scara=scara, numar="77")
        c = self.pregatita("eveniment", formular({"data": azi, "categorie": "interventie", "titlu": "Țeavă spartă",
                                                  "apartament": "77", "scara": "z", "stare": "inregistrat"}))
        self.trimite(c)
        self.assertEqual(EvenimentTehnic.objects.get().apartament, ap)
        self.assertEqual(Operatie.objects.count(), 3)
        self.assertFalse(verifica()[1])


class ProcesVerbalTests(BazaSarcini):
    RASPUNS = {"found": True, "observatii": "", "puncte": [
        {"punct": 1, "discutii": "Două oferte, una de [2.100?] lei.", "decizie": "Se aprobă oferta A.", "vot": "4 pentru",
         "neclar": [{"camp": "discutii", "citit": "2.100", "variante": ["2.700"]},
                    {"camp": "vot", "citit": "nu e acolo", "variante": []}]},
        {"punct": 1, "discutii": "S-a cerut și termen.", "decizie": "Contractul începe la 1 februarie.", "vot": "", "neclar": []},
        {"punct": 9, "discutii": "S-a vorbit despre parcare.", "decizie": "", "vot": "", "neclar": []}]}

    def test_intra_in_proiect_dupa_verificare(self):
        s = self.sedinta_incheiata()
        c = self.pregatita("pv", self.RASPUNS, s)
        self.assertEqual([r["punct"] for r in c.randuri], [s.puncte.all()[0].pk] * 2 + [s.puncte.all()[1].pk, None])
        self.assertEqual(len(c.randuri[0]["neclar"]), 1)
        self.assertEqual(SARCINI["pv"].de_verificat(c), 2)  # an unclear amount and a missing vote
        r = self.trimite(c)
        self.assertContains(r, "Lipsește votul.")
        self.assertEqual(Hotarare.objects.count(), 1)
        r = self.trimite(c, **{"r1-vot": "4 pentru", "r0-discutii": "Două oferte, una de 2.700 lei."})
        self.assertRedirects(r, f"/sedinte/{s.pk}/?tab=pv")
        pv = ProcesVerbal.objects.get()
        self.assertFalse(pv.publicat)
        for text in ("una de 2.700 lei", "Alte discuții\nS-a vorbit despre parcare.", "2. Prezența și cvorumul"):
            self.assertIn(text, pv.continut)
        self.assertEqual([(h.text, h.rezultat_vot, h.numar) for h in pv.hotarari.order_by("pk")], [
            ("Se aprobă oferta A.", "4 pentru", None), ("Contractul începe la 1 februarie.", "4 pentru", None)])

    def test_textul_modificat_de_mana_nu_se_pierde_fara_acord(self):
        s = self.sedinta_incheiata()
        ProcesVerbal.objects.update(continut="Scris de secretar.")
        c = self.pregatita("pv", self.RASPUNS, s)
        r = self.trimite(c, **{"r1-vot": "4 pentru"})
        self.assertContains(r, "modificat de mână. Bifează")
        self.assertEqual(ProcesVerbal.objects.get().continut, "Scris de secretar.")
        self.trimite(c, inlocuieste="on")
        self.assertIn("Două oferte", ProcesVerbal.objects.get().continut)

    def test_votul_din_aplicatie_ramane(self):
        s = self.sedinta_incheiata()
        with mock.patch("asistent.sarcini.pv.vot_inchis") as v:
            v.side_effect = lambda pt: VotPunct(punct=pt, adoptat=True, rezultat={"text": "5 pentru, 0 împotrivă"}) if pt.ordine == 1 else None
            c = self.pregatita("decizie", self.RASPUNS, s)
            self.trimite(c, **{"r0-vot": "100 pentru"})
        h = Hotarare.objects.order_by("pk").first()
        self.assertEqual((h.text, h.rezultat_vot), ("Se aprobă oferta A.", "5 pentru, 0 împotrivă"))
        Hotarare.objects.update(text="Privind: …", rezultat_vot="")
        with mock.patch("asistent.sarcini.pv.vot_inchis") as v:
            v.side_effect = lambda pt: VotPunct(punct=pt, adoptat=False, rezultat={"text": "1 pentru"}) if pt.ordine == 1 else None
            c = self.pregatita("decizie", self.RASPUNS, s)
            self.assertContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), "nu a trecut")
            self.trimite(c)
        self.assertFalse(Hotarare.objects.exclude(text="Privind: …").exists())

    def test_decizia_nu_atinge_textul(self):
        s = self.sedinta_incheiata()
        inainte = ProcesVerbal.objects.get().continut
        c = self.pregatita("decizie", self.RASPUNS, s)
        self.trimite(c, fara=("r1-inclus",))
        self.assertEqual(ProcesVerbal.objects.get().continut, inainte)
        self.assertEqual(Hotarare.objects.get().text, "Se aprobă oferta A.")

    def test_fara_sedinta_incheiata_nu_exista_decizie(self):
        self.assertContains(self.client.get("/asistent/nou/decizie/"), "Nu ai nicio ședință încheiată")
        _, c = self.cere(text="Decizie: se aprobă")
        self.assertEqual(len(self.raspunde(dirijat("decizie"))), 1)
        c.refresh_from_db()
        self.assertEqual(c.eroare, "fara_sedinta")

    def test_cu_mai_multe_sedinte_o_alege_presedintele(self):
        s1, _s2 = self.sedinta_incheiata(), self.sedinta_incheiata()
        _, c = self.cere(text="Procesul-verbal")
        self.raspunde(dirijat("pv"))
        self.assertContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), "La care ședință?")
        self.client.post(f"/asistent/ciorne/{c.cod}/reincearca/", {"sedinta": s1.pk})
        self.raspunde(self.RASPUNS)
        c.refresh_from_db()
        self.assertEqual((c.stare, c.sedinta), ("gata", s1))

    def test_publicat_intre_timp(self):
        s = self.sedinta_incheiata()
        c = self.pregatita("pv", self.RASPUNS, s)
        ProcesVerbal.objects.update(stare="publicat")
        r = self.client.post(f"/asistent/ciorne/{c.cod}/", {"actiune": "salveaza"})
        self.assertContains(r, "Poate a fost publicat între timp.")

    def test_prezenta_nu_pleaca_la_furnizor(self):
        s = self.sedinta_incheiata()
        s.participanti.create(persoana=self.prop, prezenta="fizic")
        cerere = SARCINI["pv"].cerere(Ciorna(sedinta=s, text="notițe"))
        self.assertIn("1. Contractul de curățenie", cerere)
        self.assertNotIn(self.prop.nume, cerere)


class DateTests(BazaSarcini):
    def setUp(self):
        super().setUp()
        sc = Scara.objects.create(denumire="Q")
        self.ap = Apartament.objects.create(scara=sc, numar="12", suprafata_utila="50.10")
        self.elena = Persoana.objects.create(prenume="Elena", nume="Marin", telefon="0722000001")
        Proprietate.objects.create(persoana=self.elena, apartament=self.ap, data_inceput="2020-01-01")

    def schimbari(self, *randuri):
        return self.pregatita("date", {"found": True, "observatii": "", "schimbari": [
            {"scara": "Q", "apartament": "12", "persoana": "", "variante": [], **r} for r in randuri]})

    def test_vechi_nou_si_doar_ce_e_bifat(self):
        c = self.schimbari({"persoana": "Marin", "camp": "telefon", "valoare": "0722 000 112"},
                           {"camp": "suprafata", "valoare": "52,30"}, {"camp": "etaj", "valoare": "3"})
        r = self.client.get(f"/asistent/ciorne/{c.cod}/")
        self.assertContains(r, "50,10")
        self.trimite(c, fara=("r2-inclus",))
        self.ap.refresh_from_db()
        self.elena.refresh_from_db()
        self.assertEqual((str(self.ap.suprafata_utila), self.ap.etaj, self.elena.telefon), ("52.30", "", "0722000112"))
        jurnal = " ".join(Eveniment.objects.values_list("descriere", flat=True))
        self.assertIn("„50,10” → „52,30”", jurnal)
        self.assertIn("Contact sms schimbat", jurnal)

    def test_in_engleza_zecimalele_raman_corecte(self):
        c = self.schimbari({"camp": "cota_parte", "valoare": "1,5625"})
        with translation.override("en"):
            v = SARCINI["date"].analizeaza(c)[0]
            self.assertEqual((v["eroare"], v["de_salvat"]), ("", True))
            form = next(SARCINI["date"]._formulare([v]))[0]
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual(str(form.cleaned_data["cota_parte"]), "1.5625")

    def test_contactul_unui_cont_nu_se_schimba(self):
        self.elena.utilizator = get_user_model().objects.create_user("elena", telefon="0722000001")
        self.elena.save()
        c = self.schimbari({"persoana": "Elena Marin", "camp": "telefon", "valoare": "0722000112"})
        self.assertContains(self.client.get(f"/asistent/ciorne/{c.cod}/"), "Persoana are cont")
        r = self.trimite(c, **{"r0-inclus": "on"})
        self.assertContains(r, "Nu ai bifat nimic de salvat.")
        self.elena.refresh_from_db()
        self.assertEqual(self.elena.telefon, "0722000001")

    def test_mai_multe_potriviri_erori_si_neclar(self):
        ion = Persoana.objects.create(prenume="Ion", nume="Marin", telefon="0722000002")
        Proprietate.objects.create(persoana=ion, apartament=self.ap, data_inceput="2020-01-01", tip="coproprietar")
        c = self.schimbari({"persoana": "Marin", "camp": "email", "valoare": "m@exemplu.ro"})
        r = self.trimite(c)
        self.assertContains(r, "Alege din listă")
        self.trimite(c, **{"r0-tinta": f"p{ion.pk}"})
        ion.refresh_from_db()
        self.assertEqual(ion.email, "m@exemplu.ro")
        c = self.schimbari({"persoana": "Ion", "camp": "telefon", "valoare": "0722000001"},
                           {"apartament": "999", "camp": "etaj", "valoare": "2"},
                           {"camp": "camere", "valoare": "3", "variante": ["3", "8"]})
        v = SARCINI["date"].analizeaza(c)
        self.assertIn("folosit de altă persoană", v[0]["eroare"])
        self.assertIn("Nu găsesc apartamentul", v[1]["eroare"])
        self.assertFalse(v[2]["r"]["inclus"])
        self.assertContains(self.trimite(c), "Nu am salvat nimic")


@override_settings(ASOCIO_DEMO=True)
class DemoTests(BazaSarcini):
    def test_exemplele_se_verifica_si_se_salveaza(self):
        self.sedinta_incheiata(puncte=(("Documentele", "informare"), ("Contractul", "vot")))
        p = Persoana.objects.create(prenume="Dan", nume="Dobre", telefon="0722000009")
        Proprietate.objects.create(persoana=p, apartament=Apartament.objects.create(numar="90"), data_inceput="2020-01-01")
        for cod in EXEMPLE:
            with self.subTest(cod):
                self.assertContains(self.client.get(f"/asistent/nou/{cod}/"), "Încearcă exemplul")
                r = self.client.post(f"/asistent/nou/{cod}/")
                c = Ciorna.objects.order_by("-pk").first()
                self.assertRedirects(r, f"/asistent/ciorne/{c.cod}/")
                if cod != RASPUNS:
                    r = self.trimite(c, **({"r1-vot": "3 pentru"} if cod == "pv" else {}))
                    self.assertEqual(r.status_code, 302, r.content.decode()[-3000:] if r.status_code == 200 else "")
        self.popen.assert_not_called()

    def test_demo_nu_trimite_nimic(self):
        self.client.post("/asistent/", {"text": "ceva real"})
        self.assertFalse(Ciorna.objects.exists())
        self.assertEqual(ciorna_demo(self.u_pres).sarcina, "lista")

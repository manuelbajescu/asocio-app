"""The president edits their own details from the profile; the first president starts with only an email."""
from accounts.models import Invitatie, Mesaj, User

from .models import Apartament, Mandat, Persoana, Proprietate
from .tests import PAROLA, Baza, cont


class DateleMeleTests(Baza):
    def _post(self, **date):
        return self.client.post("/profil/date/", {"prenume": "Ana", "nume": "Popescu", "email": "ana@exemplu.ro",
                                                  "telefon": "", **date})

    def test_presedintele_isi_adauga_telefonul(self):
        self.client.force_login(self.u_pres)
        r = self.client.get("/profil/")
        self.assertContains(r, 'href="/profil/date/"')
        self.assertNotContains(r, "Cere președintelui")
        self.assertNotContains(r, "Datele de contact le actualizează președintele")
        self.assertRedirects(self._post(telefon="0722 333 444"), "/profil/")
        self.pres.refresh_from_db()
        self.u_pres.refresh_from_db()
        self.assertEqual(self.pres.telefon, self.u_pres.telefon)
        self.assertTrue(self.pres.telefon.endswith("722333444"))
        # Their own change: no quarantine and no notice, unlike a change made by someone else.
        self.assertIsNone(self.pres.contact_schimbat_la)
        self.assertFalse(Mesaj.objects.filter(scop="contact_schimbat").exists())
        self.assertEqual(self.client.get("/profil/acord/sms/").status_code, 200)

    def test_nu_ramane_fara_contact(self):
        self.client.force_login(self.u_pres)
        self.assertContains(self._post(email=""), "Păstrează cel puțin un e-mail sau un telefon")
        self.pres.refresh_from_db()
        self.assertEqual(self.pres.email, "ana@exemplu.ro")

    def test_din_evidenta_ajunge_la_datele_mele(self):
        self.client.force_login(self.u_pres)
        self.assertRedirects(self.client.get(f"/persoane/{self.pres.pk}/editeaza/"), "/profil/date/")

    def test_ceilalti_cer_presedintelui(self):
        for u in (self.u_prop, self.u_cenz):
            self.client.force_login(u)
            r = self.client.get("/profil/")
            self.assertNotContains(r, "/profil/date/")
            self.assertContains(r, "Datele de contact le actualizează președintele")
            self.assertEqual(self._post(telefon="0722333444").status_code, 403)


class PrimulPresedinteTests(Baza):
    """A new instance: the president is invited with only an email and the records are empty."""

    def setUp(self):
        super().setUp()
        Persoana.objects.all().delete()
        Apartament.objects.all().delete()
        User.objects.all().delete()
        self.inv, token = Invitatie.creeaza(email="nou@exemplu.ro", rol="presedinte", canal="email")
        self.url = f"/inrolare/{token}/"

    def test_activarea_cere_numele(self):
        parole = {"parola1": PAROLA, "parola2": PAROLA}
        self.assertContains(self.client.get(self.url), 'name="prenume"')
        self.assertEqual(self.client.post(self.url, parole).status_code, 200)
        self.assertFalse(User.objects.exists())
        self.assertRedirects(self.client.post(self.url, {**parole, "prenume": "Dan", "nume": "Marin"}), "/profil/")
        p = Persoana.objects.get()
        self.assertEqual((p.nume_complet, str(p.utilizator)), ("Dan Marin", "Dan Marin"))
        self.assertContains(self.client.get("/"), "Dan Marin")

    def test_activarea_nu_cere_numele_cunoscut(self):
        p = Persoana.objects.create(prenume="Ion", nume="Stan", email="ion@exemplu.ro")
        _, token = Invitatie.creeaza(persoana=p, email=p.email, canal="email")
        self.assertNotContains(self.client.get(f"/inrolare/{token}/"), 'name="prenume"')

    def _presedinte_fara_nume(self):
        p = Persoana.objects.create(email="nou@exemplu.ro")
        Mandat.objects.create(persoana=p, rol="presedinte")
        return p, cont(p)

    def test_contul_existent_fara_nume(self):
        p, u = self._presedinte_fara_nume()
        self.client.force_login(u)
        self.assertContains(self.client.get("/profil/"), "Completează-ți numele și telefonul")
        for url in ("/", "/roluri/", "/asociatie/"):
            self.assertContains(self.client.get(url), "nou@exemplu.ro</b>")
        r = self.client.get("/")
        self.assertContains(r, "Nu apari încă drept proprietar")
        self.assertNotContains(r, "Totul e la zi")
        self.client.post("/profil/date/", {"prenume": "Dan", "nume": "Marin", "email": p.email,
                                           "telefon": "0722333444"})
        self.assertNotContains(self.client.get("/profil/"), "Completează-ți numele")
        self.assertContains(self.client.get("/"), "Dan Marin</b>")

    def test_ceilalti_nu_vad_contactul_in_locul_numelui(self):
        self._presedinte_fara_nume()
        prop = Persoana.objects.create(prenume="Ion", nume="Stan", email="ion@exemplu.ro")
        Proprietate.objects.create(persoana=prop, apartament=Apartament.objects.create(numar="1"))
        self.client.force_login(cont(prop))
        for url in ("/", "/roluri/", "/asociatie/"):
            r = self.client.get(url)
            self.assertContains(r, "(fără nume)")
            self.assertNotContains(r, "nou@exemplu.ro")

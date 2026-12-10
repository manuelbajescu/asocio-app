import re
from datetime import timedelta

from django.core import mail
from django.test import override_settings
from django.utils import timezone

from accounts.models import Mesaj
from asociatie.models import Eveniment, Proprietate
from sedinte.tests import Baza as BazaSedinte, cont

from .models import Consultare, Notificare, OptiuneAleasa, Participant, Raspuns


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SMS_PROVIDER="console",
                   ASOCIO_BASE_URL="https://test.asocio.ro")
class Baza(BazaSedinte):
    def consultare(self, anonima=False, rezultate="la_inchidere", deschide=True, **kw):
        self.client.force_login(self.u_pres)
        date = {"titlu": "Schimbăm firma de curățenie?", "descriere": "Contractul expiră în martie.",
                "destinatari": "proprietari", "rezultate": rezultate}
        if anonima:
            date["anonima"] = "on"
        date.update(kw)
        r = self.client.post("/consultari/noua/", date)
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context.get("form").errors)
        c = Consultare.objects.latest("pk")
        r = self.client.post(f"/consultari/{c.pk}/intrebari/noua/",
                             {"text": "Sunteți mulțumit?", "tip": "unic", "obligatorie": "on",
                              "variante": "Da\nNu\nNu am o părere"})
        self.assertEqual(r.status_code, 302)
        self.client.post(f"/consultari/{c.pk}/intrebari/noua/",
                         {"text": "Ce ar trebui îmbunătățit?", "tip": "text", "variante": ""})
        if deschide:
            self.client.post(f"/consultari/{c.pk}/deschide/", {"trimite": "1"})
        c.refresh_from_db()
        self.client.logout()
        return c

    def raspunde(self, c, user, varianta="Da", text=""):
        self.client.force_login(user)
        q1, q2 = c.intrebari.all()
        o = q1.optiuni.get(text=varianta)
        return self.client.post(f"/consultari/{c.pk}/?vezi=raspuns", {f"q{q1.pk}": str(o.pk), f"q{q2.pk}": text})


class CreareTest(Baza):
    def test_ciorna_doar_pentru_conducere(self):
        c = self.consultare(deschide=False)
        self.assertEqual(c.stare, "ciorna")
        self.assertEqual(c.intrebari.count(), 2)
        self.assertEqual(list(c.intrebari.first().optiuni.values_list("text", flat=True)), ["Da", "Nu", "Nu am o părere"])
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get(f"/consultari/{c.pk}/").status_code, 403)
        self.assertEqual(self.client.get("/consultari/noua/").status_code, 403)
        self.assertNotContains(self.client.get("/consultari/"), c.titlu)
        self.client.force_login(self.u_cenz)  # the auditor sees, but doesn't manage
        self.assertEqual(self.client.get(f"/consultari/{c.pk}/").status_code, 200)
        self.assertEqual(self.client.post(f"/consultari/{c.pk}/deschide/").status_code, 403)

    def test_intrebare_cu_variante_cere_cel_putin_doua(self):
        c = self.consultare(deschide=False)
        self.client.force_login(self.u_pres)
        r = self.client.post(f"/consultari/{c.pk}/intrebari/noua/", {"text": "Da sau nu?", "tip": "unic",
                                                                     "variante": "Da"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.intrebari.count(), 2)

    def test_fara_intrebari_nu_se_deschide(self):
        self.client.force_login(self.u_pres)
        self.client.post("/consultari/noua/", {"titlu": "Test", "destinatari": "proprietari",
                                               "rezultate": "la_inchidere"})
        c = Consultare.objects.get()
        r = self.client.post(f"/consultari/{c.pk}/deschide/", {"trimite": "1"})
        self.assertContains(r, "Adaugă cel puțin o întrebare")
        c.refresh_from_db()
        self.assertEqual(c.stare, "ciorna")

    def test_anonima_nu_poate_arata_rezultatele_pe_parcurs(self):
        self.client.force_login(self.u_pres)
        r = self.client.post("/consultari/noua/", {"titlu": "Test", "destinatari": "proprietari", "anonima": "on",
                                                   "rezultate": "dupa_raspuns"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Consultare.objects.exists())

    def test_intrebarile_nu_se_schimba_dupa_deschidere(self):
        c = self.consultare()
        self.client.force_login(self.u_pres)
        q = c.intrebari.first()
        self.client.post(f"/consultari/{c.pk}/intrebari/{q.pk}/sterge/")
        self.assertEqual(c.intrebari.count(), 2)


class DeschidereTest(Baza):
    def test_deschidere_fixeaza_lista_si_trimite_doar_cu_acord(self):
        mail.outbox.clear()
        c = self.consultare()
        self.assertEqual(c.stare, "deschisa")
        self.assertEqual(c.participanti.count(), 5)  # all owners; not the external auditor
        self.assertFalse(c.participanti.filter(persoana=self.cenz).exists())
        self.assertEqual({(n.participant.persoana_id, n.canal) for n in Notificare.objects.all()},
                         {(self.prop.pk, "email"), (self.prop.pk, "sms")})
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("https://test.asocio.ro/p/", mail.outbox[0].body)
        self.assertIn("fără valoare juridică", mail.outbox[0].body)
        self.assertEqual(Mesaj.objects.filter(scop="consultare").count(), 2)
        self.assertTrue(Eveniment.objects.filter(actiune="consultare_deschisa").exists())

    def test_reamintire_doar_celor_care_nu_au_raspuns(self):
        c = self.consultare()
        Notificare.objects.update(trimis_la=timezone.now() - timedelta(days=1))
        self.client.force_login(self.u_pres)
        self.client.post(f"/consultari/{c.pk}/reamintire/")
        self.assertEqual(Mesaj.objects.filter(scop="reamintire_consultare").count(), 2)
        # within 12 hours: nothing more
        self.client.post(f"/consultari/{c.pk}/reamintire/")
        self.assertEqual(Mesaj.objects.filter(scop="reamintire_consultare").count(), 2)
        Notificare.objects.update(trimis_la=timezone.now() - timedelta(days=1))
        self.raspunde(c, self.u_prop)
        self.client.force_login(self.u_pres)
        self.client.post(f"/consultari/{c.pk}/reamintire/")
        self.assertEqual(Mesaj.objects.filter(scop="reamintire_consultare").count(), 2)


class RaspunsTest(Baza):
    def test_raspuns_nominal_se_poate_schimba_pana_la_inchidere(self):
        c = self.consultare(rezultate="dupa_raspuns")
        r = self.raspunde(c, self.u_prop, "Nu", "Curățenie mai des pe scara B.")
        self.assertEqual(r.status_code, 302)
        p = Participant.objects.get(consultare=c, persoana=self.prop)
        self.assertIsNotNone(p.raspuns_la)
        self.assertEqual(Raspuns.objects.filter(participant=p).count(), 2)
        pagina = self.client.get(f"/consultari/{c.pk}/")
        self.assertContains(pagina, "Mulțumim, ai răspuns")
        self.assertContains(pagina, "Rezultate până acum")  # results visible after answering
        self.raspunde(c, self.u_prop, "Da")
        p.refresh_from_db()
        self.assertIsNotNone(p.modificat_la)
        self.assertEqual(list(Raspuns.objects.filter(participant=p, intrebare__tip="unic")
                              .values_list("optiuni__text", flat=True)), ["Da"])
        # The board sees the name next to the answer; the log doesn't say what was answered.
        self.client.force_login(self.u_pres)
        self.assertContains(self.client.get(f"/consultari/{c.pk}/"), "Ion Stan")
        jurnal = Eveniment.objects.filter(actiune="consultare_raspuns").values_list("descriere", flat=True)
        self.assertTrue(all("Da" not in d and "Nu" not in d for d in jurnal))
        # After closing: no more changes.
        self.client.post(f"/consultari/{c.pk}/inchide/")
        self.raspunde(c, self.u_prop, "Nu")
        self.assertEqual(list(Raspuns.objects.filter(participant=p, intrebare__tip="unic")
                              .values_list("optiuni__text", flat=True)), ["Da"])

    def test_raspuns_anonim_fara_legatura_cu_persoana_si_definitiv(self):
        c = self.consultare(anonima=True)
        self.raspunde(c, self.u_prop, "Nu", "Text secret")
        p = Participant.objects.get(consultare=c, persoana=self.prop)
        self.assertIsNotNone(p.raspuns_la)
        self.assertFalse(Raspuns.objects.filter(participant__isnull=False).exists())
        self.assertEqual(Raspuns.objects.filter(intrebare__consultare=c).count(), 2)
        self.assertEqual(OptiuneAleasa.objects.count(), 1)
        # cannot answer again
        self.raspunde(c, self.u_prop, "Da")
        self.assertEqual(Raspuns.objects.filter(intrebare__consultare=c).count(), 2)
        # while open, nobody sees the results, not even the board
        self.client.force_login(self.u_pres)
        pagina = self.client.get(f"/consultari/{c.pk}/")
        self.assertNotContains(pagina, "Text secret")
        self.assertContains(pagina, "rezultatele apar după închidere")
        self.client.post(f"/consultari/{c.pk}/inchide/")
        pagina = self.client.get(f"/consultari/{c.pk}/")
        self.assertContains(pagina, "Text secret")
        self.assertNotContains(pagina, "Cine a ales")
        csv = self.client.get(f"/consultari/{c.pk}/rezultate.csv").content.decode()
        self.assertNotIn("Ion Stan", csv)

    def test_link_personal_fara_autentificare(self):
        c = self.consultare()
        corp = mail.outbox[-1].body
        token = re.search(r"/p/([\w-]+)/", corp).group(1)
        self.client.logout()
        r = self.client.get(f"/p/{token}/")
        self.assertContains(r, c.titlu)
        q1, q2 = c.intrebari.all()
        r = self.client.post(f"/p/{token}/", {f"q{q1.pk}": str(q1.optiuni.first().pk), f"q{q2.pk}": ""})
        self.assertEqual(r.status_code, 302)
        p = Participant.objects.get(consultare=c, persoana=self.prop)
        self.assertTrue(p.prin_link)
        self.assertIsNotNone(Notificare.objects.filter(participant=p, deschis_la__isnull=False).first())
        self.assertEqual(self.client.get("/p/necunoscut/").status_code, 404)

    def test_raspuns_obligatoriu(self):
        c = self.consultare()
        self.client.force_login(self.u_prop)
        q1, q2 = c.intrebari.all()
        r = self.client.post(f"/consultari/{c.pk}/", {f"q{q2.pk}": "doar text"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Raspuns.objects.exists())

    def test_proprietar_nou_poate_raspunde_dupa_deschidere(self):
        c = self.consultare()
        from asociatie.models import Persoana
        nou = Persoana.objects.create(prenume="Radu", nume="Nou", email="radu@exemplu.ro")
        Proprietate.objects.create(persoana=nou, apartament=self.ap[3], tip="coproprietar")
        u = cont(nou)
        self.raspunde(c, u, "Da")
        self.assertTrue(Participant.objects.filter(consultare=c, persoana=nou, raspuns_la__isnull=False).exists())

    def test_termen_expirat_inchide_consultarea(self):
        c = self.consultare()
        Consultare.objects.filter(pk=c.pk).update(termen=timezone.now() - timedelta(minutes=1))
        r = self.raspunde(c, self.u_prop)
        self.assertFalse(Raspuns.objects.exists())
        c.refresh_from_db()
        self.assertEqual(c.stare, "inchisa")
        self.assertEqual(r.status_code, 302)

    def test_conducere_doar_pentru_conducere(self):
        c = self.consultare(destinatari="conducere")
        self.assertEqual(set(c.participanti.values_list("persoana_id", flat=True)), {self.pres.pk, self.cenz.pk})
        self.client.force_login(self.u_prop)
        self.assertEqual(self.client.get(f"/consultari/{c.pk}/").status_code, 403)
        self.assertNotContains(self.client.get("/consultari/"), c.titlu)


class TablouTest(Baza):
    def test_tablou_arata_consultarea_deschisa(self):
        c = self.consultare()
        self.client.force_login(self.u_prop)
        r = self.client.get("/")
        self.assertContains(r, "Consultări deschise")
        self.assertContains(r, c.titlu)
        self.client.force_login(self.u_pres)
        self.assertContains(self.client.get("/"), "Consultări deschise")

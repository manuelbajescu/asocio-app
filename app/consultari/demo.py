"""Fictional consultations of the demo instance (called from `reset_demo`, after documents).

- open, named: "Which evening suits you for the general meeting?" (multiple choice, results visible
  after answering), about half answered;
- open, anonymous: "Do we change the cleaning company?" (single choice + optional free text,
  results after closing);
- closed, named: "Do we install video cameras at the entrances?" with final results;
- a draft the president can finish and open.
The proprietar@ account (apt. 14) hasn't answered the open ones, so visitors can try the form.
Everything is made up; "sent" messages are only log rows with the "simulated" status.
"""
from datetime import timedelta
from types import SimpleNamespace

from django.conf import settings
from django.utils import timezone

from accounts.notify import simulat
from asociatie.models import Asociatie, Eveniment

from . import servicii
from .models import Consultare, Intrebare, Notificare, Optiune, Participant


class DemoConsultari:
    def __init__(self, d, presedinte_user, demo):
        self.d, self.demo = d, demo
        self.req = SimpleNamespace(user=presedinte_user, META={"REMOTE_ADDR": "10.0.0.7"})

    def _consultare(self, titlu, intrebari, zile, **kw):
        c = Consultare.objects.create(titlu=titlu, creat_de=self.req.user,
                                      creat_la=timezone.now() - timedelta(days=zile + 1), **kw)
        for n, (text, tip, variante, obligatorie) in enumerate(intrebari, 1):
            i = Intrebare.objects.create(consultare=c, ordine=n, text=text, tip=tip, obligatorie=obligatorie)
            Optiune.objects.bulk_create([Optiune(intrebare=i, ordine=k, text=t) for k, t in enumerate(variante, 1)])
        return c

    def _deschide(self, c, zile):
        moment = timezone.now() - timedelta(days=zile, hours=self.d.intre(0, 3))
        marcaj = Eveniment.objects.order_by("-pk").values_list("pk", flat=True).first() or 0
        servicii.deschide(self.req, c, trimite_electronic=False)
        Consultare.objects.filter(pk=c.pk).update(deschisa_la=moment)
        Eveniment.objects.filter(pk__gt=marcaj).update(cand=moment)
        c.refresh_from_db()
        self._notifica(c, moment)
        return moment

    def _notifica(self, c, moment):
        nume_asoc = Asociatie.curenta().denumire
        for p in c.participanti.select_related("persoana"):
            for canal in ("email", "sms"):
                acord = p.persoana.acord_activ(canal)
                if not acord or acord.acordat_la > moment:
                    continue
                n, token = Notificare.creeaza(participant=p, canal=canal, contact=acord.contact, acord=acord,
                                              trimis_la=moment)
                link = f"{settings.ASOCIO_BASE_URL.rstrip('/')}/p/{token}/"
                text = (servicii._text_email(c, p, link, nume_asoc, False) if canal == "email"
                        else servicii._text_sms(c, link, nume_asoc, False))
                n.mesaj = simulat(canal, acord.contact, text, moment, scop="consultare", persoana=p.persoana,
                                  subiect=f"Consultare: {c.titlu}" if canal == "email" else "")
                n.save(update_fields=["mesaj"])

    def _raspunsuri(self, c, moment, rata, alege, pana_la=None, exclusi=()):
        """Answers in time order, from the app (account) or from the personal link (consent, no account)."""
        pana_la = pana_la or timezone.now()
        intrebari = list(c.intrebari.prefetch_related("optiuni"))
        actiuni = []
        for p in c.participanti.select_related("persoana").prefetch_related("notificari"):
            if p.persoana in exclusi or not self.d.sansa(rata):
                continue
            are_link = bool(p.notificari.all())
            if not p.persoana.utilizator_id and not are_link:
                continue
            ore = max(1, int((pana_la - moment).total_seconds() // 3600) - 1)
            cand = moment + timedelta(hours=self.d.intre(1, ore), minutes=self.d.intre(0, 59))
            if not 8 <= timezone.localtime(cand).hour <= 21:  # people answer during the day
                cand = timezone.localtime(cand).replace(hour=self.d.intre(8, 21))
            actiuni.append((min(cand, pana_la - timedelta(minutes=5)), p, are_link and not p.persoana.utilizator_id))
        for cand, p, prin_link in sorted(actiuni, key=lambda x: x[0]):
            marcaj = Eveniment.objects.order_by("-pk").values_list("pk", flat=True).first() or 0
            req = SimpleNamespace(user=p.persoana.utilizator, META={"REMOTE_ADDR": f"192.0.2.{self.d.intre(2, 250)}"})
            if req.user is None:
                req.user = SimpleNamespace(is_authenticated=False)
            servicii.salveaza_raspuns(req, c, p, {i.pk: alege(i) for i in intrebari}, prin_link=prin_link)
            Participant.objects.filter(pk=p.pk).update(raspuns_la=cand, deschis_la=cand - timedelta(minutes=2))
            Eveniment.objects.filter(pk__gt=marcaj).update(cand=cand)

    def _alege(self, ponderi_pe_intrebare, texte=()):
        texte = list(texte)
        def alege(i):
            if i.tip == Intrebare.Tip.TEXT:
                return texte.pop(0) if texte and self.d.sansa(0.6) else ""
            optiuni = list(i.optiuni.all())
            ponderi = ponderi_pe_intrebare.get(i.ordine, [1] * len(optiuni))
            if i.tip == Intrebare.Tip.UNIC:
                lista = [o for o, w in zip(optiuni, ponderi) for _ in range(w)]
                return [self.d.alege(lista).pk]
            alese = [o.pk for o, w in zip(optiuni, ponderi) if self.d.sansa(w / 10)]
            return alese or [self.d.alege(optiuni).pk]
        return alege

    @staticmethod
    def _sfarsit_de_zi(zile):
        return timezone.localtime().replace(hour=23, minute=59, second=0, microsecond=0) + timedelta(days=zile)

    def creeaza(self):
        prop = self.demo["proprietar"]

        # 1. Closed, named, with final results.
        c = self._consultare(
            "Montăm camere video la intrările în bloc?",
            [("Sunteți de acord cu montarea camerelor video la intrări?", "unic",
              ["Da", "Nu", "Doar dacă imaginile le vede numai administratorul"], True),
             ("Unde le-ați vrea?", "multiplu", ["Intrarea scara A", "Intrarea scara B", "Parcare", "Lângă ghenele de gunoi"],
              False)],
            48, descriere="Mai mulți vecini au cerut camere după furtul bicicletelor din toamnă. Vrem să știm "
                          "dacă merită să cerem oferte înainte să punem subiectul pe ordinea de zi a adunării.",
            rezultate=Consultare.Rezultate.LA_INCHIDERE)
        m = self._deschide(c, 46)
        inchis = m + timedelta(days=10)
        self._raspunsuri(c, m, 0.72, self._alege({1: [6, 2, 3], 2: [8, 8, 5, 3]}), pana_la=inchis)
        Consultare.objects.filter(pk=c.pk).update(stare=Consultare.Stare.INCHISA, inchisa_la=inchis,
                                                  termen=inchis, inchisa_de=self.req.user)
        Eveniment.objects.create(utilizator=self.req.user, actiune="consultare_inchisa", cand=inchis,
                                 descriere=f"Consultare închisă: „{c.titlu}”, termenul a expirat")

        # 2. Open, named: which evening suits for the general meeting.
        c = self._consultare(
            "Ce seară vă convine pentru adunarea generală din ianuarie?",
            [("Alegeți toate variantele în care puteți participa", "multiplu",
              ["Marți, 13 ianuarie, ora 19:00", "Joi, 15 ianuarie, ora 19:00", "Sâmbătă, 17 ianuarie, ora 10:00",
               "Duminică, 18 ianuarie, ora 11:00"], True)],
            3, descriere="Alegem data cu cei mai mulți participanți, ca să avem cvorum din prima convocare.",
            rezultate=Consultare.Rezultate.DUPA_RASPUNS,
            termen=self._sfarsit_de_zi(6))
        m = self._deschide(c, 3)
        self._raspunsuri(c, m, 0.55, self._alege({1: [5, 7, 4, 3]}), exclusi=[prop])

        # 3. Open, anonymous: changing the cleaning company.
        c = self._consultare(
            "Schimbăm firma de curățenie?",
            [("Sunteți mulțumit de firma de curățenie actuală?", "unic",
              ["Da, o păstrăm", "Nu, să căutăm alta", "Nu am o părere"], True),
             ("Ce ar trebui să facă mai bine firma de curățenie?", "text", [], False)],
            1, descriere="Contractul actual expiră în martie. Înainte să cerem oferte, vrem să știm cum vedeți "
                         "curățenia de acum. Răspunsurile sunt anonime.",
            anonima=True, rezultate=Consultare.Rezultate.LA_INCHIDERE,
            termen=self._sfarsit_de_zi(12))
        m = self._deschide(c, 1)
        self._raspunsuri(c, m, 0.45, self._alege({1: [3, 6, 1]}, texte=[
            "Scara B se spală prea rar, mai ales iarna.",
            "Geamurile de pe casa scării nu au mai fost curățate de mult.",
            "Să curețe și liftul, nu doar holurile.",
            "Program fix, afișat la avizier.",
            "Sunt mulțumit, doar zona ghenei ar trebui dezinfectată mai des.",
        ]), exclusi=[prop])

        # 4. A draft.
        self._consultare(
            "Vreți un loc amenajat pentru biciclete la parter?",
            [("Ați folosi un suport de biciclete închis, la parter?", "unic", ["Da", "Nu", "Poate"], True)],
            0, descriere="Ne gândim la spațiul fostei uscătorii de la scara A.")
        return Consultare.objects.count()

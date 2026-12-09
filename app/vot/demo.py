"""Votul în instanța demo (apelat din `reset_demo`): o adunare generală extraordinară în desfășurare.

- punctul 1: vot închis, adoptat;
- punctul 2: vot deschis, cu voturi parțiale; contul proprietar@ (ap. 14) e prezent online și n-a votat,
  deci poate încerca votul cu cod (codul apare pe ecran, demo nu trimite nimic);
- punctul 3: vot încă nedeschis (președintele îl poate deschide).
Totul e inventat.
"""
from datetime import timedelta
from types import SimpleNamespace

from django.db.models import Max
from django.utils import timezone

from asociatie.models import Eveniment
from sedinte.demo import DemoSedinte
from sedinte.models import Sedinta
from verificare.models import Verificare
from verificare.servicii import _adauga_in_lant, jurnal_cod_demo

from . import numarare, servicii

UA_DEMO = "Mozilla/5.0 (Linux; Android 14) Mobile (demo)"


class DemoVot:
    def __init__(self, d, presedinte_user, demo, pdf):
        self.d, self.demo = d, demo
        self.ds = DemoSedinte(d, presedinte_user, demo, pdf)
        self.req = SimpleNamespace(user=presedinte_user, META={"REMOTE_ADDR": "10.0.0.7"})

    def _verificare(self, vp, participant, optiune, cand):
        p = participant.persoana
        h = servicii.hash_vot(vp, participant, optiune)
        canal = "sms" if p.telefon else "email"
        v, cod = Verificare.genereaza(persoana=p, utilizator=p.utilizator, scop="vot",
                                      obiect=f"vot:{vp.pk}:{participant.pk}",
                                      descriere=servicii.descriere_vot(vp, participant, optiune), hash_continut=h,
                                      canal=canal, contact=p.telefon if canal == "sms" else p.email)
        trimis = cand - timedelta(seconds=self.d.intre(20, 90))
        Verificare.objects.filter(pk=v.pk).update(creata_la=trimis)
        jurnal_cod_demo(v, cod, trimis)
        v.verificata_la, v.ip, v.user_agent, v.incercari = cand, f"10.0.1.{self.d.intre(2, 250)}", UA_DEMO, 1
        _adauga_in_lant(v)
        return v, h

    def _voteaza(self, vp, unitati, rata, ponderi, exceptii=()):
        """Voturi pentru o parte din unitățile prezente: din aplicație (cine are cont), altfel în sală."""
        for u in unitati:
            if not u["prezent"] or any(p.persoana in exceptii for p in u["participanti"]):
                continue
            if not self.d.sansa(rata):
                continue
            optiune = self.d.alege(ponderi)
            prezent = next(p for p in u["participanti"] if p.prezenta)
            cont_demo = prezent.persoana in self.demo.values()
            if prezent.persoana.utilizator_id and prezent.prezenta != "reprezentant" and (cont_demo or self.d.sansa(0.7)):
                v, h = self._verificare(vp, prezent, optiune, timezone.now())
                req = SimpleNamespace(user=prezent.persoana.utilizator, META={"REMOTE_ADDR": v.ip})
                servicii.voteaza(req, vp, prezent, optiune, v, h)
            else:
                servicii.consemneaza(self.req, vp, u["cheie"], optiune)

    def creeaza(self):
        acum = timezone.localtime()
        inceput = acum.replace(second=0, microsecond=0) - timedelta(minutes=50)
        s = self.ds._sedinta("ag_extraordinara", inceput.date(), inceput.hour, "Sala de la parter, scara A", [
            ("Înlocuirea ușilor de acces la scări", "Uși metalice noi cu interfon, pe ambele scări. Oferta e atașată.",
             "vot"),
            ("Contractul de mentenanță pentru lift", "Prelungire pe 2 ani, cu actualizarea prețului cu 6%. "
             "Contractul actual expiră la 31 ianuarie.", "vot"),
            ("Program de liniște extins în weekend", "Propunere: liniște între orele 14 și 16, sâmbăta și duminica.",
             "vot"),
        ], online=True)
        s.data_ora = inceput
        s.regula_cvorum = Sedinta.RegulaCvorum.AMBELE
        s.save()
        puncte = list(s.puncte_acceptate())
        self.ds._doc(s, "Oferta usi de acces", puncte[0])
        self.ds._doc(s, "Contract mentenanta lift - act aditional", puncte[1])
        self.ds._convoaca(s, 11)
        self.ds._raspunsuri(s, 0.6, 4)
        marcaj = Eveniment.objects.aggregate(m=Max("pk"))["m"] or 0
        s.stare, s.inceputa_la = Sedinta.Stare.IN_DESFASURARE, inceput
        s.save()
        demo_prezenta = {self.demo["presedinte"]: "fizic", self.demo["comitet"]: "fizic",
                         self.demo["proprietar"]: "online"}
        for p in s.participanti.select_related("persoana"):
            cum = demo_prezenta.get(p.persoana)
            if cum is None:
                if p.rsvp == "nu" or not (p.rsvp or self.d.sansa(0.35)):
                    continue
                cum = p.rsvp if p.rsvp in ("fizic", "online", "reprezentant") else "fizic"
                if cum == "reprezentant" and not p.reprezentant:
                    cum = "fizic"
            p.prezenta, p.prezenta_la = cum, inceput + timedelta(minutes=self.d.intre(-10, 15))
            p.prezenta_inregistrata_de = self.req.user
            p.save()
        Eveniment.objects.filter(pk__gt=marcaj).update(cand=inceput)

        unitati = numarare.unitati(s)
        # Punctul 1: votat de aproape toți, închis.
        vp1 = servicii.deschide(self.req, puncte[0])
        self._voteaza(vp1, unitati, 0.97, ["pentru"] * 8 + ["impotriva", "abtinere"])
        servicii.inchide(self.req, vp1)
        # Punctul 2: deschis, cam jumătate au votat; președintele și proprietar@ n-au votat încă.
        vp2 = servicii.deschide(self.req, puncte[1])
        self._voteaza(vp2, unitati, 0.55, ["pentru"] * 5 + ["impotriva"] * 2 + ["abtinere"],
                      exceptii=(self.demo["presedinte"], self.demo["proprietar"]))
        return 1

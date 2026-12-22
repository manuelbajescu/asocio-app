"""Dashboard data (the home page after login)."""
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.translation import gettext as _, ngettext

from probleme.models import Problema

from . import permisiuni
from .models import AcordComunicare, Apartament, Eveniment, Mandat, Persoana


def _ora(h):
    if 5 <= h < 12:
        return _("Bună dimineața")
    return _("Bună ziua") if 5 <= h < 18 else _("Bună seara")


def context_tablou(request):
    user = request.user
    p = permisiuni.persoana(user)
    ctx = {"salut": _ora(timezone.localtime().hour), "p": p}
    if p:
        ctx["proprietati"] = p.proprietati_active()
        ctx["acord_email"] = p.acord_activ("email")
        ctx["acord_sms"] = p.acord_activ("sms")
    ctx["conducere"] = Mandat.objects.filter(Mandat.Q_ACTIV).select_related("persoana").order_by("rol")
    ctx.update(_sedinte(user, p))
    ctx.update(_consultari(user, p))
    if not permisiuni.poate(user, "vede_apartamente"):
        return ctx

    persoane = list(Persoana.proprietari_actuali()
                    .select_related("utilizator").prefetch_related("invitatii"))
    stari = {}
    for x in persoane:
        cod = x.stare_inrolare[0]
        stari[cod] = stari.get(cod, 0) + 1
    activi = AcordComunicare.objects.filter(retras_la__isnull=True, persoana__in=persoane)
    cu_acord = activi.values("persoana").distinct().count()
    n_ap = Apartament.objects.count()
    fara_proprietar = Apartament.objects.annotate(
        n=Count("proprietati", filter=Q(proprietati__data_sfarsit__isnull=True))).filter(n=0).count()
    ctx.update({
        "n_ap": n_ap, "n_persoane": len(persoane), "stari": stari,
        "inrolati": stari.get("inrolat", 0),
        "n_email": activi.filter(canal="email").count(), "n_sms": activi.filter(canal="sms").count(),
        "cu_acord": cu_acord, "fara_acord": len(persoane) - cu_acord,
        "fara_proprietar": fara_proprietar,
        "procent_inrolati": round(100 * stari.get("inrolat", 0) / len(persoane)) if persoane else 0,
        "evenimente": Eveniment.objects.select_related("utilizator")[:6]
        if permisiuni.poate(user, "vede_jurnal") else [],
    })
    if permisiuni.poate(user, "vede_mesaje"):
        from .mesaje import luna_curenta, nume_luna, sumar_luna

        luna = luna_curenta()
        ctx["mesaje_luna"] = {**sumar_luna(luna), "nume": nume_luna(luna)}
    atentie = _primii_pasi(p, n_ap) if p and permisiuni.poate(user, "gestioneaza_proprietari") else []
    if permisiuni.poate(user, "rezolva_sesizari"):
        n = Problema.objects.filter(destinatie=Problema.Destinatie.BLOC, rezolvata_la__isnull=True).count()
        if n:
            atentie.append(("warn", ngettext("O sesizare nerezolvată", "{n} sesizări nerezolvate", n).format(n=n),
                            _("Trimise de proprietari din aplicație."), "probleme", ""))
    if fara_proprietar:
        atentie.append(("warn", ngettext("Un apartament fără proprietar în evidență",
                                         "{n} apartamente fără proprietar în evidență", fara_proprietar
                                         ).format(n=fara_proprietar),
                        _("Adaugă proprietarii sau importă-i dintr-un fișier CSV."), "apartamente",
                        "?stare=fara_proprietar"))
    if stari.get("fara_contact"):
        atentie.append(("warn", _("{fara_contact} proprietari fără e-mail sau telefon").format(fara_contact=stari["fara_contact"]),
                        _("Fără contact nu pot primi invitația de înrolare."), "apartamente", "?stare=fara_contact"))
    if stari.get("neinvitat"):
        atentie.append(("info", _("{neinvitat} proprietari încă neinvitați").format(neinvitat=stari["neinvitat"]),
                        _("Le poți trimite invitațiile tuturor dintr-un singur clic."), "apartamente", "?stare=neinvitat"))
    if stari.get("expirata"):
        atentie.append(("warn", _("{expirata} invitații expirate").format(expirata=stari["expirata"]),
                        _("Retrimite-le: linkul nou e valabil încă 14 zile."), "apartamente", "?stare=expirata"))
    if ctx["fara_acord"]:
        atentie.append(("info", _("{fara_acord} proprietari fără acord pentru comunicare electronică").format(fara_acord=ctx["fara_acord"]),
                        _("Ei vor fi convocați doar prin afiș la avizier și tabel nominal convocator."), "acorduri", ""))
    ctx["atentie"] = atentie
    return ctx



def _primii_pasi(p, n_ap):
    """What the president of a new instance still has to fill in, before the numbers mean anything."""
    pasi = []
    if not p.nume_complet:
        pasi.append(("warn", _("Completează-ți numele și telefonul"),
                     _("Numele apare în convocări, procese-verbale și registre."), "profil_date", ""))
    if not n_ap:
        pasi.append(("info", _("Adaugă apartamentele și proprietarii"),
                     _("Unul câte unul sau toate odată, dintr-un fișier CSV."), "apartamente", ""))
    if not p.proprietati_active().exists():
        pasi.append(("info", _("Nu apari încă drept proprietar"),
                     _("Adaugă-te la apartamentul tău: cifrele de mai sus, inclusiv acordurile, numără doar "
                       "proprietarii."), "apartamente", ""))
    return pasi


def _sedinte(user, p):
    """The next meeting visible to the user and their reply, for the dashboard."""
    from sedinte.models import Sedinta
    from sedinte.views import vizibila

    rez = {}
    qs = Sedinta.objects.filter(stare__in=["ciorna", "convocata", "in_desfasurare"]).order_by("data_ora")
    # Convened or ongoing meetings first, then drafts.
    for s in sorted(qs[:10], key=lambda x: x.stare == "ciorna"):
        if vizibila(user, s):
            rez["sedinta"] = s
            rez["participarea_mea"] = s.participanti.filter(persoana=p).first() if p else None
            break
    return rez


def _consultari(user, p):
    """Open consultations visible to the user, with their own answer status, for the dashboard."""
    from consultari.models import Consultare
    from consultari.servicii import statistici
    from consultari.views import vizibila

    Consultare.inchide_expirate()
    ale_mele = {x.consultare_id: x for x in p.consultari.all()} if p is not None else {}
    toate = permisiuni.poate(user, "vede_consultari_toate")
    rez = []
    for c in Consultare.objects.filter(stare=Consultare.Stare.DESCHISA).order_by("termen", "-deschisa_la")[:10]:
        if not vizibila(user, c):
            continue
        part = ale_mele.get(c.pk)
        if not toate and part is None and c.destinatari != Consultare.Destinatari.PROPRIETARI:
            continue
        rez.append({"c": c, "part": part, "st": statistici(c) if toate else None})
    return {"consultari_deschise": rez[:4]}

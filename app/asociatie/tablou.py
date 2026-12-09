"""Datele tabloului de bord (pagina de start după autentificare)."""
from django.db.models import Count, Q
from django.utils import timezone

from . import permisiuni
from .models import AcordComunicare, Apartament, Eveniment, Mandat, Persoana


def _ora(h):
    if 5 <= h < 12:
        return "Bună dimineața"
    return "Bună ziua" if 5 <= h < 18 else "Bună seara"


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
    atentie = []
    if fara_proprietar:
        atentie.append(("warn", (f"{fara_proprietar} apartamente fără proprietar" if fara_proprietar > 1 else "Un apartament fără proprietar") + " în evidență",
                        "Adaugă proprietarii sau importă-i dintr-un fișier CSV.", "apartamente", "?stare=fara_proprietar"))
    if stari.get("fara_contact"):
        atentie.append(("warn", f"{stari['fara_contact']} proprietari fără e-mail sau telefon",
                        "Fără contact nu pot primi invitația de înrolare.", "apartamente", "?stare=fara_contact"))
    if stari.get("neinvitat"):
        atentie.append(("info", f"{stari['neinvitat']} proprietari încă neinvitați",
                        "Le poți trimite invitațiile tuturor dintr-un singur clic.", "apartamente", "?stare=neinvitat"))
    if stari.get("expirata"):
        atentie.append(("warn", f"{stari['expirata']} invitații expirate",
                        "Retrimite-le: linkul nou e valabil încă 14 zile.", "apartamente", "?stare=expirata"))
    if ctx["fara_acord"]:
        atentie.append(("info", f"{ctx['fara_acord']} proprietari fără acord pentru comunicare electronică",
                        "Ei vor fi convocați doar prin afiș la avizier și tabel nominal convocator.", "acorduri", ""))
    ctx["atentie"] = atentie
    return ctx




def _sedinte(user, p):
    """Următoarea ședință vizibilă utilizatorului și răspunsul lui, pentru tablou."""
    from sedinte.models import Sedinta
    from sedinte.views import vizibila

    rez = {}
    qs = Sedinta.objects.filter(stare__in=["ciorna", "convocata", "in_desfasurare"]).order_by("data_ora")
    # Întâi ședințele convocate sau în desfășurare, apoi ciornele.
    for s in sorted(qs[:10], key=lambda x: x.stare == "ciorna"):
        if vizibila(user, s):
            rez["sedinta"] = s
            rez["participarea_mea"] = s.participanti.filter(persoana=p).first() if p else None
            break
    return rez

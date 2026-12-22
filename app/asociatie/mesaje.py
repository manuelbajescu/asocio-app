"""Monthly log of messages sent (email, SMS) for the president.

The source is the `accounts.Mesaj` log, filled by `accounts.notify.trimite` for
every message. Sent and simulated messages (demo / no provider) are counted;
failed ones are listed separately, because they never left. For SMS the
segments matter too: providers bill per segment.
"""
from datetime import date, datetime

from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.utils import timezone, translation
from django.utils.formats import date_format
from django.utils.translation import gettext
from django.views.decorators.http import require_GET

from accounts.models import SCOPURI, Mesaj, eticheta_scop
from core import csv_sigur

from .permisiuni import cere

LUNI = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august", "septembrie",
        "octombrie", "noiembrie", "decembrie"]
PLECATE = Q(stare__in=[Mesaj.Stare.TRIMIS, Mesaj.Stare.SIMULAT])


def nume_luna(d: date) -> str:
    if translation.get_language() == "en":
        return date_format(d, "F Y")
    return f"{LUNI[d.month - 1]} {d.year}"


def _luna_urmatoare(d: date) -> date:
    return date(d.year + d.month // 12, d.month % 12 + 1, 1)


def _luna_anterioara(d: date) -> date:
    return date(d.year - (d.month == 1), (d.month - 2) % 12 + 1, 1)


def luna_curenta() -> date:
    return timezone.localdate().replace(day=1)


def din_parametru(valoare: str) -> date:
    if not valoare:
        return luna_curenta()
    try:
        return datetime.strptime(valoare, "%Y-%m").date()
    except ValueError as exc:
        raise Http404("Month must be written as YYYY-MM.") from exc


def mesaje_din_luna(luna: date):
    tz = timezone.get_current_timezone()
    inceput = timezone.make_aware(datetime.combine(luna, datetime.min.time()), tz)
    sfarsit = timezone.make_aware(datetime.combine(_luna_urmatoare(luna), datetime.min.time()), tz)
    return Mesaj.objects.filter(creat_la__gte=inceput, creat_la__lt=sfarsit)


def _totaluri(qs) -> dict:
    return qs.aggregate(
        email=Count("pk", filter=PLECATE & Q(canal="email")),
        sms=Count("pk", filter=PLECATE & Q(canal="sms")),
        segmente=Sum("segmente", filter=PLECATE & Q(canal="sms"), default=0),
        simulate=Count("pk", filter=Q(stare=Mesaj.Stare.SIMULAT)),
        erori=Count("pk", filter=Q(stare=Mesaj.Stare.EROARE)),
        erori_email=Count("pk", filter=Q(stare=Mesaj.Stare.EROARE, canal="email")),
        erori_sms=Count("pk", filter=Q(stare=Mesaj.Stare.EROARE, canal="sms")),
    )


def sumar_luna(luna: date) -> dict:
    """Totals for the month and breakdown by purpose (notice, reminder, code, document...)."""
    qs = mesaje_din_luna(luna)
    pe_scop = {}
    for r in qs.filter(PLECATE).values("scop", "canal").annotate(n=Count("pk"), seg=Sum("segmente")):
        rand = pe_scop.setdefault(r["scop"], {"scop": r["scop"], "eticheta": eticheta_scop(r["scop"]),
                                              "email": 0, "sms": 0, "segmente": 0})
        if r["canal"] == "email":
            rand["email"] += r["n"]
        else:
            rand["sms"] += r["n"]
            rand["segmente"] += r["seg"] or 0
    ordine = list(SCOPURI)
    scopuri = sorted(pe_scop.values(), key=lambda x: (ordine.index(x["scop"]) if x["scop"] in ordine
                                                      else len(ordine), x["eticheta"]))
    return {**_totaluri(qs), "scopuri": scopuri}


def istoric(pana_la: date, luni: int = 12) -> list[dict]:
    """The last `luni` months up to `pana_la` inclusive, newest first, including months without messages
    (but not those before the instance's first message)."""
    inceput = pana_la
    for _ in range(luni - 1):
        inceput = _luna_anterioara(inceput)
    rez = {}
    qs = Mesaj.objects.filter(PLECATE, creat_la__gte=timezone.make_aware(
        datetime.combine(inceput, datetime.min.time()))).annotate(luna=TruncMonth("creat_la"))
    for r in qs.values("luna", "canal").annotate(n=Count("pk"), seg=Sum("segmente")):
        luna = timezone.localtime(r["luna"]).date() if isinstance(r["luna"], datetime) else r["luna"]
        rand = rez.setdefault(luna.replace(day=1), {"email": 0, "sms": 0, "segmente": 0})
        if r["canal"] == "email":
            rand["email"] += r["n"]
        else:
            rand["sms"] += r["n"]
            rand["segmente"] += r["seg"] or 0
    prima = Mesaj.objects.order_by("creat_la").values_list("creat_la", flat=True).first()
    if prima:  # don't show months before the first message
        luni = min(luni, max(1, (pana_la.year - timezone.localtime(prima).year) * 12
                             + pana_la.month - timezone.localtime(prima).month + 1))
    else:
        luni = 1
    randuri, luna = [], pana_la
    for _ in range(luni):
        randuri.append({"luna": luna, "nume": nume_luna(luna), "cheie": f"{luna:%Y-%m}",
                        **rez.get(luna, {"email": 0, "sms": 0, "segmente": 0})})
        luna = _luna_anterioara(luna)
    return randuri


def _filtreaza(request, qs):
    canal, scop, stare = request.GET.get("canal", ""), request.GET.get("scop", ""), request.GET.get("stare", "")
    if canal in ("email", "sms"):
        qs = qs.filter(canal=canal)
    if scop:
        qs = qs.filter(scop=scop)
    if stare in Mesaj.Stare.values:
        qs = qs.filter(stare=stare)
    return qs, {"canal": canal, "scop": scop, "stare": stare}


@cere("vede_mesaje")
@require_GET
def mesaje(request):
    luna = din_parametru(request.GET.get("luna", ""))
    qs, filtre = _filtreaza(request, mesaje_din_luna(luna).select_related("persoana"))
    pagina = Paginator(qs, 50).get_page(request.GET.get("pagina"))
    curenta = luna_curenta()
    scopuri_lunii = sorted({s for s in mesaje_din_luna(luna).values_list("scop", flat=True).distinct()},
                           key=eticheta_scop)
    ctx = {
        "nav": "mesaje", "luna": luna, "nume_luna": nume_luna(luna), "cheie": f"{luna:%Y-%m}",
        "anterioara": f"{_luna_anterioara(luna):%Y-%m}",
        "urmatoare": f"{_luna_urmatoare(luna):%Y-%m}" if luna < curenta else "",
        "sumar": sumar_luna(luna), "istoric": istoric(max(luna, curenta)), "pagina": pagina,
        "filtre": filtre, "filtrat": any(filtre.values()),
        "optiuni_scop": [(s, eticheta_scop(s)) for s in scopuri_lunii], "stari": Mesaj.Stare.choices,
    }
    return render(request, "asociatie/mesaje.html", ctx)


@cere("vede_mesaje")
@require_GET
def mesaje_csv(request):
    luna = din_parametru(request.GET.get("luna", ""))
    qs, _ = _filtreaza(request, mesaje_din_luna(luna).select_related("persoana").order_by("creat_la"))
    r = HttpResponse(content_type="text/csv; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="asocio-mesaje-{luna:%Y-%m}.csv"'
    r.write("﻿")
    w = csv_sigur.writer(r, delimiter=";")
    w.writerow([gettext("Data"), gettext("Canal"), gettext("Scop"), gettext("Destinatar"), gettext("Persoana"),
                gettext("Stare"), gettext("Caractere"), gettext("Segmente SMS"), gettext("ID furnizor"),
                gettext("Eroare")])
    for m in qs.iterator():
        w.writerow([timezone.localtime(m.creat_la).strftime("%d.%m.%Y %H:%M"), m.get_canal_display(),
                    m.eticheta_scop, m.destinatar, m.persoana or "", m.get_stare_display(), m.caractere,
                    m.segmente if m.canal == "sms" else "", m.id_furnizor, m.eroare])
    return r

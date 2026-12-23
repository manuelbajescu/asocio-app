"""An instance's indicators, for hosting monitoring.

Run on the server with `docker exec asocio-<slug> python manage.py statistici`.
It has no URL: the data leaves the server only through whoever runs the command.
Returns only counts and dates, never a name, email or phone number.
"""
from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db.models import Count, Max, Min, Q, Sum
from django.db.models.functions import TruncMonth
from django.utils import timezone

from accounts.models import Mesaj
from asociatie.models import Apartament, Persoana, Proprietate, Scara
from documente.models import Document
from probleme.servicii import de_preluat
from gazduire.servicii import ultima as ultimul_acord
from registre.models import Operatie
from sedinte.models import Sedinta

ZILE_ACTIV = 30
LUNI_MESAJE = 12


def _iso(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return timezone.localtime(v).isoformat(timespec="seconds")
    return v.isoformat()


def _mesaje_pe_luni(acum: datetime) -> list[dict]:
    luna = timezone.localdate(acum).replace(day=1)
    for _ in range(LUNI_MESAJE - 1):
        luna = date(luna.year - (luna.month == 1), (luna.month - 2) % 12 + 1, 1)
    de_la = timezone.make_aware(datetime.combine(luna, datetime.min.time()))
    plecate = Q(stare__in=[Mesaj.Stare.TRIMIS, Mesaj.Stare.SIMULAT])
    rez = {}
    qs = (Mesaj.objects.filter(creat_la__gte=de_la).annotate(luna=TruncMonth("creat_la"))
          .values("luna").annotate(
              email=Count("pk", filter=plecate & Q(canal="email")),
              sms=Count("pk", filter=plecate & Q(canal="sms")),
              segmente=Sum("segmente", filter=plecate & Q(canal="sms"), default=0),
              simulate=Count("pk", filter=Q(stare=Mesaj.Stare.SIMULAT)),
              erori=Count("pk", filter=Q(stare=Mesaj.Stare.EROARE))))
    for r in qs:
        l = r.pop("luna")
        l = timezone.localtime(l).date() if isinstance(l, datetime) else l
        rez[l.strftime("%Y-%m")] = r
    return [{"luna": k, **v} for k, v in sorted(rez.items(), reverse=True)]


def _acord() -> dict | None:
    """The data processing agreement: which version was accepted and when, never by whom."""
    x = ultimul_acord()
    return {"versiune": x.versiune, "amprenta": x.amprenta, "acceptat_la": _iso(x.acceptat_la)} if x else None


def statistici(acum: datetime | None = None) -> dict:
    acum = acum or timezone.now()
    user_model = get_user_model()
    activi_de_la = acum - timedelta(days=ZILE_ACTIV)
    conturi = user_model.objects.filter(is_active=True)
    sedinte = Sedinta.objects.exclude(stare=Sedinta.Stare.CIORNA)
    return {
        "slug": settings.ASOCIO_SLUG,
        "demo": settings.ASOCIO_DEMO,
        "generat_la": _iso(acum),
        "apartamente": Apartament.objects.count(),
        "scari": Scara.objects.count(),
        "proprietari": Persoana.objects.filter(
            pk__in=Proprietate.objects.filter(Proprietate.Q_ACTIVA).values("persoana")).count(),
        "conturi": conturi.count(),
        "utilizatori_activi_30z": conturi.filter(last_login__gte=activi_de_la).count(),
        "ultima_autentificare": _iso(conturi.aggregate(m=Max("last_login"))["m"]),
        "primul_cont": _iso(conturi.aggregate(m=Min("date_joined"))["m"]),
        "documente_publicate": Document.objects.exclude(publicat_la__isnull=True).count(),
        "ultimul_document": _iso(Document.objects.aggregate(m=Max("publicat_la"))["m"]),
        "inscrieri_registre": Operatie.objects.filter(tip=Operatie.Tip.INSCRIERE).count(),
        "ultima_inscriere_registre": _iso(Operatie.objects.aggregate(m=Max("la"))["m"]),
        "sedinte": sedinte.count(),
        "sedinte_ag": sedinte.exclude(tip=Sedinta.Tip.COMITET).count(),
        "sedinte_incheiate": sedinte.filter(stare=Sedinta.Stare.INCHEIATA).count(),
        "ultima_sedinta": _iso(sedinte.aggregate(m=Max("data_ora"))["m"]),
        "probleme_noi": de_preluat().count(),  # reports about the app, waiting for the console
        "acord": _acord(),
        "mesaje_pe_luni": _mesaje_pe_luni(acum),
    }

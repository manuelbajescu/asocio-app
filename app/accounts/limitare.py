"""Login throttling: after too many failed attempts on one account, or from one IP, logins pause.

The pause is per account (so nobody can guess a password slowly from many addresses) and per IP
(so one address can't try many accounts). A successful login clears the account's failures.
The answer during a pause is the same whether or not the account exists.
"""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from .models import IncercareLogin
from .telefon import normalizeaza


def cheie(identificator: str) -> str:
    ident = (identificator or "").strip()
    return ident.lower() if "@" in ident else (normalizeaza(ident) or ident)[:254]


def _fereastra():
    return timezone.now() - timedelta(minutes=settings.LOGIN_FAILURE_WINDOW_MINUTES)


def blocat(identificator: str, ip) -> bool:
    recente = IncercareLogin.objects.filter(cand__gte=_fereastra())
    if recente.filter(identificator=cheie(identificator)).count() >= settings.LOGIN_MAX_FAILURES_PER_ACCOUNT:
        return True
    return bool(ip) and recente.filter(ip=ip).count() >= settings.LOGIN_MAX_FAILURES_PER_IP


def esec(identificator: str, ip):
    IncercareLogin.objects.create(identificator=cheie(identificator), ip=ip)
    IncercareLogin.objects.filter(cand__lt=timezone.now() - timedelta(days=1)).delete()


def succes(identificator: str):
    IncercareLogin.objects.filter(identificator=cheie(identificator)).delete()

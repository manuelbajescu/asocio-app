from .models import Eveniment


def ip_client(request):
    if request is None:
        return None
    # Traefik puts the real IP first in X-Forwarded-For.
    fwd = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR")) or None


def jurnal(request, actiune, descriere, persoana=None, utilizator=None):
    user = utilizator
    if user is None and request is not None and request.user.is_authenticated:
        user = request.user
    return Eveniment.objects.create(
        utilizator=user, actiune=actiune, descriere=descriere, persoana=persoana, ip=ip_client(request)
    )

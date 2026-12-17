from .models import Eveniment


def ip_client(request):
    if request is None:
        return None
    # Traefik appends the address it received the connection from to X-Forwarded-For. Anything before it
    # was written by the client and can be forged, so only the last entry is trusted (it goes into the
    # evidence chain).
    fwd = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = fwd.split(",")[-1].strip() if fwd else request.META.get("REMOTE_ADDR")
    return ip or None


def jurnal(request, actiune, descriere, persoana=None, utilizator=None):
    user = utilizator
    if user is None and request is not None and request.user.is_authenticated:
        user = request.user
    return Eveniment.objects.create(
        utilizator=user, actiune=actiune, descriere=descriere, persoana=persoana, ip=ip_client(request)
    )

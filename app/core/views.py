from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_safe

from asistent.servicii import curata as curata_asistentul
from asociatie.permisiuni import roluri
from asociatie.tablou import context_tablou

from .ghiduri import ghiduri_pentru


@require_safe
def home(request):
    ctx = {"nav": "acasa"}
    if request.user.is_authenticated:
        curata_asistentul()
        ctx.update(context_tablou(request))
    return render(request, "core/home.html", ctx)


@require_safe
@login_required
def ghid(request):
    """The user guides (PDF), the ones for the user's own roles first."""
    ale_mele, celelalte = ghiduri_pentru(roluri(request.user))
    return render(request, "core/ghid.html", {"nav": "ghid", "ale_mele": ale_mele, "celelalte": celelalte})


@require_safe
def healthz(request):
    """Used by the Docker healthcheck and the deploy workflow."""
    with connection.cursor() as cur:
        cur.execute("SELECT 1")
    return JsonResponse({"status": "ok"})

from django.db import connection
from django.http import JsonResponse
from django.shortcuts import render

from asociatie.tablou import context_tablou


def home(request):
    ctx = {"nav": "acasa"}
    if request.user.is_authenticated:
        ctx.update(context_tablou(request))
    return render(request, "core/home.html", ctx)


def healthz(request):
    """Used by the Docker healthcheck and the deploy workflow."""
    with connection.cursor() as cur:
        cur.execute("SELECT 1")
    return JsonResponse({"status": "ok"})

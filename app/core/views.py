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
    """Folosit de Docker healthcheck și de workflow-ul de deploy."""
    with connection.cursor() as cur:
        cur.execute("SELECT 1")
    return JsonResponse({"status": "ok"})

"""Hand reports about the app over to the hosting console. Run on the server with `docker exec`:

    probleme urmatoarea        print the oldest report not taken yet, as JSON (nothing if there is none)
    probleme preluata <cod>    mark it as taken

Two steps, so a report is only marked once the console has saved it. There is no URL: like
`statistici`, the data leaves only through whoever runs the command on the server.
"""
import json

from django.core.management.base import BaseCommand
from django.utils import timezone

from probleme.models import Problema
from probleme.servicii import de_preluat, pentru_consola


class Command(BaseCommand):
    help = "Predă consolei serverului problemele raportate despre aplicație."

    def add_arguments(self, parser):
        sub = parser.add_subparsers(dest="actiune", required=True)
        sub.add_parser("urmatoarea")
        sub.add_parser("preluata").add_argument("cod")

    def handle(self, *args, actiune, **o):
        if actiune == "urmatoarea":
            p = de_preluat().first()
            if p:
                self.stdout.write(json.dumps(pentru_consola(p), ensure_ascii=False))
        else:
            Problema.objects.filter(cod=o["cod"], preluata_la__isnull=True).update(preluata_la=timezone.now())

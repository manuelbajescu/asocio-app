"""Hand reports about the app over to the hosting console and take their status back. Run on the server with `docker exec`:

    probleme urmatoarea        print the oldest report not taken yet, as JSON (nothing if there is none)
    probleme preluata <cod>    mark it as taken
    probleme stare <cod> <noua|in_lucru|rezolvata>    the status the reporter sees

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
        s = sub.add_parser("stare")
        s.add_argument("cod")
        s.add_argument("stare", choices=Problema.StareSuport.values)

    def handle(self, *args, actiune, **o):
        if actiune == "urmatoarea":
            p = de_preluat().first()
            if p:
                self.stdout.write(json.dumps(pentru_consola(p), ensure_ascii=False))
        elif actiune == "stare":
            # An unknown code (e.g. after restoring a backup) is not an error: there is nobody to show it to.
            Problema.objects.filter(cod=o["cod"], destinatie=Problema.Destinatie.APP).update(stare_suport=o["stare"])
        else:
            Problema.objects.filter(cod=o["cod"], preluata_la__isnull=True).update(preluata_la=timezone.now())

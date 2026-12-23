"""Answer the waiting message of one conversation, then exit. Started by the app."""
from django.core.management.base import BaseCommand

from asistent.discutie import raspunde


class Command(BaseCommand):
    help = "Răspunde la mesajul în așteptare al unei discuții cu asistentul."

    def add_arguments(self, parser):
        parser.add_argument("discutie", type=int)

    def handle(self, *args, **options):
        raspunde(options["discutie"])

"""Check an API key given on standard input. Prints an error code from asistent.furnizori, or nothing."""
import sys

from django.core.management.base import BaseCommand

from asistent.furnizori import MODELE, Anthropic, EroareFurnizor


class Command(BaseCommand):
    help = "Verifică o cheie API primită la intrarea standard (folosită de setările asistentului)."

    def add_arguments(self, parser):
        parser.add_argument("model", choices=[str(m) for m in MODELE])

    def handle(self, *args, **options):
        try:
            Anthropic(sys.stdin.read().strip(), MODELE[options["model"]]).verifica()
        except EroareFurnizor as exc:
            self.stdout.write(exc.cod)

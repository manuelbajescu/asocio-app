"""Delete the assistant's old photos and drafts now (the app also does it by itself, from the home page)."""
from django.core.management.base import BaseCommand

from asistent.servicii import curata


class Command(BaseCommand):
    help = "Șterge pozele asistentului mai vechi de 7 zile și ciornele neterminate mai vechi de 30."

    def handle(self, *args, **options):
        curata()

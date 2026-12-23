"""Read the waiting drafts, one at a time, then exit. Started by the app; safe to run by hand."""
from django.core.management.base import BaseCommand

from asistent.servicii import ia_urmatoarea, proceseaza


class Command(BaseCommand):
    help = "Procesează ciornele asistentului aflate în așteptare."

    def handle(self, *args, **options):
        while c := ia_urmatoarea():
            proceseaza(c)

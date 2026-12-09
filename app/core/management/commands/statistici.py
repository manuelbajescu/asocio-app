"""Tipărește indicatorii instanței în JSON, pentru monitorizarea găzduirii (vezi core/statistici.py)."""
import json

from django.core.management.base import BaseCommand

from core.statistici import statistici


class Command(BaseCommand):
    help = "Indicatorii instanței (numărători, fără date personale), în JSON, pentru admin.asocio.ro."

    def handle(self, *args, **options):
        self.stdout.write(json.dumps(statistici(), ensure_ascii=False))

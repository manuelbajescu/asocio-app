from django.core.management.base import BaseCommand, CommandError

from registre.servicii import verifica


class Command(BaseCommand):
    help = "Verifică lanțul registrelor: nicio operație modificată sau ștearsă, nicio înscriere schimbată fără corectură."

    def handle(self, *args, **o):
        n, probleme = verifica()
        if probleme:
            for p in probleme:
                self.stderr.write(p)
            raise CommandError(f"Registrele NU sunt intacte ({len(probleme)} probleme în {n} operații).")
        self.stdout.write(self.style.SUCCESS(f"Registrele sunt intacte: {n} operații verificate."))

from django.core.management.base import BaseCommand, CommandError

from verificare.servicii import verifica_lant
from vot.servicii import verifica_amprente


class Command(BaseCommand):
    help = "Verifică integritatea lanțului de dovezi (confirmări și voturi verificate cu cod) și a voturilor închise."

    def handle(self, *args, **o):
        n, probleme = verifica_lant()
        nv, probleme_vot = verifica_amprente()
        probleme += probleme_vot
        if probleme:
            for p in probleme:
                self.stderr.write(p)
            raise CommandError(f"Dovezile NU sunt intacte ({len(probleme)} probleme în {n} dovezi și {nv} voturi).")
        self.stdout.write(self.style.SUCCESS(
            f"Lanțul de dovezi e intact: {n} dovezi verificate. Voturile închise sunt neschimbate: {nv}."))

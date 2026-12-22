from django.core.management.base import BaseCommand, CommandError

from accounts.models import Invitatie, Mesaj, User
from accounts.notify import trimite_invitatie


class Command(BaseCommand):
    help = "Creează o invitație de înrolare și o trimite pe e-mail sau SMS."

    def add_arguments(self, parser):
        parser.add_argument("--email", default="")
        parser.add_argument("--telefon", default="")
        parser.add_argument("--nume", default="")
        parser.add_argument("--apartament", default="")
        parser.add_argument("--rol", default=User.Rol.PROPRIETAR, choices=User.Rol.values)
        parser.add_argument("--canal", default=None, choices=Invitatie.Canal.values)
        parser.add_argument("--fara-trimitere", action="store_true", help="Doar afișează linkul.")
        parser.add_argument(
            "--daca-lipseste", action="store_true",
            help="Nu face nimic dacă există deja un utilizator cu acest rol (folosit la provizionare).",
        )

    def handle(self, *args, **o):
        if not o["email"] and not o["telefon"]:
            raise CommandError("Dă cel puțin --email sau --telefon.")
        from asociatie.models import Mandat

        if o["daca_lipseste"] and (
            User.objects.filter(rol=o["rol"]).exists()
            or Mandat.objects.filter(rol=o["rol"], data_sfarsit__isnull=True).exists()
        ):
            self.stdout.write(f"Există deja un utilizator cu rolul {o['rol']}; nu trimit invitație.")
            return
        canal = o["canal"] or (Invitatie.Canal.EMAIL if o["email"] else Invitatie.Canal.SMS)
        inv, token = Invitatie.creeaza(
            email=o["email"], telefon=o["telefon"], nume=o["nume"],
            apartament=o["apartament"], rol=o["rol"], canal=canal,
        )
        if o["fara_trimitere"]:
            self.stdout.write(inv.link(token))
            return
        mesaj = trimite_invitatie(inv, token)
        if mesaj.stare == Mesaj.Stare.EROARE:
            # `trimite` never raises; without this the provisioning script would report success.
            raise CommandError(
                f"Invitația pe {canal} către {inv.email or inv.telefon} NU a fost trimisă: {mesaj.eroare}"
            )
        self.stdout.write(self.style.SUCCESS(f"Invitație trimisă pe {canal} către {inv.email or inv.telefon}."))

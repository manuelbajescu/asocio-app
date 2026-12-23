"""The key belongs to the president who gave it: when their mandate ends, it is deleted and the assistant stops."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from asociatie.models import Mandat

from .models import SetariAsistent
from .servicii import are_drept, sterge_cheia


@receiver(post_save, sender=Mandat, dispatch_uid="asistent_mandat_incheiat")
def mandat_salvat(sender, instance, **kwargs):
    if instance.rol != Mandat.Rol.PRESEDINTE or instance.data_sfarsit is None:
        return
    s = SetariAsistent.objects.filter(pk=1).exclude(cheie_criptata="").first()
    if s and not are_drept(s.cheie_de_id):
        sterge_cheia(None, s, ": s-a încheiat mandatul președintelui care a adăugat-o")

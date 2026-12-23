"""The key, or the consent to the server's service, is the president's who gave it: when their mandate ends, the key is
deleted and the assistant stops."""
from django.db.models.signals import post_save
from django.dispatch import receiver

from asociatie.models import Mandat

from .models import SetariAsistent
from .servicii import are_drept, porneste_sau_opreste, sterge_cheia


@receiver(post_save, sender=Mandat, dispatch_uid="asistent_mandat_incheiat")
def mandat_salvat(sender, instance, **kwargs):
    if instance.rol != Mandat.Rol.PRESEDINTE or instance.data_sfarsit is None:
        return
    s = SetariAsistent.objects.filter(pk=1).first()
    if s and s.serviciu_acceptat and not are_drept(s.pornit_de_id):
        porneste_sau_opreste(None, s, False, ": s-a încheiat mandatul președintelui care l-a pornit")
    if s and s.cheie_criptata and not are_drept(s.cheie_de_id):
        sterge_cheia(None, s, ": s-a încheiat mandatul președintelui care a adăugat-o")

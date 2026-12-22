"""Fictional building reports for the demo instance."""
from .models import Problema


def sesizari_demo(d, persoane):
    """Two open and one solved, from enrolled owners. `d` is the demo data generator (`d.moment(days_ago)`)."""
    texte = [
        (1, False, "Becul de pe scara B, etajul 3, nu se mai aprinde de aseară."),
        (3, False, "Ușa de la intrarea principală nu se închide până la capăt. Rămâne întredeschisă noaptea."),
        (9, True, "Liftul s-a oprit de două ori între etajele 4 și 5."),
    ]
    for (zile, rezolvata, text), p in zip(texte, persoane):
        Problema.objects.create(
            destinatie=Problema.Destinatie.BLOC, text=text, autor=p.utilizator, autor_nume=p.nume_complet,
            autor_contact=p.email or p.telefon, rol="proprietar", creata_la=d.moment(zile, 9),
            rezolvata_la=d.moment(zile - 2, 17) if rezolvata else None)

"""Operations of the consultations module: opening, notifications, answers, results, closing."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts.notify import SEMNATURA, trimite
from asociatie.audit import jurnal
from asociatie.models import Asociatie
from core import limba
from sedinte.servicii import _participanti_ag, _participanti_comitet, fara_diacritice

from .models import Consultare, Intrebare, Notificare, Optiune, OptiuneAleasa, Participant, Raspuns

PAUZA_REAMINTIRE = timedelta(hours=12)


# --- Drafts -------------------------------------------------------------------------

def creeaza(request, form) -> Consultare:
    """A new draft from the validated ConsultareForm."""
    c = form.save(commit=False)
    c.creat_de = request.user
    c.save()
    jurnal(request, "consultare_creata", f"Consultare nouă (ciornă): „{c.titlu}”")
    return c


def salveaza_intrebare(form, c: Consultare, intrebare=None) -> Intrebare:
    with transaction.atomic():
        i = form.save(commit=False)
        i.consultare = c
        if intrebare is None:
            i.ordine = (c.intrebari.aggregate(m=Max("ordine"))["m"] or 0) + 1
        i.save()
        i.optiuni.all().delete()
        Optiune.objects.bulk_create([Optiune(intrebare=i, ordine=n, text=t)
                                     for n, t in enumerate(form.cleaned_data["lista_variante"], 1)])
    return i


# --- People asked -------------------------------------------------------------------

def _lista(c: Consultare):
    return _participanti_ag() if c.destinatari == Consultare.Destinatari.PROPRIETARI else _participanti_comitet()


def fixeaza_participanti(c: Consultare) -> int:
    """Adds whoever is on the list now (new owners included); never removes anyone already asked."""
    existenti = set(c.participanti.values_list("persoana_id", flat=True))
    noi = 0
    for r in _lista(c):
        if r["persoana"].pk in existenti:
            continue
        p = Participant.objects.create(consultare=c, persoana=r["persoana"], calitate=r["calitate"])
        p.apartamente.set(r["apartamente"])
        noi += 1
    return noi


def participantul(c: Consultare, persoana):
    if persoana is None:
        return None
    p = c.participanti.filter(persoana=persoana).first()
    if p is None and c.deschisa and any(r["persoana"].pk == persoana.pk for r in _lista(c)):
        fixeaza_participanti(c)  # became an owner after the consultation opened
        p = c.participanti.filter(persoana=persoana).first()
    return p


# --- Opening and closing ------------------------------------------------------------------

def probleme_deschidere(c: Consultare) -> list[str]:
    probleme = []
    intrebari = list(c.intrebari.prefetch_related("optiuni"))
    if not intrebari:
        probleme.append(_("Adaugă cel puțin o întrebare."))
    for i in intrebari:
        if i.cu_variante and len(i.optiuni.all()) < 2:
            probleme.append(_("Întrebarea „{text}” are nevoie de cel puțin două variante.").format(text=i.text))
    if c.termen and c.termen <= timezone.now():
        probleme.append(_("Termenul de închidere e în trecut."))
    return probleme


def deschide(request, c: Consultare, trimite_electronic=True):
    with transaction.atomic():
        c.stare = Consultare.Stare.DESCHISA
        c.deschisa_la, c.deschisa_de = timezone.now(), request.user
        c.save(update_fields=["stare", "deschisa_la", "deschisa_de"])
        n = fixeaza_participanti(c)
        jurnal(request, "consultare_deschisa",
               f"Consultare deschisă: „{c.titlu}” ({'anonimă' if c.anonima else 'nominală'}), {n} persoane consultate")
    rez = trimite_notificari(request, c) if trimite_electronic else None
    return n, rez


def inchide(request, c: Consultare):
    c.stare = Consultare.Stare.INCHISA
    c.inchisa_la, c.inchisa_de = timezone.now(), request.user
    c.save(update_fields=["stare", "inchisa_la", "inchisa_de"])
    st = statistici(c)
    jurnal(request, "consultare_inchisa",
           f"Consultare închisă: „{c.titlu}”, {st['au_raspuns']} din {st['total']} au răspuns")


# --- Notifications ------------------------------------------------------------------------

def _text_email(c: Consultare, p: Participant, link: str, nume_asoc: str, reamintire: bool) -> str:
    """In the active language (the recipient's, see trimite_notificari)."""
    date = {"titlu": c.titlu, "asociatie": nume_asoc}
    if reamintire:
        inceput = _("Îți reamintim de consultarea „{titlu}” a {asociatie}. Nu ne-ai spus încă părerea ta.").format(**date)
    else:
        inceput = _("Conducerea {asociatie} vrea să afle părerea ta: „{titlu}”.").format(**date)
    termen = ""
    if c.termen:
        termen = _("Poți răspunde până pe {data}.").format(
            data=f"{timezone.localtime(c.termen):%d.%m.%Y, %H:%M}") + "\n"
    return (
        _("Bună ziua, {prenume},").format(prenume=p.persoana.prenume) + "\n\n"
        + inceput + "\n"
        + (f"\n{c.descriere}\n" if c.descriere else "")
        + "\n" + _("Răspunde aici, durează un minut:") + f"\n{link}\n\n"
        + termen
        + (_("Consultarea e anonimă: nimeni nu va vedea ce ai răspuns.") + "\n" if c.anonima else "")
        + _("Este o consultare, fără valoare juridică: nu înlocuiește votul din adunarea generală.") + "\n\n"
        + _("Primești acest mesaj pe e-mail pentru că ți-ai dat acordul scris pentru acest canal. "
            "Îl poți retrage oricând din profilul tău Asocio.") + f"\n\n{SEMNATURA}"
    )


def _text_sms(c: Consultare, link: str, nume_asoc: str, reamintire: bool) -> str:
    date = {"asociatie": nume_asoc, "titlu": c.titlu, "link": link}
    model = (_("{asociatie}: Reamintire consultare \"{titlu}\". Raspunde aici: {link}") if reamintire
             else _("{asociatie}: Consultare \"{titlu}\". Spune-ne parerea ta: {link}"))
    return fara_diacritice(model.format(**date))


def trimite_notificari(request, c: Consultare, reamintire=False) -> dict:
    """Email / SMS to those with active consent on that channel.

    On opening: once per channel (retries only failures). On reminder: only to those who haven't
    answered yet and received nothing in the last 12 hours.
    """
    nume_asoc = Asociatie.curenta().denumire
    baza = settings.ASOCIO_BASE_URL.rstrip("/")
    rez = {"email": 0, "sms": 0, "erori": 0, "fara_acord": 0, "persoane": 0}
    acum = timezone.now()
    tip = Notificare.Tip.REAMINTIRE if reamintire else Notificare.Tip.DESCHIDERE
    scop = "reamintire_consultare" if reamintire else "consultare"
    for p in c.participanti.select_related("persoana").prefetch_related("notificari__mesaj"):
        if reamintire and p.raspuns_la:
            continue
        existente = [n for n in p.notificari.all() if not n.esuata]
        if reamintire and any(n.trimis_la > acum - PAUZA_REAMINTIRE for n in existente):
            continue
        trimise = {n.canal for n in existente}
        are_acord, trimis_acum = False, False
        for canal in ("email", "sms"):
            acord = p.persoana.acord_activ(canal)
            if not acord:
                continue
            are_acord = True
            if not reamintire and canal in trimise:
                continue
            notif, token = Notificare.creeaza(participant=p, canal=canal, contact=acord.contact, acord=acord, tip=tip)
            link = f"{baza}/p/{token}/"
            with limba.pentru_persoana(p.persoana):
                if canal == "email":
                    subiect = (_("Reamintire: {titlu}") if reamintire else _("Consultare: {titlu}")).format(titlu=c.titlu)
                    m = trimite("email", acord.contact, _text_email(c, p, link, nume_asoc, reamintire),
                                subiect=subiect, scop=scop, persoana=p.persoana)
                else:
                    m = trimite("sms", acord.contact, _text_sms(c, link, nume_asoc, reamintire), scop=scop,
                                persoana=p.persoana)
            notif.mesaj = m
            notif.save(update_fields=["mesaj"])
            if m.stare == "eroare":
                rez["erori"] += 1
            else:
                rez[canal] += 1
                trimis_acum = True
        if not are_acord:
            rez["fara_acord"] += 1
        if trimis_acum:
            rez["persoane"] += 1
    if rez["email"] or rez["sms"] or rez["erori"]:
        ce = "Reamintire" if reamintire else "Notificare"
        jurnal(request, "consultare_notificata",
               f"{ce} pentru consultarea „{c.titlu}”: {rez['email']} e-mail, {rez['sms']} SMS"
               + (f", {rez['erori']} erori" if rez["erori"] else ""))
    return rez


def de_reamintit(c: Consultare) -> int:
    acum = timezone.now()
    n = 0
    for p in c.participanti.filter(raspuns_la__isnull=True).select_related("persoana").prefetch_related(
            "notificari__mesaj", "persoana__acorduri"):
        if not any(a.retras_la is None for a in p.persoana.acorduri.all()):
            continue
        if any(x.trimis_la > acum - PAUZA_REAMINTIRE for x in p.notificari_bune()):
            continue
        n += 1
    return n


# --- Answers ------------------------------------------------------------------------------

def marcheaza_deschis(p: Participant, notif: Notificare | None = None):
    acum = timezone.now()
    if notif is not None and not notif.deschis_la:
        notif.deschis_la = acum
        notif.save(update_fields=["deschis_la"])
    if not p.deschis_la:
        p.deschis_la = acum
        p.save(update_fields=["deschis_la"])


def poate_raspunde(c: Consultare, p: Participant | None) -> bool:
    if p is None or not c.deschisa:
        return False
    return not (c.anonima and p.raspuns_la)


def salveaza_raspuns(request, c: Consultare, p: Participant, valori: dict, prin_link=False):
    """`valori`: {question id: list of option ids | text}. Validated by the form."""
    with transaction.atomic():
        p = Participant.objects.select_for_update().get(pk=p.pk)
        c = Consultare.objects.get(pk=c.pk)
        if not poate_raspunde(c, p):
            return False
        schimbare = p.raspuns_la is not None
        if schimbare:
            Raspuns.objects.filter(participant=p).delete()
        for i in c.intrebari.all():
            v = valori.get(i.pk)
            if not v:
                continue
            r = Raspuns.objects.create(intrebare=i, participant=None if c.anonima else p,
                                       text=v if i.tip == Intrebare.Tip.TEXT else "")
            if i.cu_variante:
                OptiuneAleasa.objects.bulk_create([OptiuneAleasa(raspuns=r, optiune_id=o) for o in v])
        acum = timezone.now()
        if schimbare:
            p.modificat_la = acum
        else:
            p.raspuns_la = acum
        p.prin_link = prin_link
        if not p.deschis_la:
            p.deschis_la = acum
        p.save()
        # The log says that the person answered, never what they answered.
        jurnal(request, "consultare_raspuns",
               f"{'Răspuns modificat' if schimbare else 'Răspuns trimis'} la consultarea „{c.titlu}”"
               + (" (din linkul primit)" if prin_link else ""), persoana=p.persoana)
    return True


def raspunsurile_mele(c: Consultare, p: Participant | None) -> dict:
    """{question id: list of option ids | text} for a named consultation (empty if anonymous)."""
    if p is None or c.anonima:
        return {}
    rez = {}
    for r in p.raspunsuri.prefetch_related("optiuni"):
        rez[r.intrebare_id] = r.text if r.intrebare.tip == Intrebare.Tip.TEXT else [o.pk for o in r.optiuni.all()]
    return rez


# --- Results ------------------------------------------------------------------------------

def statistici(c: Consultare) -> dict:
    total = c.participanti.count()
    au = c.participanti.filter(raspuns_la__isnull=False).count()
    return {"total": total, "au_raspuns": au, "nu_au_raspuns": total - au,
            "procent": round(100 * au / total) if total else 0}


def rezultate(c: Consultare, cu_texte=False, cu_nume=False) -> list[dict]:
    """Per question: options with counts and the share of those who answered the question.

    For multiple choice the shares can add up to more than 100%. Free-text answers only for the board;
    names only in a named consultation."""
    rez = []
    for i in c.intrebari.prefetch_related("optiuni"):
        raspunsuri = list(i.raspunsuri.select_related("participant__persoana").prefetch_related("optiuni"))
        n = len(raspunsuri)
        rand = {"i": i, "n": n, "variante": [], "texte": []}
        if i.cu_variante:
            numar = {o.pk: 0 for o in i.optiuni.all()}
            nume = {o.pk: [] for o in i.optiuni.all()}
            for r in raspunsuri:
                for o in r.optiuni.all():
                    numar[o.pk] = numar.get(o.pk, 0) + 1
                    if cu_nume and r.participant_id:
                        nume.setdefault(o.pk, []).append(r.participant.persoana)
            maxim = max(numar.values(), default=0)
            for o in i.optiuni.all():
                rand["variante"].append({"o": o, "n": numar[o.pk], "pct": round(100 * numar[o.pk] / n) if n else 0,
                                         "max": maxim > 0 and numar[o.pk] == maxim,
                                         "nume": sorted(nume[o.pk], key=str)})
        elif cu_texte:
            texte = [{"text": r.text, "persoana": r.participant.persoana if cu_nume and r.participant_id else None}
                     for r in raspunsuri if r.text.strip()]
            # Anonymous: alphabetical, so the order says nothing about who answered when.
            rand["texte"] = sorted(texte, key=lambda x: x["text"].lower() if c.anonima else str(x["persoana"] or ""))
        rez.append(rand)
    return rez

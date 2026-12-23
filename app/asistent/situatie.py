"""What the assistant may look up in the app, read-only: meetings, decisions, titles, deadlines and counts.

People from the records are looked up by name or apartment, with their phone and e-mail only for a few at a time, so a
request about one owner never sends the whole list. The attendance list, who confirmed, who voted what and the residents' book are not read: only counts.
"""
import re
from datetime import timedelta

from django.db.models import Q
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _, ngettext

from accounts.sms import fara_diacritice
from accounts.telefon import formateaza
from asociatie.models import Apartament, Asociatie, Mandat, Persoana, Proprietate
from consultari.models import Consultare
from consultari.servicii import statistici as statistici_consultare
from documente.models import Document
from documente.servicii import statistici as statistici_document
from registre.models import EvenimentTehnic
from sedinte.models import Hotarare, ProcesVerbal, PunctOrdineZi, Sedinta
from sedinte.reguli import TERMEN_CONVOCARE_ZILE, necesar_numar
from sedinte.servicii import data_lunga, statistici_convocare

MAX_SEDINTE = 15
MAX_GASITE = 15
MAX_PERSOANE = 40
MAX_CONTACTE = 6  # more people than this come without phone and e-mail
LUNI_INTRE_ADUNARI = 11
CONFIRMARI_PUTINE = 50  # percent


def _pe_scurt(text: str, maxim: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= maxim else text[:maxim].rsplit(" ", 1)[0] + "…"


def _zi(dt) -> str:
    return f"{timezone.localtime(dt):%Y-%m-%d %H:%M}"


# --- What needs attention ----------------------------------------------------------------------

def semnale() -> list[dict]:
    """What the app itself can recommend, most pressing first: {"titlu", "motiv", "cerere", "pagina", "url"}. Costs
    nothing: shown when the window opens, and given to the model as a starting point."""
    acum, azi = timezone.now(), timezone.localdate()
    rez = []

    def adauga(titlu, motiv, cerere, pagina, url=""):
        rez.append({"titlu": titlu, "motiv": motiv, "cerere": cerere, "pagina": pagina, "url": url or reverse(pagina)})

    active = Sedinta.objects.filter(stare__in=[Sedinta.Stare.CIORNA, Sedinta.Stare.CONVOCATA], data_ora__gte=acum)
    for s in active.order_by("data_ora")[:3]:
        cand, url = data_lunga(s.data_ora), reverse("sedinta", args=[s.pk])
        if s.stare == Sedinta.Stare.CIORNA:
            ultima = timezone.localdate(s.data_ora) - timedelta(days=TERMEN_CONVOCARE_ZILE[s.tip])
            if ultima <= azi + timedelta(days=14):
                adauga(_("Convoacă ședința din {data}").format(data=cand), _("E încă ciornă."),
                       _("Ce mai lipsește la ședința din {data} ca s-o convoc?").format(data=cand), "sedinte", url)
            continue
        st = statistici_convocare(s)
        if st["total"] and 100 * st["confirmate"] / st["total"] < CONFIRMARI_PUTINE:
            adauga(_("Reamintește ședința din {data}").format(data=cand),
                   _("Au confirmat {n} din {total}.").format(n=st["confirmate"], total=st["total"]),
                   _("Cum strâng mai mulți oameni la ședința din {data}?").format(data=cand), "sedinte", url)
    for pv in ProcesVerbal.objects.filter(stare=ProcesVerbal.Stare.CIORNA).select_related("sedinta").order_by(
            "sedinta__data_ora")[:2]:
        cand = data_lunga(pv.sedinta.data_ora, cu_ora=False)
        adauga(_("Termină procesul-verbal din {data}").format(data=cand),
               _("Deciziile primesc număr abia când îl publici."),
               _("Ajută-mă cu procesul-verbal din {data}.").format(data=cand), "sedinte",
               f"{reverse('sedinta', args=[pv.sedinta_id])}?tab=pv")
    n = PunctOrdineZi.objects.filter(stare=PunctOrdineZi.Stare.PROPUS, sedinta__stare__in=[
        Sedinta.Stare.CIORNA, Sedinta.Stare.CONVOCATA]).count()
    if n:
        adauga(_("Răspunde la propunerile proprietarilor"),
               ngettext("O propunere pentru ordinea de zi așteaptă.", "{n} propuneri pentru ordinea de zi așteaptă.", n
                        ).format(n=n), _("Ce propuneri au făcut proprietarii pentru ordinea de zi?"), "sedinte")
    for d in Document.objects.filter(stare=Document.Stare.PUBLICAT, cere_confirmare=True, termen_confirmare__range=(
            azi, azi + timedelta(days=7))).order_by("termen_confirmare")[:2]:
        v = d.versiune_publicata()
        st = statistici_document(v)[0] if v else {"neconfirmat": 0}
        if st["neconfirmat"]:
            adauga(_("Reamintește documentul „{titlu}”").format(titlu=d.titlu),
                   _("Nu au confirmat {n} din {total}, iar termenul e aproape.").format(
                       n=st["neconfirmat"], total=st["total"]),
                   _("Ce fac cu cei care nu au confirmat „{titlu}”?").format(titlu=d.titlu), "documente",
                   reverse("document", args=[d.pk]))
    ordinare = Sedinta.objects.filter(tip=Sedinta.Tip.AG_ORDINARA)
    ultima = ordinare.filter(stare=Sedinta.Stare.INCHEIATA).order_by("-data_ora").first()
    if (ultima and ultima.data_ora < acum - timedelta(days=30 * LUNI_INTRE_ADUNARI)
            and not ordinare.exclude(stare=Sedinta.Stare.ANULATA).filter(data_ora__gte=acum).exists()):
        adauga(_("Pregătește adunarea generală"),
               _("Ultima ordinară a fost pe {data}.").format(data=data_lunga(ultima.data_ora, cu_ora=False)),
               _("Când să țin adunarea generală și ce pregătesc până atunci?"), "sedinte")
    n = _invitatii().get("expirata", 0)
    if n:
        adauga(_("Retrimite invitațiile expirate"),
               ngettext("Un proprietar nu își mai poate face cont.", "{n} proprietari nu își mai pot face cont.", n
                        ).format(n=n), _("Cum retrimit invitațiile expirate?"), "apartamente",
               reverse("apartamente") + "?stare=expirata")
    return rez


def _invitatii() -> dict:
    stari = {}
    for p in Persoana.proprietari_actuali().select_related("utilizator").prefetch_related("invitatii"):
        stari[p.stare_inrolare[0]] = stari.get(p.stare_inrolare[0], 0) + 1
    return stari


# --- Lookups for the model ---------------------------------------------------------------------

def generala() -> str:
    """Everything at a glance."""
    acum = timezone.now()
    n_ap, stari = Apartament.objects.count(), _invitatii()
    rand = [
        f"Association: {n_ap} apartments, {Asociatie.curenta().denumire}.",
        f"Owners: {sum(stari.values())}; with an account {stari.get('inrolat', 0)}, invited {stari.get('invitat', 0)}, "
        f"invitation expired {stari.get('expirata', 0)}, not invited {stari.get('neinvitat', 0)}, "
        f"no contact {stari.get('fara_contact', 0)}.",
        f"Committee members with an active mandate: {Mandat.objects.filter(Mandat.Q_ACTIV, rol=Mandat.Rol.COMITET).count()}.",
        f"Rules configured in the app (indicative, to be checked by the association's lawyer): notice for a general "
        f"assembly {TERMEN_CONVOCARE_ZILE['ag_ordinara']} days, for the committee {TERMEN_CONVOCARE_ZILE['comitet']} "
        f"days; quorum by number {necesar_numar(n_ap)} of {n_ap} apartments.", "", "Meetings, newest first:"]
    sedinte = Sedinta.objects.filter(data_ora__gte=acum - timedelta(days=400)).select_related("proces_verbal")
    rand += [_sedinta_pe_scurt(s) for s in sedinte.order_by("-data_ora")[:MAX_SEDINTE]] or ["none"]
    rand += ["", "Documents, newest first:"]
    rand += [_document(d) for d in Document.objects.exclude(stare=Document.Stare.RETRAS).order_by("-creat_la")[:10]] or ["none"]
    rand += ["", "Consultations:"]
    rand += [_consultare(c) for c in Consultare.objects.order_by("-creat_la")[:8]] or ["none"]
    deschise = EvenimentTehnic.objects.filter(stare=EvenimentTehnic.Stare.DESCHIS).order_by("-data")[:8]
    rand += ["", "Open technical events:", *([_eveniment(e) for e in deschise] or ["none"])]
    rand += ["", "What the app itself flags now:"]
    rand += [f"- {s['titlu']}: {s['motiv']} (page {s['pagina']})" for s in semnale()] or ["nothing"]
    return "\n".join(rand)


def _sedinta_pe_scurt(s) -> str:
    pv = getattr(s, "proces_verbal", None)
    return (f"- id {s.pk}: {s.get_tip_display()}, {_zi(s.data_ora)}, {s.get_stare_display()}, "
            f"place: {s.locatie or 'not set'}" + (f", minutes: {pv.get_stare_display()}" if pv else ""))


def _document(d) -> str:
    text = f"- {d.titlu} ({d.get_categorie_display()}, {d.get_stare_display()})"
    v = d.versiune_publicata() if d.publicat and d.cere_confirmare else None
    if v:
        st = statistici_document(v)[0]
        text += f", confirmed {st['confirmat_total']} of {st['total']}"
        text += f", deadline {d.termen_confirmare}" if d.termen_confirmare else ""
    return text


def _consultare(c) -> str:
    st = statistici_consultare(c)
    return (f"- {c.titlu} ({c.get_stare_display()}), answered {st['au_raspuns']} of {st['total']}"
            + (f", closes {_zi(c.termen)}" if c.termen else ""))


def _eveniment(e) -> str:
    return f"- no. {e.numar}, {e.data}: {_pe_scurt(e.titlu, 200)} ({e.get_stare_display()})"


def _hotarare(h) -> str:
    nr = f"no. {h.numar}/{timezone.localtime(h.proces_verbal.sedinta.data_ora):%Y}" if h.numar else "not numbered yet"
    vot = f" Vote: {_pe_scurt(h.rezultat_vot, 200)}." if h.rezultat_vot else ""
    return (f"- {h.get_tip_display()} {nr}, {timezone.localdate(h.proces_verbal.sedinta.data_ora)}, "
            f"{h.get_stare_display()}: {_pe_scurt(h.text, 800)}{vot}")


def sedinta(pk) -> str | None:
    """One meeting: agenda, notes, decisions, how many confirmed and came. None if there is no such meeting."""
    s = Sedinta.objects.filter(pk=pk).select_related("proces_verbal").first() if str(pk).isdigit() else None
    if s is None:
        return None
    rand = [_sedinta_pe_scurt(s)]
    if s.descriere:
        rand.append(f"Information for the people convened: {_pe_scurt(s.descriere, 600)}")
    rand.append("Agenda:")
    for i, p in enumerate(s.puncte_acceptate(), 1):
        rand.append(f"{i}. {p.titlu} ({p.get_tip_display()})" + (f": {_pe_scurt(p.descriere, 400)}" if p.descriere else ""))
        if p.note_secretar.strip():
            rand.append(f"   Secretary's notes: {_pe_scurt(p.note_secretar, 800)}")
    propuse = s.puncte.filter(stare=PunctOrdineZi.Stare.PROPUS)
    rand += [f"Proposed by an owner, no answer yet: {_pe_scurt(p.titlu, 200)}" for p in propuse]
    documente = s.documente.values_list("titlu", flat=True)
    rand.append("Attached files: " + ("; ".join(documente) or "none"))
    if s.stare != Sedinta.Stare.CIORNA:
        st = statistici_convocare(s)
        prezenti = s.participanti.exclude(prezenta="").count()
        rand.append(f"Convened {st['total']}, confirmed {st['confirmate']}, signed the list {st['semnat_tabel']}, "
                    f"marked present {prezenti}.")
    pv = getattr(s, "proces_verbal", None)
    if pv:
        rand += ["Decisions:", *([_hotarare(h) for h in pv.hotarari.select_related("proces_verbal__sedinta")] or ["none"])]
    return "\n".join(rand)


def proprietari(cautare: str) -> str:
    """People from the records by name or apartment number, or the board, with an empty search."""
    cautare = fara_diacritice(" ".join((cautare or "").split())).lower()
    mandate = {}
    for m in Mandat.objects.filter(Mandat.Q_ACTIV).select_related("persoana"):
        mandate.setdefault(m.persoana_id, []).append(str(m.get_rol_display()))
    ale_lor = {}
    for pr in Proprietate.objects.filter(Proprietate.Q_ACTIVA).select_related("apartament__scara"):
        ale_lor.setdefault(pr.persoana_id, []).append(pr.apartament)
    gasite = []
    for p in Persoana.objects.filter(pk__in={*mandate, *ale_lor}).select_related("utilizator").prefetch_related(
            "invitatii").order_by("nume", "prenume"):
        apartamente = ale_lor.get(p.pk, [])
        if cautare:
            nume = fara_diacritice(p.nume_complet).lower()
            if not (all(c in nume for c in cautare.split()) or any(a.numar.lower() == cautare for a in apartamente)):
                continue
        elif p.pk not in mandate:
            continue
        gasite.append((p, apartamente))
    cu_contact = cautare and len(gasite) <= MAX_CONTACTE
    rand = ["- " + "; ".join(x for x in (
        p.nume_complet or "(no name)", ", ".join(str(a) for a in apartamente), ", ".join(mandate.get(p.pk, [])),
        *((f"phone {formateaza(p.telefon) if p.telefon else 'none'}", f"e-mail {p.email or 'none'}") if cu_contact else ()),
        f"account: {p.stare_inrolare[1]}") if x) for p, apartamente in gasite[:MAX_PERSOANE]]
    if len(gasite) > MAX_PERSOANE:
        rand.append(f"… and {len(gasite) - MAX_PERSOANE} more: search for a name or an apartment number.")
    return "\n".join(rand) or "Nobody found."


def cauta(cuvinte: str) -> str:
    """Decisions, documents, consultations and technical events that contain all the words."""
    cuvinte = [c for c in re.findall(r"\w+", cuvinte or "") if len(c) > 2][:6]
    if not cuvinte:
        return "No words to search for."

    def filtru(*campuri):
        q = Q()
        for c in cuvinte:
            unul = Q()
            for camp in campuri:
                unul |= Q(**{f"{camp}__icontains": c})
            q &= unul
        return q

    rez = [
        *[_hotarare(h) for h in Hotarare.objects.filter(filtru("text", "punct__titlu")).select_related(
            "proces_verbal__sedinta").order_by("-pk")[:MAX_GASITE]],
        *[_document(d) for d in Document.objects.filter(filtru("titlu", "descriere")).order_by("-creat_la")[:MAX_GASITE]],
        *[_consultare(c) for c in Consultare.objects.filter(filtru("titlu", "descriere")).order_by("-creat_la")[:MAX_GASITE]],
        *[_eveniment(e) for e in EvenimentTehnic.objects.filter(filtru("titlu", "descriere")).order_by("-data")[:MAX_GASITE]]]
    return "\n".join(rez[:2 * MAX_GASITE]) or "Nothing found. Try fewer words or another form of the word."

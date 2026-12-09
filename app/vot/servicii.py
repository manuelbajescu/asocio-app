"""Operațiile votului: deschidere, vot din aplicație (cu cod), consemnare în sală, închidere."""
import json

from django.db import transaction
from django.utils import timezone

from asociatie.audit import jurnal
from sedinte.models import Participant, PunctOrdineZi, Sedinta
from verificare import servicii as verificare
from verificare.models import sha256

from . import numarare
from .models import Vot, VotPunct


class EroareVot(Exception):
    """Mesajul e pentru utilizator."""


def numar_punct(punct: PunctOrdineZi) -> int:
    ids = list(punct.sedinta.puncte_acceptate().order_by("ordine", "pk").values_list("pk", flat=True))
    return ids.index(punct.pk) + 1 if punct.pk in ids else 0


def _numarare_implicita(s: Sedinta):
    if not s.este_ag:
        return VotPunct.Numarare.MEMBRI
    return s.regula_cvorum  # numar / cota / ambele


# --- Deschidere și închidere ---------------------------------------------------------------

def deschide(request, punct: PunctOrdineZi) -> VotPunct:
    s = punct.sedinta
    if s.stare != Sedinta.Stare.IN_DESFASURARE:
        raise EroareVot("Votul se deschide doar în timpul ședinței, după check-in.")
    if punct.tip != PunctOrdineZi.Tip.VOT or punct.stare != PunctOrdineZi.Stare.ACCEPTAT:
        raise EroareVot("Punctul nu e supus votului.")
    if hasattr(punct, "vot"):
        raise EroareVot("Votul pe acest punct a fost deja deschis.")
    vp = VotPunct.objects.create(punct=punct, majoritate=punct.majoritate or "simpla",
                                 numarare=_numarare_implicita(s), deschis_de=request.user)
    jurnal(request, "vot_deschis", f"Vot deschis la punctul {numar_punct(punct)} „{punct.titlu}” ({s})")
    return vp


def inchide(request, vp: VotPunct) -> numarare.Rezultat:
    with transaction.atomic():
        vp = VotPunct.objects.select_for_update().get(pk=vp.pk)
        if vp.inchis:
            return numarare.calculeaza(vp)
        rez = numarare.calculeaza(vp)
        vp.rezultat = rez.to_dict()
        vp.adoptat = rez.adoptat
        vp.amprenta = vp.calculeaza_amprenta()
        vp.stare = VotPunct.Stare.INCHIS
        vp.inchis_la = timezone.now()
        vp.inchis_de = request.user if request.user.is_authenticated else None
        vp.save()
        pt = vp.punct
        jurnal(request, "vot_inchis",
               f"Vot închis la punctul {numar_punct(pt)} „{pt.titlu}”: {rez.text}. "
               f"{'Propunere adoptată' if rez.adoptat else 'Propunere neadoptată'} (calcul orientativ). "
               f"Amprenta voturilor: {vp.amprenta[:16]}…")
    return rez


def inchide_toate(request, s: Sedinta):
    for vp in VotPunct.objects.filter(punct__sedinta=s, stare=VotPunct.Stare.DESCHIS):
        inchide(request, vp)


def verifica_amprente():
    """Recalculează amprenta fiecărui vot închis. Întoarce (numar_verificate, lista_de_probleme)."""
    probleme, n = [], 0
    for vp in VotPunct.objects.filter(stare=VotPunct.Stare.INCHIS).select_related("punct"):
        n += 1
        if vp.calculeaza_amprenta() != vp.amprenta:
            probleme.append(f"Votul de la „{vp.punct.titlu}” (nr. {vp.pk}): voturile au fost modificate după închidere.")
    return n, probleme


def _inlocuieste(vechi, acum, creeaza=True, **campuri):
    """Anulează votul vechi (dacă există) și creează votul nou, cu legătură între ele. Rândurile nu se modifică
    altfel: istoricul rămâne întreg."""
    if vechi is not None:
        vechi.anulat_la = acum
        vechi.save(update_fields=["anulat_la"])
    nou = Vot.objects.create(**campuri) if creeaza else None
    if vechi is not None and nou is not None:
        vechi.inlocuit_de = nou
        vechi.save(update_fields=["inlocuit_de"])
    return nou


# --- Votul din aplicație ------------------------------------------------------------------

def apartamente_votant(vp: VotPunct, participant: Participant):
    if not vp.punct.sedinta.este_ag:
        return []
    return list(participant.apartamente.all().order_by("numar_sortare", "numar"))


def poate_vota(vp: VotPunct, participant: Participant):
    """(True, "") sau (False, motivul pentru utilizator)."""
    if participant is None:
        return False, "Nu ești în lista celor convocați la această ședință."
    if not participant.cu_drept_de_vot:
        return False, "Nu ai drept de vot la această ședință."
    if not vp.deschis:
        return False, "Votul pe acest punct s-a închis."
    if not participant.prezenta:
        return False, ("Pentru a vota, trebuie să fii înregistrat prezent la ședință (în sală sau online). "
                       "Anunță secretarul ședinței.")
    if participant.prezenta == Participant.Prezenta.REPREZENTANT:
        return False, "Ai trimis un reprezentant: votul lui îl consemnează secretarul ședinței."
    for v in alte_voturi_pe_apartamente(vp, participant):
        return False, (f"Pentru ap. {v.apartament.numar} a votat deja {v.participant.persoana} "
                       "(coproprietarii au un singur vot pe apartament).")
    return True, ""


def alte_voturi_pe_apartamente(vp, participant):
    """Voturile valabile date din aplicație de un coproprietar pentru apartamentele mele."""
    aps = apartamente_votant(vp, participant)
    return list(vp.voturi_valabile().filter(apartament__in=aps, cale=Vot.Cale.APLICATIE)
                .exclude(participant=participant).select_related("apartament", "participant__persoana"))


def votul_meu(vp: VotPunct, participant: Participant):
    if participant is None:
        return None
    return vp.voturi_valabile().filter(participant=participant).select_related("verificare").first()


def hash_vot(vp: VotPunct, participant: Participant, optiune: str) -> str:
    pt = vp.punct
    return sha256(json.dumps({
        "vot_punct": vp.pk, "punct": pt.titlu, "descriere": pt.descriere, "majoritate": vp.majoritate,
        "participant": participant.pk, "persoana": participant.persoana_id, "optiune": optiune,
        "apartamente": [a.numar for a in apartamente_votant(vp, participant)],
    }, sort_keys=True, ensure_ascii=False))


def descriere_vot(vp: VotPunct, participant: Participant, optiune: str) -> str:
    """Textul scurt din mesajul cu cod, ex. „votul Pentru la pct. 2 Reabilitarea acoperișului (ap. 14)”."""
    pt = vp.punct
    eticheta = Vot.Optiune(optiune).label
    aps = apartamente_votant(vp, participant)
    pentru = f" (ap. {', '.join(a.numar for a in aps)})" if aps else ""
    return f"votul {eticheta} la pct. {numar_punct(pt)} {pt.titlu[:60]}{pentru}"


def voteaza(request, vp: VotPunct, participant: Participant, optiune: str, v_verificare, hash_continut: str):
    """Înregistrează votul din aplicație, după verificarea cu cod. Înlocuiește votul anterior al aceleiași persoane."""
    if optiune not in Vot.Optiune.values:
        raise EroareVot("Alege o opțiune.")
    with transaction.atomic():
        vp = VotPunct.objects.select_for_update().get(pk=vp.pk)
        participant = Participant.objects.select_related("persoana").get(pk=participant.pk)
        ok, motiv = poate_vota(vp, participant)
        if not ok:
            raise EroareVot(motiv)
        verificare.foloseste(v_verificare)
        acum = timezone.now()
        unitati = apartamente_votant(vp, participant) or [None]
        vechi_text = []
        user = request.user if request.user.is_authenticated else None
        for a in unitati:
            q = vp.voturi_valabile()
            vechi = q.filter(apartament=a).first() if a else q.filter(participant=participant, apartament=None).first()
            _inlocuieste(vechi, acum, vot_punct=vp, participant=participant, apartament=a,
                         cota=(a.cota_parte or 0) if a else 0, optiune=optiune, cale=Vot.Cale.APLICATIE,
                         prezenta=participant.prezenta, verificare=v_verificare, hash_continut=hash_continut,
                         inregistrat_la=acum, inregistrat_de=user)
            if vechi is not None:
                vechi_text.append(vechi.get_optiune_display())
        pt = vp.punct
        text = (f"{participant.persoana.nume_complet} a votat „{Vot.Optiune(optiune).label}” la punctul "
                f"{numar_punct(pt)} „{pt.titlu}”"
                + (f" pentru ap. {', '.join(a.numar for a in unitati if a)}" if unitati[0] else "")
                + f", din aplicație, verificat cu cod pe {v_verificare.get_canal_display()} · dovada nr. "
                f"{v_verificare.nr_lant}")
        if vechi_text:
            text += f" (a schimbat votul; anterior: {vechi_text[0]})"
        jurnal(request, "vot", text, persoana=participant.persoana)
    return vp.voturi_valabile().filter(participant=participant).first()


# --- Lista voturilor unei ședințe ---------------------------------------------------------------

def puncte_cu_vot(s: Sedinta, participant=None):
    """Rândurile pentru lista de voturi a ședinței (tabul „Vot” și pagina proprietarului)."""
    rez = []
    voturi = {vp.punct_id: vp for vp in VotPunct.objects.filter(punct__sedinta=s)}
    lista_unitati = None
    for i, pt in enumerate(s.puncte_acceptate().order_by("ordine", "pk"), 1):
        if pt.tip != PunctOrdineZi.Tip.VOT:
            continue
        vp = voturi.get(pt.pk)
        r = {"pt": pt, "nr": i, "vp": vp, "rez": None, "al_meu": None}
        if vp:
            if vp.deschis and lista_unitati is None:
                lista_unitati = numarare.unitati(s)
            r["rez"] = numarare.calculeaza(vp, lista_unitati)
            r["al_meu"] = votul_meu(vp, participant)
        rez.append(r)
    return rez



# --- Consemnarea în sală ----------------------------------------------------------------------

def consemneaza(request, vp: VotPunct, cheie: str, optiune: str):
    """Votul din sală (sau prin reprezentant), consemnat de conducere pentru o unitate de vot.

    `optiune` gol șterge consemnarea. Un vot dat din aplicație, cu cod, nu poate fi suprascris.
    """
    if optiune and optiune not in Vot.Optiune.values:
        raise EroareVot("Opțiune necunoscută.")
    with transaction.atomic():
        vp = VotPunct.objects.select_for_update().get(pk=vp.pk)
        if not vp.deschis:
            raise EroareVot("Votul pe acest punct s-a închis.")
        u = next((x for x in numarare.unitati(vp.punct.sedinta) if x["cheie"] == cheie), None)
        if u is None:
            raise EroareVot("Unitatea de vot nu există.")
        if not u["prezent"]:
            raise EroareVot(f"{u['eticheta']} nu e înregistrat prezent. Bifează întâi prezența.")
        a = u["apartament"]
        q = vp.voturi_valabile()
        vechi = q.filter(apartament=a).first() if a else q.filter(participant=u["participanti"][0], apartament=None).first()
        if vechi and vechi.cale == Vot.Cale.APLICATIE:
            raise EroareVot(f"{u['eticheta']} a votat deja din aplicație, cu cod. Votul acela nu se poate schimba "
                            "de conducere.")
        prezent = next(p for p in u["participanti"] if p.prezenta)
        acum = timezone.now()
        cale = Vot.Cale.REPREZENTANT if prezent.prezenta == Participant.Prezenta.REPREZENTANT else Vot.Cale.SALA
        nou = _inlocuieste(vechi, acum, creeaza=bool(optiune), vot_punct=vp, participant=prezent, apartament=a,
                           cota=u["cota"], optiune=optiune, cale=cale, prezenta=prezent.prezenta,
                           inregistrat_la=acum, inregistrat_de=request.user)
        pt = vp.punct
        if optiune:
            text = (f"Consemnat de conducere: {u['eticheta']} ({prezent.persoana.nume_complet}"
                    + (f", prin reprezentant {prezent.reprezentant}" if nou.cale == Vot.Cale.REPREZENTANT else "")
                    + f") a votat „{Vot.Optiune(optiune).label}” la punctul {numar_punct(pt)} „{pt.titlu}”")
            if vechi:
                text += f" (corectat; anterior: {vechi.get_optiune_display()})"
        else:
            text = f"Anulată consemnarea votului pentru {u['eticheta']} la punctul {numar_punct(pt)} „{pt.titlu}”"
        jurnal(request, "vot_consemnat", text, persoana=prezent.persoana)
    return nou

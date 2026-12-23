"""Operations of the meetings module: notice, electronic sending, attendance, closing, minutes."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone, translation
from django.utils.formats import date_format
from django.utils.translation import gettext as _

from accounts.notify import SEMNATURA, trimite
from core import limba
from accounts.sms import fara_diacritice  # noqa: F401 - also used by documente, verificare
from asociatie.audit import jurnal
from asociatie.models import Asociatie, Mandat, Persoana, Proprietate
from registre.models import Inregistrare

from . import cvorum, reguli
from .models import ConvocareElectronica, Hotarare, Participant, ProcesVerbal, PunctOrdineZi, Sedinta

ZILE = ["luni", "marți", "miercuri", "joi", "vineri", "sâmbătă", "duminică"]
LUNI = ["ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august", "septembrie",
        "octombrie", "noiembrie", "decembrie"]


def data_lunga(dt, cu_ora=True):
    """"joi, 18 decembrie 2026, ora 19:00" in Romanian; "Thursday, 18 December 2026, at 19:00" in English."""
    dt = timezone.localtime(dt)
    if translation.get_language() == "en":
        text = date_format(dt, "l, j F Y")
        return f"{text}, at {dt:%H:%M}" if cu_ora else text
    text = f"{ZILE[dt.weekday()]}, {dt.day} {LUNI[dt.month - 1]} {dt.year}"
    return f"{text}, ora {dt:%H:%M}" if cu_ora else text


def loc_si_forma(s: Sedinta) -> str:
    loc = s.locatie or ("online" if s.online and not s.fizic else _("locul va fi anunțat"))
    if s.fizic and s.online:
        return _("{loc}, și online").format(loc=loc)
    return loc


# --- Notice --------------------------------------------------------------------

def _participanti_ag():
    proprietati = (Proprietate.objects.filter(Proprietate.Q_ACTIVA)
                   .select_related("persoana", "apartament").order_by("apartament__numar_sortare"))
    rez = {}
    for pr in proprietati:
        r = rez.setdefault(pr.persoana_id, {"persoana": pr.persoana, "apartamente": [], "calitate": pr.get_tip_display()})
        r["apartamente"].append(pr.apartament)
    return rez.values()


def _participanti_comitet():
    rez = {}
    for m in Mandat.objects.filter(Mandat.Q_ACTIV).select_related("persoana").order_by("rol"):
        cu_vot = m.rol in (Mandat.Rol.PRESEDINTE, Mandat.Rol.COMITET)
        r = rez.get(m.persoana_id)
        if r is None or (cu_vot and not r["cu_drept_de_vot"]):
            rez[m.persoana_id] = {"persoana": m.persoana, "apartamente": [], "calitate": m.get_rol_display(),
                                  "cu_drept_de_vot": cu_vot}
    return rez.values()


def sincronizeaza_participanti(s: Sedinta):
    """Fix the list of people convened. Adds new owners; never removes anyone already convened."""
    with translation.override(settings.LANGUAGE_CODE):  # "calitate" is printed on the official attendance list
        return _sincronizeaza_participanti(s)


def _sincronizeaza_participanti(s: Sedinta):
    existenti = set(s.participanti.values_list("persoana_id", flat=True))
    lista = _participanti_ag() if s.este_ag else _participanti_comitet()
    noi = 0
    for r in lista:
        if r["persoana"].pk in existenti:
            continue
        p = Participant.objects.create(sedinta=s, persoana=r["persoana"], calitate=r["calitate"],
                                       cu_drept_de_vot=r.get("cu_drept_de_vot", True))
        p.apartamente.set(r["apartamente"])
        noi += 1
    return noi


def avertizari_convocare(s: Sedinta, cand=None):
    """Warnings (not blocks) before convening."""
    cand = cand or timezone.now()
    rez = []
    termen = reguli.TERMEN_CONVOCARE_ZILE.get(s.tip, 0)
    zile = (timezone.localtime(s.data_ora).date() - timezone.localtime(cand).date()).days
    if s.data_ora <= cand:
        rez.append(_("Data ședinței e în trecut."))
    elif termen and zile < termen:
        rez.append(_("Ședința e peste {zile} zile, iar termenul configurat pentru convocare e de {termen} zile. "
                     "Verifică termenul cu juristul asociației înainte de a continua.").format(zile=zile, termen=termen))
    if not s.puncte_acceptate().exists():
        rez.append(_("Ordinea de zi e goală."))
    if s.online and not s.link_online:
        rez.append(_("Ședința are participare online, dar linkul nu e completat încă."))
    if s.fizic and not s.locatie:
        rez.append(_("Locul ședinței nu e completat."))
    return rez


def convoaca(request, s: Sedinta, trimite_electronic=True):
    with transaction.atomic():
        s.stare = Sedinta.Stare.CONVOCATA
        s.convocata_la = timezone.now()
        s.convocata_de = request.user
        s.save()
        n = sincronizeaza_participanti(s)
        jurnal(request, "sedinta_convocata", f"Convocată: {s} ({n} persoane în tabelul nominal convocator)")
    rez = trimite_convocari(request, s) if trimite_electronic else None
    return n, rez


def _text_email(s: Sedinta, p: Participant, link: str, nume_asoc: str, reamintire=False) -> str:
    """The notice email, in the active language (the recipient's, see _trimite_pe_canal)."""
    puncte = "\n".join(f"{i}. {pt.titlu}" for i, pt in enumerate(s.puncte_acceptate(), 1)) or _("(urmează)")
    forma = ""
    if s.online:
        forma = "\n" + _("Poți participa și online: linkul îl găsești în aplicație, la pagina ședinței.") + "\n"
    tip = s.get_tip_display().lower()
    if reamintire:
        inceput = (_("Îți reamintim că ești convocat(ă) la {tip} a {asociatie}. "
                     "Nu ai confirmat încă în aplicație că ai primit convocarea.").format(tip=tip, asociatie=nume_asoc))
    else:
        inceput = _("Ești convocat(ă) la {tip} a {asociatie}.").format(tip=tip, asociatie=nume_asoc)
    data = data_lunga(s.data_ora)
    return (
        _("Bună ziua, {prenume},").format(prenume=p.persoana.prenume) + "\n\n"
        + inceput + "\n\n"
        + _("Data și ora: {data}").format(data=data) + "\n"
        + _("Locul: {loc}").format(loc=loc_si_forma(s)) + f"\n{forma}\n"
        + _("Ordinea de zi:") + f"\n{puncte}\n\n"
        + _("Citește convocarea completă (ordinea de zi, documentele, cum participi):") + f"\n{link}\n\n"
        + _("Pe aceeași pagină apasă „Am luat la cunoștință”, ca să știm că ai primit-o. "
            "Confirmarea se poate face până la începerea ședinței ({data}).").format(data=data) + "\n\n"
        + _("Primești acest mesaj pe e-mail pentru că ți-ai dat acordul scris pentru acest canal. "
            "Îl poți retrage oricând din profilul tău Asocio. Convocarea este afișată și la avizierul blocului.")
        + f"\n\n{SEMNATURA}"
    )


def _text_sms(s: Sedinta, link: str, nume_asoc: str, reamintire=False) -> str:
    """SMS text without diacritics (GSM 7-bit), in the active language."""
    dt = timezone.localtime(s.data_ora)
    model = (_("{asociatie}: reamintire convocare {tip}, {data} ora {ora}, {loc}. Citeste convocarea si confirma: {link}")
             if reamintire else
             _("{asociatie}: convocare {tip}, {data} ora {ora}, {loc}. Citeste convocarea si confirma: {link}"))
    text = model.format(asociatie=nume_asoc, tip=s.tip_scurt, data=f"{dt:%d.%m.%Y}", ora=f"{dt:%H:%M}",
                        loc=loc_si_forma(s), link=link)
    return fara_diacritice(text)


def _trimite_pe_canal(p: Participant, canal, acord, nume_asoc, reamintire=False):
    s = p.sedinta
    conv, token = ConvocareElectronica.creeaza(participant=p, canal=canal, contact=acord.contact, acord=acord,
                                               reamintire=reamintire)
    link = f"{settings.ASOCIO_BASE_URL.rstrip('/')}/c/{token}/"
    with limba.pentru_persoana(p.persoana):
        if canal == "email":
            model = _("Reamintire: convocare: {tip}, {data}") if reamintire else _("Convocare: {tip}, {data}")
            m = trimite("email", acord.contact, _text_email(s, p, link, nume_asoc, reamintire),
                        subiect=model.format(tip=s.get_tip_display(), data=data_lunga(s.data_ora, cu_ora=False)),
                        scop="reamintire_convocare" if reamintire else "convocare", persoana=p.persoana)
        else:
            m = trimite("sms", acord.contact, _text_sms(s, link, nume_asoc, reamintire),
                        scop="reamintire_convocare" if reamintire else "convocare", persoana=p.persoana)
    conv.mesaj = m
    conv.save(update_fields=["mesaj"])
    return m.stare != "eroare"


def trimite_convocari(request, s: Sedinta) -> dict:
    """Send the notice by email / SMS to those with active consent on that channel, once per channel.

    Retries only failed sends and channels with new consent. Returns the counts.
    """
    nume_asoc = Asociatie.curenta().denumire
    rez = {"email": 0, "sms": 0, "erori": 0, "fara_acord": 0}
    for p in s.participanti.select_related("persoana", "sedinta").prefetch_related("convocari__mesaj"):
        trimise = {c.canal for c in p.convocari.all() if not c.esuata and not c.reamintire}
        are_acord = False
        for canal in ("email", "sms"):
            acord = p.persoana.acord_activ(canal)
            if not acord:
                continue
            are_acord = True
            if canal in trimise:
                continue
            if _trimite_pe_canal(p, canal, acord, nume_asoc):
                rez[canal] += 1
            else:
                rez["erori"] += 1
        if not are_acord:
            rez["fara_acord"] += 1
    if rez["email"] or rez["sms"] or rez["erori"]:
        jurnal(request, "convocare_trimisa",
               f"Convocare electronică pentru {s}: {rez['email']} e-mail, {rez['sms']} SMS"
               + (f", {rez['erori']} erori" if rez["erori"] else ""))
    return rez


REAMINTIRE_PAUZA = timedelta(hours=20)


def poate_reaminti(s: Sedinta, cand=None):
    """Reminders are sent while acknowledgement is open, at most once a day."""
    cand = cand or timezone.now()
    return s.confirmare_deschisa and (s.reamintire_la is None or cand - s.reamintire_la >= REAMINTIRE_PAUZA)


def trimite_reamintiri(request, s: Sedinta) -> dict:
    """Resend the notice link to those who haven't pressed "I acknowledge", on channels with consent.

    Those without consent receive nothing electronically: for them the signature on the signed notice list remains.
    """
    nume_asoc = Asociatie.curenta().denumire
    rez = {"email": 0, "sms": 0, "erori": 0, "persoane": 0, "fara_acord": 0}
    for p in s.participanti.filter(luat_la_cunostinta_la__isnull=True).select_related("persoana", "sedinta"):
        trimis = False
        acorduri = [(c, p.persoana.acord_activ(c)) for c in ("email", "sms")]
        if not any(a for _, a in acorduri):
            if not p.tabel_semnat_la:
                rez["fara_acord"] += 1
            continue
        for canal, acord in acorduri:
            if not acord:
                continue
            if _trimite_pe_canal(p, canal, acord, nume_asoc, reamintire=True):
                rez[canal] += 1
                trimis = True
            else:
                rez["erori"] += 1
        rez["persoane"] += trimis
    s.reamintire_la = timezone.now()
    s.save(update_fields=["reamintire_la"])
    jurnal(request, "convocare_reamintire",
           f"Reamintire pentru {s}: {rez['persoane']} persoane ({rez['email']} e-mail, {rez['sms']} SMS)"
           + (f", {rez['erori']} erori" if rez["erori"] else ""))
    return rez


def statistici_convocare(s: Sedinta) -> dict:
    conv = list(ConvocareElectronica.objects.filter(participant__sedinta=s, reamintire=False)
                .select_related("mesaj", "participant"))
    participanti = list(s.participanti.all())
    st = {}
    for canal in ("email", "sms"):
        c = [x for x in conv if x.canal == canal]
        bune = [x for x in c if not x.esuata]
        st[canal] = {"trimise": len(bune), "erori": len(c) - len(bune),
                     "livrate": sum(1 for x in bune if x.livrat_la),
                     "deschise": sum(1 for x in bune if x.deschis_la)}
    cu_conv = {x.participant_id for x in conv if not x.esuata}
    st["total"] = len(participanti)
    st["electronic"] = len(cu_conv)
    st["doar_afis"] = len(participanti) - len(cu_conv)
    st["deschise"] = len({x.participant_id for x in conv if x.deschis_la} | {p.pk for p in participanti if p.vazut_la})
    st["confirmate"] = sum(1 for p in participanti if p.luat_la_cunostinta_la)
    st["semnat_tabel"] = sum(1 for p in participanti if p.tabel_semnat_la)
    st["neconfirmate"] = st["total"] - st["confirmate"]
    # No acknowledgement in the app and no signature on the list: we have no proof they were informed.
    st["fara_dovada"] = sum(1 for p in participanti if not p.luat_la_cunostinta_la and not p.tabel_semnat_la)
    return st


def marcheaza_vazut(p: Participant):
    if p and not p.vazut_la:
        p.vazut_la = timezone.now()
        p.save(update_fields=["vazut_la"])


def ia_la_cunostinta(request, p: Participant, conv: ConvocareElectronica = None) -> bool:
    """Record "I acknowledge". Returns False if the deadline has passed (the meeting has started)."""
    if not p.sedinta.confirmare_deschisa:
        return False
    acum = timezone.now()
    if conv and not conv.confirmat_la:
        conv.confirmat_la = acum
        conv.deschis_la = conv.deschis_la or acum
        conv.save(update_fields=["confirmat_la", "deschis_la"])
    if not p.luat_la_cunostinta_la:
        p.luat_la_cunostinta_la = acum
        p.vazut_la = p.vazut_la or acum
        p.save(update_fields=["luat_la_cunostinta_la", "vazut_la"])
        jurnal(request, "convocare_confirmata",
               f"{p.persoana.nume_complet} a luat la cunoștință convocarea la {p.sedinta}"
               + (f" (prin linkul primit pe {conv.get_canal_display()})" if conv else ""), persoana=p.persoana)
    return True


# --- RSVP and attendance ------------------------------------------------------------

def inregistreaza_rsvp(request, p: Participant, rsvp, reprezentant="", imputernicire=None, in_numele=False):
    p.rsvp = rsvp
    p.rsvp_la = timezone.now()
    p.rsvp_inregistrat_de = request.user
    p.reprezentant = reprezentant if rsvp == Participant.Rsvp.REPREZENTANT else ""
    if imputernicire:
        p.imputernicire = imputernicire
    p.save()
    if not p.luat_la_cunostinta_la and not in_numele:
        ia_la_cunostinta(request, p)
    text = f"{p.persoana.nume_complet}: {p.get_rsvp_display().lower()} la {p.sedinta}"
    if p.reprezentant:
        text += f" (reprezentant: {p.reprezentant})"
    if in_numele:
        text += ", înregistrat de conducere"
    jurnal(request, "rsvp", text, persoana=p.persoana)


def inregistreaza_prezenta(request, p: Participant, prezenta):
    p.prezenta = prezenta or ""
    p.prezenta_la = timezone.now() if prezenta else None
    p.prezenta_inregistrata_de = request.user if prezenta else None
    p.save(update_fields=["prezenta", "prezenta_la", "prezenta_inregistrata_de"])
    jurnal(request, "prezenta",
           f"{p.persoana.nume_complet}: {p.get_prezenta_display().lower() if prezenta else 'prezență anulată'} "
           f"la {p.sedinta}", persoana=p.persoana)


def incepe(request, s: Sedinta):
    s.stare = Sedinta.Stare.IN_DESFASURARE
    s.inceputa_la = timezone.now()
    s.save(update_fields=["stare", "inceputa_la"])
    if not s.participanti.exists():
        sincronizeaza_participanti(s)
    jurnal(request, "sedinta_inceputa", f"A început: {s}. Prezența se înregistrează în aplicație.")


def vot_inchis(pt):
    """The item's frozen vote (voting module), if there was one."""
    from vot.models import VotPunct

    vp = VotPunct.objects.filter(punct=pt, stare=VotPunct.Stare.INCHIS).first()
    return vp


def incheie(request, s: Sedinta):
    from vot.servicii import inchide_toate

    inchide_toate(request, s)
    c = cvorum.calculeaza(s)
    s.stare = Sedinta.Stare.INCHEIATA
    s.incheiata_la = timezone.now()
    s.save(update_fields=["stare", "incheiata_la"])
    pv = ProcesVerbal.objects.filter(sedinta=s).first()
    if pv is None:
        pv = ProcesVerbal.objects.create(sedinta=s, continut=genereaza_continut_pv(s), redactat_de=request.user)
        tip = Hotarare.Tip.HOTARARE_AG if s.este_ag else Hotarare.Tip.DECIZIE_COMITET
        for pt in s.puncte_acceptate().filter(tip=PunctOrdineZi.Tip.VOT):
            vp = vot_inchis(pt)
            if vp is None:
                Hotarare.objects.create(proces_verbal=pv, punct=pt, tip=tip, text=f"Privind: {pt.titlu}. …")
            elif vp.adoptat:
                Hotarare.objects.create(proces_verbal=pv, punct=pt, tip=tip, text=f"Se aprobă: {pt.titlu}. …",
                                        rezultat_vot=vp.rezultat.get("text", "")[:300])
            # A rejected proposal doesn't become a decision: the result stays recorded in the minutes.
    jurnal(request, "sedinta_incheiata",
           f"S-a încheiat: {s}. Prezenți {c.prezenti} din {c.total}"
           + (f" apartamente ({c.procent_cota}% din cote-părți)" if s.este_ag else " membri") + ".")
    return pv


def anuleaza(request, s: Sedinta, motiv):
    s.stare = Sedinta.Stare.ANULATA
    s.anulata_la = timezone.now()
    s.motiv_anulare = motiv[:300]
    s.save(update_fields=["stare", "anulata_la", "motiv_anulare"])
    jurnal(request, "sedinta_anulata", f"Anulată: {s}. Motiv: {motiv}")


# --- Preparation --------------------------------------------------------------

def creeaza(request, form) -> Sedinta:
    """A new draft meeting from the validated SedintaForm."""
    s = form.save(commit=False)
    s.creata_de = request.user
    s.save()
    jurnal(request, "sedinta_creata", f"Ședință nouă (ciornă): {s}")
    return s


def salveaza_punct(request, s: Sedinta, form, nou: bool) -> PunctOrdineZi:
    pt = form.save(commit=False)
    pt.sedinta = s
    if nou:
        pt.ordine = (s.puncte.aggregate(m=Max("ordine"))["m"] or 0) + 1
    pt.save()
    jurnal(request, "ordine_de_zi", f"{'Adăugat' if nou else 'Modificat'} pe ordinea de zi a ședinței {s}: {pt.titlu}")
    return pt


# --- Minutes ------------------------------------------------------------------

def genereaza_continut_pv(s: Sedinta, discutii: dict | None = None, alte: str = "") -> str:
    """Draft minutes text: an official document, always in Romanian. `discutii` (item pk → text) replaces the
    secretary's notes where given; `alte` is what was discussed besides the agenda."""
    with translation.override(settings.LANGUAGE_CODE):
        return _genereaza_continut_pv(s, discutii or {}, alte)


def _genereaza_continut_pv(s: Sedinta, discutii: dict, alte: str) -> str:
    a = Asociatie.curenta()
    c = cvorum.calculeaza(s)
    st = statistici_convocare(s)
    prezenti = s.participanti.exclude(prezenta="").count()
    organ = "Adunarea generală a proprietarilor" if s.este_ag else "Comitetul executiv"
    rand = [
        "PROCES-VERBAL",
        f"al ședinței — {s.get_tip_display().lower()}",
        "",
        f"{a.denumire}" + (f", {a.adresa}" if a.adresa else "") + (f", {a.localitate}" if a.localitate else ""),
        f"Data: {data_lunga(s.data_ora)}",
        f"Locul: {loc_si_forma(s)}",
        "",
        "1. Convocarea",
    ]
    if s.este_ag:
        afis = (f"afiș la avizier din {s.afis_afisat_la:%d.%m.%Y}" if s.afis_afisat_la else "afiș la avizier")
        rand.append(f"Convocarea a fost făcută prin {afis} și tabel nominal convocator "
                    f"({st['semnat_tabel']} semnături consemnate)"
                    + (f", iar {st['electronic']} proprietari au primit-o și pe e-mail sau SMS, pe baza acordului "
                       "lor scris" if st["electronic"] else "") + ".")
    else:
        rand.append(f"Au fost convocați {st['total']} membri ai conducerii.")
    rand += ["", "2. Prezența și cvorumul"]
    if s.este_ag:
        rand.append(f"Au fost prezenți, personal sau prin reprezentant, {prezenti} proprietari, pentru "
                    f"{c.prezenti} din {c.total} apartamente, reprezentând {c.procent_cota}% din cotele-părți "
                    "indivize. Lista de prezență este anexată.")
    else:
        rand.append(f"Au fost prezenți {c.prezenti} din {c.total} membri cu drept de vot. "
                    "Lista de prezență este anexată.")
    rand.append(f"Regula de cvorum configurată: {c.descriere_regula} "
                f"Calcul: {'întrunit' if c.intrunit else 'neîntrunit'}. [De confirmat de președintele de ședință.]")
    rand += ["", "3. Ordinea de zi"]
    puncte = list(s.puncte_acceptate())
    for i, pt in enumerate(puncte, 1):
        rand.append(f"{i}. {pt.titlu}")
    rand += ["", "4. Desfășurarea ședinței"]
    for i, pt in enumerate(puncte, 1):
        rand.append(f"Punctul {i}. {pt.titlu}")
        rand.append((discutii.get(pt.pk) or pt.note_secretar).strip() or "[Discuțiile și propunerile, pe scurt.]")
        if pt.tip == PunctOrdineZi.Tip.VOT:
            vp = vot_inchis(pt)
            if vp is None:
                rand.append("[Rezultatul votului și textul hotărârii se completează mai jos, la hotărâri.]")
            else:
                rand.append(f"Rezultatul votului, numărat în aplicație ({vp.get_numarare_display()}): "
                            f"{vp.rezultat.get('text', '')}. "
                            + ("Propunerea a fost adoptată." if vp.adoptat else
                               "Propunerea nu a întrunit majoritatea necesară.")
                            + " [Calcul orientativ, de confirmat de președintele de ședință.]")
        rand.append("")
    if alte.strip():
        rand += ["Alte discuții", alte.strip(), ""]
    rand += [
        f"{organ} a adoptat hotărârile consemnate în secțiunea „Hotărâri” a acestui proces-verbal."
        if s.este_ag else "Comitetul executiv a adoptat deciziile consemnate în secțiunea „Decizii”.",
        "",
        "Președinte de ședință: ____________________    Secretar: ____________________",
    ]
    return "\n".join(rand)


def publica_pv(request, pv: ProcesVerbal):
    s = pv.sedinta
    with transaction.atomic():
        for h in pv.hotarari.select_for_update().filter(numar__isnull=True).order_by("pk"):
            ultim = Hotarare.objects.filter(tip=h.tip).aggregate(m=Max("numar"))["m"] or 0
            h.numar = ultim + 1
            h.save(update_fields=["numar"])
        pv.stare = ProcesVerbal.Stare.PUBLICAT
        pv.publicat_la = timezone.now()
        pv.publicat_de = request.user
        pv.save()
        with translation.override(settings.LANGUAGE_CODE):  # register entry: official, in Romanian
            obiect = (f"Procesul-verbal al ședinței: {s.get_tip_display().lower()} din "
                      f"{timezone.localtime(s.data_ora):%d.%m.%Y}")
        inr = Inregistrare.adauga(
            Inregistrare.Registru.PROCESE_VERBALE, proces_verbal=pv, inregistrat_de=request.user, obiect=obiect,
        )
    jurnal(request, "pv_publicat", f"Procesul-verbal al ședinței {s} a fost publicat și înregistrat în "
                                   f"registrul unic de procese-verbale cu nr. {inr.numar}")
    return inr


def persoane_neconvocate(s: Sedinta):
    """Current owners not in the list of people convened (e.g. added after the notice)."""
    if not s.este_ag:
        return Persoana.objects.none()
    return Persoana.proprietari_actuali().exclude(pk__in=s.participanti.values("persoana"))


# --- Handwritten signatures (attendance list, minutes) --------------------------------

SCOP_PREZENTA = "prezenta_semnatura"
SCOP_PV = "pv_semnatura"
CALITATI_PV = [("presedinte", "președintele asociației"), ("comitet", "membru în comitetul executiv"),
               ("cenzor", "cenzor")]


def args_prezenta(p: Participant) -> dict:
    """Arguments for verificare.flux.pas when a participant signs the attendance list."""
    from verificare.models import sha256

    s = p.sedinta
    data = timezone.localtime(s.data_ora)
    ap = f", ap. {p.lista_apartamente()}" if p.lista_apartamente() else ""
    return {"scop": SCOP_PREZENTA, "obiect": f"prezenta:{p.pk}",
            "descriere": f"Semnez lista de prezență: {s.tip_scurt} din {data:%d.%m.%Y}{ap}",
            "hash_continut": sha256(p.continut_prezenta()), "bifa_obligatorie": True, "semnatura": True}


def semneaza_prezenta(request, p: Participant, vf, png):
    from verificare import servicii as verificare

    with transaction.atomic():
        p = Participant.objects.select_for_update().get(pk=p.pk)
        if p.semnatura_prezenta_id:
            return p
        verificare.foloseste(vf)
        verificare.salveaza_semnatura(vf, png)
        p.semnatura_prezenta = vf
        p.save(update_fields=["semnatura_prezenta"])
        jurnal(request, "prezenta",
               f"{p.persoana.nume_complet} a semnat olograf lista de prezență la {p.sedinta}, verificat cu cod pe "
               f"{vf.get_canal_display()} · dovada nr. {vf.nr_lant}", persoana=p.persoana)
    return p


def calitate_pv(persoana) -> str:
    """The signatory's role on the minutes, in Romanian (official document), or "" if they can't sign."""
    roluri = set(persoana.mandate_active().values_list("rol", flat=True)) if persoana else set()
    return next((eticheta for rol, eticheta in CALITATI_PV if rol in roluri), "")


def args_pv(pv: ProcesVerbal) -> dict:
    s = pv.sedinta
    return {"scop": SCOP_PV, "obiect": f"pv:{pv.pk}",
            "descriere": f"Semnez procesul-verbal: {s.tip_scurt} din {timezone.localtime(s.data_ora):%d.%m.%Y}",
            "hash_continut": pv.amprenta(), "bifa_obligatorie": True, "semnatura": True}


def semneaza_pv(request, pv: ProcesVerbal, persoana, vf, png):
    from verificare import servicii as verificare
    from .models import SemnaturaPV

    with transaction.atomic():
        existenta = SemnaturaPV.objects.select_for_update().filter(proces_verbal=pv, persoana=persoana).first()
        if existenta:
            return existenta
        verificare.foloseste(vf)
        verificare.salveaza_semnatura(vf, png)
        sem = SemnaturaPV.objects.create(proces_verbal=pv, persoana=persoana, calitate=calitate_pv(persoana),
                                         verificare=vf, semnat_la=vf.verificata_la)
        jurnal(request, "pv", f"{persoana.nume_complet} ({sem.calitate}) a semnat olograf procesul-verbal "
                              f"al ședinței {pv.sedinta}, verificat cu cod · dovada nr. {vf.nr_lant}", persoana=persoana)
    return sem


def semnatura_valida(vf, hash_continut) -> bool:
    """The signature image is intact and is the one the code was bound to, for this exact content."""
    from verificare.semnatura import hash_cu_semnatura

    sem = getattr(vf, "semnatura", None) if vf else None
    return bool(sem and sem.integra and vf.hash_continut == hash_cu_semnatura(hash_continut, sem.sha256))

"""The module's operations, used by views, commands and the demo reset."""
import csv
import io
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts.models import Invitatie
from accounts.notify import SEMNATURA, trimite, trimite_invitatie
from accounts.telefon import normalizeaza, valid
from core import limba

from . import permisiuni
from .audit import jurnal
from .models import AcordComunicare, Apartament, Asociatie, CodConfirmare, Mandat, Persoana, Proprietate, Scara
from .texte import VERSIUNE_CURENTA, text_acord


# --- Invitations ---------------------------------------------------------------

def poate_fi_invitata(p: Persoana) -> bool:
    return bool(p.email or p.telefon) and p.stare_inrolare[0] != "inrolat"


def invita(request, p: Persoana, canal=None):
    """Create a new invitation (cancelling old ones) and send it. Returns (invitation, token, message)."""
    canal = canal or ("email" if p.email else "sms")
    if canal == "email" and not p.email or canal == "sms" and not p.telefon:
        raise ValueError(_("Persoana nu are contact pe acest canal."))
    p.invitatii.filter(folosita_la__isnull=True, expira_la__gt=timezone.now()).update(expira_la=timezone.now())
    ap = p.proprietati_active().first()
    rol = permisiuni.PRESEDINTE if p.mandate_active().filter(rol="presedinte").exists() else permisiuni.PROPRIETAR
    inv, token = Invitatie.creeaza(
        persoana=p, nume=p.nume_complet, email=p.email, telefon=p.telefon, canal=canal, rol=rol,
        apartament=ap.apartament.numar if ap else "",
        creata_de=request.user if request and request.user.is_authenticated else None,
    )
    m = trimite_invitatie(inv, token)
    jurnal(request, "invitatie", f"Invitație de înrolare trimisă pe {inv.get_canal_display()} către "
           f"{p.nume_complet} ({m.get_stare_display().lower()})", persoana=p)
    return inv, token, m


# --- Contacts ------------------------------------------------------------------

def actualizeaza_contact(request, p: Persoana, email: str, telefon: str):
    """Change the contact. Consent on a channel whose contact changes is withdrawn (6.2 point 6).

    The contact is also the account's login and the place where one-time codes and reset links go. So when
    someone else (the president) changes the contact of an active account, the old contacts are told, and
    the new contact is quarantined for CONTACT_CHANGE_QUARANTINE_HOURS: no codes for votes or
    acknowledgements and no password reset links there. Without this, whoever edits the records could take
    over the account and produce "verified" evidence in the owner's name.
    """
    vechi = {"email": p.email, "sms": p.telefon}
    nou = {"email": email.strip().lower(), "sms": normalizeaza(telefon)}
    schimbate = [c for c in ("email", "sms") if vechi[c] != nou[c]]
    de_altcineva = bool(schimbate) and p.utilizator_id is not None and not (
        request is not None and request.user.is_authenticated and request.user.pk == p.utilizator_id)
    p.email, p.telefon = nou["email"], nou["sms"]
    campuri = ["email", "telefon"]
    if de_altcineva:
        p.contact_schimbat_la = timezone.now()
        campuri.append("contact_schimbat_la")
    p.save(update_fields=campuri)
    if de_altcineva:
        _anunta_schimbarea_contactului(request, p, vechi, schimbate)
    for canal in ("email", "sms"):
        if vechi[canal] != nou[canal]:
            acord = p.acord_activ(canal)
            if acord:
                retrage(request, acord, "Contactul s-a schimbat; noul contact trebuie confirmat din nou.")
            jurnal(request, "contact", f"Contact {canal} schimbat pentru {p.nume_complet}: "
                   f"„{vechi[canal] or '–'}” → „{nou[canal] or '–'}”", persoana=p)
    u = p.utilizator
    if u:
        u.email, u.telefon = p.email or None, p.telefon or None
        u.first_name, u.last_name = p.prenume, p.nume
        u.save(update_fields=["email", "telefon", "first_name", "last_name"])


def salveaza_persoana(request, form, vechi):
    """Save a validated PersoanaForm; `vechi` is the (email, phone) before it. The contact goes through
    actualizeaza_contact, which handles consents, account and audit."""
    email, telefon = form.cleaned_data["email"], form.cleaned_data["telefon"]
    p = form.save(commit=False)
    p.email, p.telefon = vechi
    p.save()
    actualizeaza_contact(request, p, email, telefon)


def _anunta_schimbarea_contactului(request, p: Persoana, vechi: dict, schimbate: list):
    """Tell the person, on every old contact, that someone else changed their contact."""
    cine = str(request.user) if request is not None and request.user.is_authenticated else _("conducerea asociației")
    nume = Asociatie.curenta().denumire
    ore = settings.CONTACT_CHANGE_QUARANTINE_HOURS
    with limba.pentru_persoana(p):
        canale = ", ".join(str(_("e-mailul")) if c == "email" else str(_("telefonul")) for c in schimbate)
        for canal, contact in (("email", vechi["email"]), ("sms", vechi["sms"])):
            if not contact:
                continue
            text = (_("Bună ziua, {prenume},").format(prenume=p.prenume) + "\n\n"
                    + _("{cine} a schimbat în Asocio ({asociatie}) {canale} cu care intri în cont și pe care "
                        "primești codurile de confirmare.").format(cine=cine, asociatie=nume, canale=canale) + "\n\n"
                    + _("Dacă nu tu ai cerut schimbarea, anunță imediat cenzorul sau comitetul asociației. "
                        "Timp de {ore} de ore noul contact nu poate primi coduri pentru vot sau confirmări și nici "
                        "linkuri de resetare a parolei.").format(ore=ore) + f"\n\n{SEMNATURA}")
            if canal == "sms":
                text = _("Asocio: {cine} a schimbat {canale} contului tau. Daca nu ai cerut asta, anunta "
                         "cenzorul asociatiei.").format(cine=cine, canale=canale)
            trimite(canal, contact, text, subiect=_("Contactul contului tău Asocio a fost schimbat"),
                    scop="contact_schimbat", persoana=p)


# --- Consents ------------------------------------------------------------------

def contact_pe_canal(p: Persoana, canal):
    return p.email if canal == "email" else p.telefon


def trimite_cod(p: Persoana, canal):
    contact = contact_pe_canal(p, canal)
    obj, cod = CodConfirmare.genereaza(p, canal, contact)
    nume = Asociatie.curenta().denumire
    minute = CodConfirmare.VALABIL_MINUTE
    with limba.pentru_persoana(p):
        if canal == "sms":
            m = trimite("sms", contact, _("Codul tău Asocio pentru acordul de comunicare: {cod}. "
                                          "Valabil {minute} minute.").format(cod=cod, minute=minute),
                        scop="cod_acord", persoana=p)
        else:
            m = trimite("email", contact, (
                _("Bună ziua, {prenume},").format(prenume=p.prenume) + "\n\n"
                + _("Codul pentru confirmarea acordului de comunicare pe e-mail cu {asociatie} este:").format(asociatie=nume)
                + f"\n\n    {cod}\n\n"
                + _("Codul e valabil {minute} minute. Dacă nu tu ai cerut codul, ignoră acest mesaj.").format(minute=minute)
                + f"\n\n{SEMNATURA}"),
                subiect=_("Codul de confirmare: {cod}").format(cod=cod), scop="cod_acord", persoana=p)
    return obj, cod, m


def acorda(request, p: Persoana, canal, mod, contact=None, document=None, data_semnarii=None):
    contact = contact or contact_pe_canal(p, canal)
    with transaction.atomic():
        for vechi in p.acorduri.filter(canal=canal, retras_la__isnull=True):
            retrage(request, vechi, "Înlocuit de un acord nou.")
        acord = AcordComunicare.objects.create(
            persoana=p, canal=canal, contact=contact, versiune_text=VERSIUNE_CURENTA,
            text=text_acord(Asociatie.curenta().denumire, canal, contact), mod=mod,
            document=document or "", data_semnarii=data_semnarii,
            inregistrat_de=request.user if request and request.user.is_authenticated else None,
            ip=None if request is None else _ip(request),
        )
    cum = "în aplicație, cu cod de confirmare" if mod == AcordComunicare.Mod.APLICATIE else "pe hârtie (formular scanat)"
    jurnal(request, "acord_dat", f"{p.nume_complet} a dat acordul pentru {acord.get_canal_display()} "
           f"({contact}), {cum}, versiunea {VERSIUNE_CURENTA} a textului", persoana=p)
    return acord


def retrage(request, acord: AcordComunicare, motiv="Retras de proprietar."):
    acord.retras_la = timezone.now()
    acord.motiv_retragere = motiv[:200]
    acord.retras_de = request.user if request and request.user.is_authenticated else None
    acord.save(update_fields=["retras_la", "motiv_retragere", "retras_de"])
    jurnal(request, "acord_retras", f"Acordul pentru {acord.get_canal_display()} al lui "
           f"{acord.persoana.nume_complet} a fost retras: {motiv}", persoana=acord.persoana)


def _ip(request):
    from .audit import ip_client
    return ip_client(request)


# --- Mandates -------------------------------------------------------------------

def adauga_mandat(request, p: Persoana, rol, data_inceput, hotarare=""):
    if rol != Mandat.Rol.CENZOR and not p.proprietati_active().exists():
        raise ValueError(_("Președintele și membrii comitetului se aleg dintre proprietari."))
    if rol == Mandat.Rol.PRESEDINTE:
        for m in Mandat.objects.filter(rol=rol, data_sfarsit__isnull=True).exclude(persoana=p):
            incheie_mandat(request, m, data_inceput)
    m = Mandat.objects.create(persoana=p, rol=rol, data_inceput=data_inceput, hotarare=hotarare)
    permisiuni.sincronizeaza_rol(p.utilizator)
    jurnal(request, "mandat", f"{p.nume_complet}: mandat de {m.get_rol_display().lower()} de la "
           f"{data_inceput:%d.%m.%Y}" + (f" ({hotarare})" if hotarare else ""), persoana=p)
    return m


def incheie_mandat(request, m: Mandat, data=None):
    m.data_sfarsit = data or timezone.localdate()
    m.save(update_fields=["data_sfarsit"])
    permisiuni.sincronizeaza_rol(m.persoana.utilizator)
    jurnal(request, "mandat_incheiat", f"{m.persoana.nume_complet}: mandatul de {m.get_rol_display().lower()} "
           f"s-a încheiat la {m.data_sfarsit:%d.%m.%Y}", persoana=m.persoana)


def corecteaza_mandat(request, m: Mandat, data_inceput, hotarare):
    """Correct the start date and the election decision; the audit log keeps the old and the new values.

    There is one president at a time, so the previous president's mandate keeps ending when this one starts.
    """
    with transaction.atomic():
        m = Mandat.objects.select_for_update().get(pk=m.pk)
        vechi, schimbari = m.data_inceput, []
        if data_inceput != vechi:
            schimbari.append(f"data de început din {vechi:%d.%m.%Y} în {data_inceput:%d.%m.%Y}")
        if hotarare != m.hotarare:
            schimbari.append(f"hotărârea de alegere din „{m.hotarare or 'necompletată'}” "
                             f"în „{hotarare or 'necompletată'}”")
        if not schimbari:
            return False
        m.data_inceput, m.hotarare = data_inceput, hotarare
        m.save(update_fields=["data_inceput", "hotarare"])
        rol = m.get_rol_display().lower()
        jurnal(request, "mandat_corectat", f"{m.persoana.nume_complet}: mandatul de {rol} a fost corectat: "
               + "; ".join(schimbari), persoana=m.persoana)
        if data_inceput != vechi:
            for a in m.presedinti_anteriori().filter(Q(data_sfarsit=vechi) | Q(data_sfarsit__gt=data_inceput)):
                sfarsit = a.data_sfarsit
                a.data_sfarsit = data_inceput
                a.save(update_fields=["data_sfarsit"])
                jurnal(request, "mandat_corectat", f"{a.persoana.nume_complet}: sfârșitul mandatului de {rol} a fost "
                       f"mutat din {sfarsit:%d.%m.%Y} în {data_inceput:%d.%m.%Y}, odată cu începutul mandatului lui "
                       f"{m.persoana.nume_complet}", persoana=a.persoana)
    return True


# --- CSV import ----------------------------------------------------------------

COLOANE_CSV = ["scara", "apartament", "etaj", "camere", "suprafata", "cota_parte",
               "prenume", "nume", "email", "telefon", "calitate"]


def _dec(val):
    val = (val or "").strip().replace("%", "").replace(",", ".")
    if not val:
        return None
    try:
        return Decimal(val)
    except InvalidOperation as exc:
        raise ValueError(_("„{valoare}” nu e un număr").format(valoare=val)) from exc


def _apartament_din_rand(r):
    if not r.get("apartament"):
        raise ValueError(_("lipsește numărul apartamentului"))
    scara = None
    if r.get("scara"):
        scara, _creata = Scara.objects.get_or_create(denumire=r["scara"], defaults={"ordine": Scara.objects.count() + 1})
    ap, creat = Apartament.objects.get_or_create(scara=scara, numar=r["apartament"])
    ap.etaj = r.get("etaj") or ap.etaj
    if r.get("camere"):
        ap.nr_camere = int(r["camere"])
    ap.suprafata_utila = _dec(r.get("suprafata")) or ap.suprafata_utila
    ap.cota_parte = _dec(r.get("cota_parte")) or ap.cota_parte
    ap.save()
    return ap, creat


def _persoana_din_rand(r):
    """Return (person, created). An existing person is matched by email or phone."""
    email = r.get("email", "").lower()
    tel = normalizeaza(r.get("telefon", ""))
    if tel and not valid(tel):
        raise ValueError(_("telefonul „{telefon}” nu e valid").format(telefon=r["telefon"]))
    p = Persoana.objects.filter(email__iexact=email).first() if email else None
    if p is None and tel:
        p = Persoana.objects.filter(telefon=tel).first()
    if p is not None:
        return p, False
    return Persoana.objects.create(prenume=r.get("prenume", ""), nume=r.get("nume", ""), email=email,
                                   telefon=tel), True


def _importa_rand(r, rez):
    ap, creat = _apartament_din_rand(r)
    rez["apartamente"] += int(creat)
    if not (r.get("nume") or r.get("prenume")):
        return
    p, creata = _persoana_din_rand(r)
    rez["persoane"] += int(creata)
    tip = "coproprietar" if (r.get("calitate") or "").lower().startswith("co") else "proprietar"
    _, creat_p = Proprietate.objects.get_or_create(
        persoana=p, apartament=ap, data_sfarsit=None,
        defaults={"tip": tip, "contact_principal": not ap.proprietati_active().exists()},
    )
    rez["proprietati"] += int(creat_p)


def importa_csv(request, continut: bytes):
    """Import apartments and owners. Returns (summary, errors). Nothing is saved if there are errors."""
    text = continut.decode("utf-8-sig", errors="replace")
    delim = ";" if text.count(";") > text.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    if not reader.fieldnames or "apartament" not in [f.strip().lower() for f in reader.fieldnames]:
        return None, [_("Lipsește coloana „apartament”. Folosește modelul de fișier.")]
    randuri = []
    for i, rand in enumerate(reader, start=2):
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in rand.items()}
        if any(r.values()):
            randuri.append((_("Rândul {rand}").format(rand=i), r))
    return importa_randuri(request, randuri, "Import CSV")


def importa_randuri(request, randuri, sursa: str):
    """Save rows given as (label, columns). All or nothing; shared by the CSV import and the assistant."""
    erori, rez = [], {"apartamente": 0, "persoane": 0, "proprietati": 0}
    with transaction.atomic():
        for eticheta, r in randuri:
            try:
                _importa_rand(r, rez)
            except (ValueError, TypeError) as exc:
                erori.append(f"{eticheta}: {exc}")
        if erori:
            transaction.set_rollback(True)
            return None, erori
    jurnal(request, "import", f"{sursa}: {rez['apartamente']} apartamente noi, {rez['persoane']} persoane noi, "
           f"{rez['proprietati']} proprietăți noi")
    return rez, []

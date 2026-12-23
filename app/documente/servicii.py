"""Operations of the documents module: versions, publishing, notifications, acknowledgements, paper sheet."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from accounts.notify import SEMNATURA, trimite
from asociatie.audit import jurnal
from asociatie.models import Asociatie
from sedinte.servicii import _participanti_ag, _participanti_comitet, fara_diacritice
from verificare import servicii as verificare

from .models import Document, Informare, Notificare, Versiune
from django.utils.translation import gettext as _
from core import limba

SCOP_CONFIRMARE = "document_confirmare"
PAUZA_REAMINTIRE = timedelta(hours=12)


def obiect_verificare(v: Versiune) -> str:
    return f"document:{v.document_id}:v{v.numar}"


def descriere_confirmare(v: Versiune) -> str:
    if v.document.cere_semnatura:
        return f"Semnez și am luat la cunoștință „{v.document.titlu}”, versiunea {v.numar}"
    return f"Am luat la cunoștință „{v.document.titlu}”, versiunea {v.numar}"


# --- Versions ---------------------------------------------------------------------

def creeaza(request, form, cform) -> Document:
    """A new draft document from the validated DocumentForm and ContinutForm."""
    with transaction.atomic():
        doc = form.save(commit=False)
        doc.creat_de = request.user
        doc.save()
        salveaza_versiune(request, doc, text=cform.cleaned_data["text"].strip(), fisier=cform.cleaned_data.get("fisier"))
        jurnal(request, "document_creat", f"Document nou (ciornă): „{doc.titlu}”")
    return doc


def salveaza_versiune(request, doc: Document, *, text="", fisier=None, nota="") -> Versiune:
    numar = (doc.versiuni.aggregate(m=Max("numar"))["m"] or 0) + 1
    v = Versiune(document=doc, numar=numar, text=text, nota=nota, creata_de=request.user)
    if fisier:
        v.nume_fisier = fisier.name[:200]
        v.marime = fisier.size
        v.fisier.save(fisier.name, fisier, save=False)
    v.amprenta = v.calculeaza_amprenta()
    v.save()
    doc._v_curenta = None
    return v


def inlocuieste_ciorna(request, v: Versiune, *, text, fisier=None, sterge_fisier=False, nota=""):
    """An unpublished version can be edited; after publication, only a new version."""
    assert v.publicata_la is None
    v.text, v.nota = text, nota
    if sterge_fisier and v.fisier:
        v.fisier.delete(save=False)
        v.nume_fisier, v.marime = "", 0
    if fisier:
        if v.fisier:
            v.fisier.delete(save=False)
        v.nume_fisier, v.marime = fisier.name[:200], fisier.size
        v.fisier.save(fisier.name, fisier, save=False)
    v.amprenta = v.calculeaza_amprenta()
    v.save()


# --- Publishing and notifications ------------------------------------------------

def _lista_destinatari(doc: Document):
    return _participanti_ag() if doc.destinatari == Document.Destinatari.PROPRIETARI else _participanti_comitet()


def fixeaza_informari(v: Versiune) -> int:
    existenti = set(v.informari.values_list("persoana_id", flat=True))
    noi = 0
    for r in _lista_destinatari(v.document):
        if r["persoana"].pk in existenti:
            continue
        inf = Informare.objects.create(versiune=v, persoana=r["persoana"], calitate=r["calitate"])
        inf.apartamente.set(r["apartamente"])
        noi += 1
    return noi


def publica(request, doc: Document, trimite_electronic=True):
    v = doc.versiune_curenta()
    with transaction.atomic():
        acum = timezone.now()
        v.amprenta = v.calculeaza_amprenta()
        v.publicata_la = acum
        v.save(update_fields=["amprenta", "publicata_la"])
        if not doc.publicat:
            doc.stare = Document.Stare.PUBLICAT
            doc.publicat_la, doc.publicat_de = acum, request.user
            doc.save(update_fields=["stare", "publicat_la", "publicat_de"])
        n = fixeaza_informari(v)
        jurnal(request, "document_publicat",
               f"Publicat: „{doc.titlu}”, versiunea {v.numar} (SHA-256 {v.amprenta[:16]}…), {n} persoane de informat")
    rez = trimite_notificari(request, v) if trimite_electronic else None
    return n, rez


def _text_email(v: Versiune, inf: Informare, link: str, nume_asoc: str, reamintire: bool) -> str:
    """The notification email, in the active language (the recipient's, see trimite_notificari)."""
    doc = v.document
    cere = doc.cere_confirmare
    date = {"titlu": doc.titlu, "versiune": v.numar, "asociatie": nume_asoc}
    if reamintire:
        inceput = _("Îți reamintim de documentul „{titlu}” (versiunea {versiune}) al {asociatie}.").format(**date)
    else:
        inceput = _("{emitent} a publicat documentul „{titlu}” (versiunea {versiune}) al {asociatie}.").format(emitent=doc.get_emitent_display().capitalize(), **date)
    return (
        _("Bună ziua, {prenume},").format(prenume=inf.persoana.prenume) + "\n\n"
        + inceput + "\n"
        + (f"\n{doc.descriere}\n" if doc.descriere else "")
        + ("\n" + _("Ce s-a schimbat: {nota}").format(nota=v.nota) + "\n" if v.nota and v.numar > 1 else "")
        + "\n" + _("Citește-l aici:") + f"\n{link}\n\n"
        + (_("După ce îl citești, apasă „Am luat la cunoștință”. Pentru siguranță, confirmarea se face cu un cod "
             "de unică folosință trimis pe telefonul sau e-mailul tău.") + "\n"
           + (_("Termen: {data}.").format(data=f"{doc.termen_confirmare:%d.%m.%Y}") + "\n"
              if doc.termen_confirmare else "") + "\n" if cere else "")
        + _("Primești acest mesaj pe e-mail pentru că ți-ai dat acordul scris pentru acest canal. "
            "Îl poți retrage oricând din profilul tău Asocio.") + f"\n\n{SEMNATURA}"
    )


def _text_sms(v: Versiune, link: str, nume_asoc: str, reamintire: bool) -> str:
    """SMS text without diacritics (GSM 7-bit), in the active language."""
    date = {"asociatie": nume_asoc, "titlu": v.document.titlu, "versiune": v.numar, "link": link}
    if v.document.cere_confirmare:
        model = (_("{asociatie}: Reamintire: document \"{titlu}\" (v{versiune}). Citeste si confirma: {link}")
                 if reamintire else
                 _("{asociatie}: Document nou \"{titlu}\" (v{versiune}). Citeste si confirma: {link}"))
    else:
        model = (_("{asociatie}: Reamintire: document \"{titlu}\" (v{versiune}). Citeste: {link}")
                 if reamintire else _("{asociatie}: Document nou \"{titlu}\" (v{versiune}). Citeste: {link}"))
    return fara_diacritice(model.format(**date))


def trimite_notificari(request, v: Versiune, reamintire=False) -> dict:
    """Send by email / SMS to those with active consent on that channel.

    On publication: once per channel (retries only failures). On reminder: only to those who
    haven't acknowledged yet and received nothing in the last 12 hours.
    """
    nume_asoc = Asociatie.curenta().denumire
    baza = settings.ASOCIO_BASE_URL.rstrip("/")
    rez = {"email": 0, "sms": 0, "erori": 0, "fara_acord": 0, "persoane": 0}
    acum = timezone.now()
    tip = Notificare.Tip.REAMINTIRE if reamintire else Notificare.Tip.PUBLICARE
    scop = "reamintire_document" if reamintire else "document"
    for inf in v.informari.select_related("persoana").prefetch_related("notificari__mesaj"):
        if reamintire and inf.confirmat_la:
            continue
        existente = [n for n in inf.notificari.all() if not n.esuata]
        if reamintire and any(n.trimis_la > acum - PAUZA_REAMINTIRE for n in existente):
            continue
        trimise = {n.canal for n in existente}
        are_acord, trimis_acum = False, False
        for canal in ("email", "sms"):
            acord = inf.persoana.acord_activ(canal)
            if not acord:
                continue
            are_acord = True
            if not reamintire and canal in trimise:
                continue
            notif, token = Notificare.creeaza(informare=inf, canal=canal, contact=acord.contact, acord=acord, tip=tip)
            link = f"{baza}/d/{token}/"
            with limba.pentru_persoana(inf.persoana):
                if canal == "email":
                    subiect = (_("Reamintire: {titlu}") if reamintire else _("Document nou: {titlu}")).format(
                        titlu=v.document.titlu)
                    m = trimite("email", acord.contact, _text_email(v, inf, link, nume_asoc, reamintire),
                                subiect=subiect, scop=scop, persoana=inf.persoana)
                else:
                    m = trimite("sms", acord.contact, _text_sms(v, link, nume_asoc, reamintire), scop=scop,
                                persoana=inf.persoana)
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
        jurnal(request, "document_notificat",
               f"{ce} pentru „{v.document.titlu}” v{v.numar}: {rez['email']} e-mail, {rez['sms']} SMS"
               + (f", {rez['erori']} erori" if rez["erori"] else ""))
    return rez


def retrage(request, doc: Document, motiv: str):
    doc.stare = Document.Stare.RETRAS
    doc.retras_la, doc.motiv_retragere = timezone.now(), motiv[:300]
    doc.save(update_fields=["stare", "retras_la", "motiv_retragere"])
    jurnal(request, "document_retras", f"Retras: „{doc.titlu}”. Motiv: {motiv}")


# --- Evidence -----------------------------------------------------------------------

def marcheaza_deschis(inf: Informare, notif: Notificare | None = None):
    acum = timezone.now()
    if notif is not None and not notif.deschis_la:
        notif.deschis_la = acum
        notif.save(update_fields=["deschis_la"])
    if not inf.deschis_la:
        inf.deschis_la = acum
        inf.save(update_fields=["deschis_la"])


def confirma(request, inf: Informare, v_verificare, prin_link=False, semnatura_png=None):
    """"I acknowledge", after code verification. Ties the acknowledgement to the verification (once).

    `semnatura_png` is the handwritten signature the code was bound to (documents with `cere_semnatura`)."""
    with transaction.atomic():
        inf = Informare.objects.select_for_update().get(pk=inf.pk)
        if inf.confirmat_la:
            return inf
        verificare.foloseste(v_verificare)
        if semnatura_png is not None:
            verificare.salveaza_semnatura(v_verificare, semnatura_png)
        inf.confirmat_la = v_verificare.verificata_la
        inf.mod = Informare.Mod.APLICATIE
        inf.verificare = v_verificare
        inf.prin_link = prin_link
        if not inf.deschis_la:
            inf.deschis_la = inf.confirmat_la
        inf.save()
        v = inf.versiune
        jurnal(request, "document_confirmat",
               f"„Am luat la cunoștință”{' și semnat olograf' if semnatura_png is not None else ''}: "
               f"„{v.document.titlu}” v{v.numar}, verificat cu cod pe "
               f"{v_verificare.get_canal_display()} · dovada nr. {v_verificare.nr_lant}",
               persoana=inf.persoana)
    return inf


def confirma_pe_hartie(request, inf: Informare, data_semnarii, anuleaza=False):
    if anuleaza:
        if inf.mod != Informare.Mod.HARTIE:
            return
        inf.confirmat_la, inf.mod, inf.hartie_data, inf.hartie_inregistrata_de = None, "", None, None
        inf.save()
        jurnal(request, "document_hartie", f"Anulată semnătura pe borderou: {inf.persoana}, „{inf.versiune.document.titlu}”",
               persoana=inf.persoana)
        return
    if inf.confirmat_la:
        return
    inf.confirmat_la = timezone.now()
    inf.mod = Informare.Mod.HARTIE
    inf.hartie_data = data_semnarii
    inf.hartie_inregistrata_de = request.user
    inf.save()
    jurnal(request, "document_hartie",
           f"Semnat pe borderou ({data_semnarii:%d.%m.%Y}): {inf.persoana}, „{inf.versiune.document.titlu}” "
           f"v{inf.versiune.numar}", persoana=inf.persoana)


def statistici(v: Versiune) -> dict:
    informari = list(v.informari.select_related("persoana", "verificare__semnatura")
                     .defer("verificare__semnatura__imagine").prefetch_related("notificari__mesaj", "apartamente"))
    st = {"total": len(informari), "trimis": 0, "livrat": 0, "deschis": 0, "confirmat": 0, "hartie": 0,
          "nedeschis": 0, "deschis_neconfirmat": 0}
    for inf in informari:
        notif = inf.notificari_bune()
        if notif:
            st["trimis"] += 1
        if any(n.livrat_la for n in notif):
            st["livrat"] += 1
        cod = inf.nivel[0]
        if cod in ("deschis", "confirmat", "hartie") and (inf.deschis_la or any(n.deschis_la for n in notif)):
            st["deschis"] += 1
        if cod == "confirmat":
            st["confirmat"] += 1
        elif cod == "hartie":
            st["hartie"] += 1
        elif cod == "deschis":
            st["deschis_neconfirmat"] += 1
        else:
            st["nedeschis"] += 1
    st["confirmat_total"] = st["confirmat"] + st["hartie"]
    st["neconfirmat"] = st["total"] - st["confirmat_total"]
    return st, informari

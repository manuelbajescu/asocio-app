"""Versions of the consent text for electronic communication (spec 6.2).

A published text is never changed: a change means a new version.
Each consent also keeps a copy of the exact text, as of the date it was given.
"""
from datetime import date

ACORD_VERSIUNI = {
    1: {
        "data": date(2026, 12, 8),
        "text": (
            "Subsemnatul/Subsemnata, proprietar în condominiul administrat de {asociatie}, "
            "sunt de acord ca asociația să îmi transmită convocările la adunările generale, "
            "hotărârile adoptate și celelalte comunicări privind activitatea asociației prin {canal}, "
            "la {contact}.\n\n"
            "Am luat la cunoștință că:\n"
            "1. Acordul este dat separat pentru fiecare canal (e-mail, SMS).\n"
            "2. Îl pot retrage oricând, din aplicație sau printr-o cerere scrisă către președinte; "
            "retragerea se aplică de la următoarea comunicare.\n"
            "3. Afișul la avizier și tabelul nominal convocator rămân căile de convocare prevăzute de "
            "Legea nr. 196/2018; comunicarea electronică se adaugă acestora.\n"
            "4. Dacă îmi schimb adresa de e-mail sau numărul de telefon, noul contact trebuie confirmat "
            "înainte de a fi folosit.\n"
            "5. Datele mele de contact sunt prelucrate conform Regulamentului (UE) 2016/679 și Legii "
            "nr. 190/2018, doar pentru comunicarea cu asociația."
        ),
    },
}
VERSIUNE_CURENTA = max(ACORD_VERSIUNI)
CANAL_TEXT = {"email": "e-mail", "sms": "SMS"}

# Translations shown for information only, next to the Romanian text. The consent given and
# stored is always the Romanian text above (spec 6.2); a translation is never saved with it.
TRADUCERI = {
    1: {
        "en": (
            "I, the undersigned, an owner in the condominium managed by {asociatie}, agree that the association "
            "may send me notices of general meetings, the decisions adopted and other communications about the "
            "association's activity by {canal}, to {contact}.\n\n"
            "I acknowledge that:\n"
            "1. Consent is given separately for each channel (email, SMS).\n"
            "2. I may withdraw it at any time, in the app or by a written request to the president; "
            "the withdrawal applies from the next communication.\n"
            "3. The notice on the building's notice board and the signed notice list remain the ways of "
            "convening provided by Law no. 196/2018; electronic communication is in addition to them.\n"
            "4. If I change my email address or phone number, the new contact must be confirmed before it is used.\n"
            "5. My contact details are processed in accordance with Regulation (EU) 2016/679 and Law no. 190/2018, "
            "only for communication with the association."
        ),
    },
}
CANAL_TRADUS = {"en": {"email": "email", "sms": "SMS"}}


def traducere_acord(asociatie, canal, contact, limba, versiune=VERSIUNE_CURENTA):
    """Informative translation of the consent text in the given language, or None (Romanian / not translated)."""
    text = TRADUCERI.get(versiune, {}).get(limba)
    if not text:
        return None
    return text.format(asociatie=asociatie, canal=CANAL_TRADUS[limba][canal],
                       contact=contact or "the contact details in the association's records")


def text_acord(asociatie, canal, contact, versiune=VERSIUNE_CURENTA):
    return ACORD_VERSIUNI[versiune]["text"].format(
        asociatie=asociatie, canal=CANAL_TEXT[canal], contact=contact or "datele de contact din evidența asociației"
    )

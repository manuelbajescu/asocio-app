"""Versiunile textului acordului pentru comunicare electronică (INIT 6.2).

Un text publicat nu se mai modifică: o schimbare înseamnă o versiune nouă.
Fiecare acord păstrează și o copie a textului exact, la data acordării.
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


def text_acord(asociatie, canal, contact, versiune=VERSIUNE_CURENTA):
    return ACORD_VERSIUNI[versiune]["text"].format(
        asociatie=asociatie, canal=CANAL_TEXT[canal], contact=contact or "datele de contact din evidența asociației"
    )

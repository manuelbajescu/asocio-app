"""The app's pages, as the assistant knows them: what it can say about using the app, and where it can send the president."""
from django.urls import reverse
from django.utils.translation import gettext_lazy

# code → (url name, label, what the president does there)
PAGINI = {
    "sedinte": ("sedinte", gettext_lazy("Ședințe"), "Meetings of the owners' general assembly (AG) and of the "
                "executive committee. A meeting goes: draft → convened → in progress → closed → minutes published. On "
                "the meeting's page: agenda, documents, convening (board notice, signed list, e-mail and SMS only to "
                "those with written consent), who confirmed, attendance and quorum, votes with a one-time code or "
                "recorded by hand, minutes and decisions. Decisions get a number when the minutes are published; "
                "published minutes no longer change and enter the register."),
    "sedinta_noua": ("sedinta_noua", gettext_lazy("Ședință nouă"), "Form for a new meeting, saved as a draft."),
    "documente": ("documente", gettext_lazy("Documente"), "Announcements and documents: draft, publish to owners or "
                  "only the board, proof of who opened and who confirmed with a code, signature on screen, paper list, "
                  "new versions, withdrawal."),
    "consultari": ("consultari", gettext_lazy("Consultări"), "Non-binding polls of the owners, named or anonymous."),
    "registre": ("registre", gettext_lazy("Registre"), "Single register of minutes, index of decisions, technical book "
                 "with its event log, correspondence, residents' book; PDF export; corrections with history."),
    "apartamente": ("apartamente", gettext_lazy("Apartamente și proprietari"), "Apartments, owners and co-owners, "
                    "contacts, ending an ownership, invitations to create an account, password reset links. On the "
                    "apartment's page an owner is added or the ownership is ended (sale)."),
    "import": ("import", gettext_lazy("Import din CSV"), "Import of apartments and owners from a CSV file."),
    "acorduri": ("acorduri", gettext_lazy("Acorduri de comunicare"), "Written consents for e-mail and SMS, given in the "
                 "app or on paper; without them owners are not convened electronically."),
    "roluri": ("roluri", gettext_lazy("Roluri și mandate"), "President, committee and auditor: start and end of mandates."),
    "asociatie": ("asociatie", gettext_lazy("Asociația"), "The association's name, address and contact details."),
    "mesaje": ("mesaje", gettext_lazy("Mesaje trimise"), "Monthly count of e-mails and SMS sent."),
    "jurnal": ("jurnal", gettext_lazy("Jurnal de audit"), "Who did what and when."),
    "probleme": ("probleme", gettext_lazy("Probleme raportate"), "Problems reported by people about the building or the "
                 "app, and marking them as solved."),
    "profil": ("profil", gettext_lazy("Profil"), "The user's own details, language, password and consents."),
    "asistent_setari": ("asistent_setari", gettext_lazy("Setările asistentului"), "The assistant's model, monthly "
                        "limit, turning it on and off."),
    "ghid": ("ghid", gettext_lazy("Ghidul președintelui"), "The user guides, as PDF."),
}
MAX_PAGINI = 3


def descrieri() -> str:
    return "\n".join(f"- {cod}: {descriere}" for cod, (_url, _eticheta, descriere) in PAGINI.items())


def linkuri(coduri) -> list[tuple[str, str]]:
    return [(reverse(PAGINI[c][0]), PAGINI[c][1]) for c in coduri if c in PAGINI]

"""The LLM provider, behind a narrow interface: text and photos in, one JSON object in a fixed shape out.

The model never acts on the app. For a draft it gets no tools at all; in a conversation it can ask for the read-only
lookups and the drafts in asistent.unelte. Whatever a photo or a text says, the worst it can do is a wrong draft.
Another provider = another class with `verifica()`, `citeste()` and `discuta()`.

The `anthropic` package takes about 70 MB of memory, so it is imported only inside the background processes
(`manage.py asistent_lucreaza`, `manage.py asistent_raspunde`, `manage.py asistent_verifica_cheia`), never in the web ones.
"""
import base64
import json
import logging
from dataclasses import dataclass
from decimal import Decimal

from django.utils.translation import gettext_lazy

from .models import SetariAsistent

log = logging.getLogger(__name__)

MODELE = {SetariAsistent.Model.PRECIS: "claude-opus-5-6", SetariAsistent.Model.ECONOMIC: "claude-sonnet-5-6"}
# USD per million tokens (input, output). An unknown model (a fallback) counts at the highest price.
PRETURI = {"claude-opus-5-6": (Decimal(4), Decimal(20)), "claude-sonnet-5-6": (Decimal(2), Decimal(10)),
           "claude-sonnet-5-5": (Decimal(2), Decimal(10)), "claude-sonnet-5": (Decimal(2), Decimal(10))}
PRET_NECUNOSCUT = (Decimal(5), Decimal(25))
# Cached input, as a share of the input price: written once, then read at every later step of a conversation.
SCRIERE_CACHE, CITIRE_CACHE = Decimal("1.25"), Decimal("0.05")
MAX_IESIRE = 32_000

MESAJE = {
    "cheie_invalida": gettext_lazy("Furnizorul nu acceptă cheia. Verifică dacă e copiată întreagă și dacă nu a fost ștearsă din contul de la furnizor."),
    "fara_acces": gettext_lazy("Cheia nu are acces la modelul ales. Verifică permisiunile ei în contul de la furnizor."),
    "fara_credit": gettext_lazy("Contul de la furnizor nu mai are credit. Adaugă credit acolo, apoi încearcă din nou."),
    "limita": gettext_lazy("Ce a rămas din limita lunară nu ajunge pentru cererea asta. Poți mări limita din setările asistentului."),
    "serviciu": gettext_lazy("Asistentul nu e disponibil acum, din motive care țin de Asocio, nu de tine. Încearcă mai târziu sau raportează problema."),
    "limita_asocio": gettext_lazy("Asociația a ajuns la limita lunară pusă de Asocio pentru asistent. Scrie-ne dacă ai nevoie de mai mult."),
    "aglomerat": gettext_lazy("Furnizorul e aglomerat acum. Încearcă din nou peste câteva minute."),
    "retea": gettext_lazy("Nu am putut ajunge la furnizor. Încearcă din nou peste câteva minute."),
    "respinsa": gettext_lazy("Furnizorul a respins cererea. Încearcă din nou; dacă se repetă, raportează problema."),
    "refuz": gettext_lazy("Furnizorul a refuzat cererea. Încearcă alt text sau altă poză."),
    "raspuns": gettext_lazy("Răspunsul primit nu a putut fi folosit. Încearcă din nou."),
    "prea_lunga": gettext_lazy("E prea mult pentru o singură cerere. Trimite mai puține poze sau un text mai scurt."),
    "nu_e_lista": gettext_lazy("Nu am găsit o listă de proprietari în poză. Încearcă o poză mai clară, făcută de sus."),
    "nimic": gettext_lazy("Nu am înțeles din text ce să trec în ciornă. Scrie câteva detalii în plus."),
    "nimic_poze": gettext_lazy("Nu am găsit în poze ce să trec în ciornă. Încearcă o poză mai clară sau scrie pe scurt ce ai nevoie."),
    "sedinta": gettext_lazy("Ședința nu are un proiect de proces-verbal de completat. Poate a fost publicat între timp."),
    "fara_sedinta": gettext_lazy("Nu ai nicio ședință încheiată cu proces-verbalul nepublicat. Procesul-verbal și deciziile se pregătesc după ce ședința s-a ținut și ai încheiat-o în aplicație."),
    "poza": gettext_lazy("O poză nu poate fi deschisă. Fă-o din nou și încearcă altă dată."),
    "intrerupta": gettext_lazy("Lucrul s-a întrerupt. Încearcă din nou."),
    "oprit": gettext_lazy("Asistentul a fost oprit înainte să termine."),
}


class EroareFurnizor(Exception):
    def __init__(self, cod: str):
        super().__init__(cod)
        self.cod = cod


@dataclass
class Folosire:
    """What a request used; `cost` is an estimate from the reported tokens."""

    intrare: int = 0
    iesire: int = 0
    cost: Decimal = Decimal(0)


def cost(model: str, intrare: int, iesire: int, scris: int = 0, citit: int = 0) -> Decimal:
    """`intrare` is the input outside the cache; `scris` and `citit` are the parts written to and read from it."""
    p_in, p_out = PRETURI.get(model, PRET_NECUNOSCUT)
    return (p_in * (intrare + SCRIERE_CACHE * scris + CITIRE_CACHE * citit) + p_out * iesire) / 1_000_000


class Anthropic:
    BETA_REZERVA = "server-side-fallback-2026-07-01"

    def __init__(self, cheie: str, model: str, adresa: str = ""):
        """`adresa` is the server's own service, which holds the real key; then `cheie` is this instance's token."""
        import anthropic

        self.sdk = anthropic
        self.model = model
        self.prin_serviciu = bool(adresa)
        self.client = anthropic.Anthropic(api_key=cheie, base_url=adresa or "https://api.anthropic.com",
                                          timeout=anthropic.Timeout(180, connect=15), max_retries=2)

    def _cod(self, exc) -> str:
        """The API's error as one of our codes. The message isn't logged: it could quote the request."""
        sdk = self.sdk
        log.warning("Asistent: %s %s, cererea %s", type(exc).__name__, getattr(exc, "status_code", ""),
                    getattr(exc, "request_id", None))
        if self.prin_serviciu and isinstance(exc, sdk.APIStatusError) and exc.status_code in (401, 402, 403, 404):
            return "limita_asocio" if "asocio_limita" in str(exc) else "serviciu"
        if isinstance(exc, sdk.AuthenticationError):
            return "cheie_invalida"
        if isinstance(exc, (sdk.PermissionDeniedError, sdk.NotFoundError)):
            return "fara_acces"
        if isinstance(exc, sdk.APIStatusError):
            if exc.status_code == 402 or (exc.status_code == 400 and "credit balance" in str(exc).lower()):
                return "fara_credit"
            return "aglomerat" if exc.status_code == 429 or exc.status_code >= 500 else "respinsa"
        return "retea" if isinstance(exc, sdk.APIConnectionError) else "raspuns"

    def verifica(self):
        """Check the key and the model without sending any data (and without cost)."""
        try:
            self.client.models.retrieve(self.model)
        except self.sdk.AnthropicError as exc:
            raise EroareFurnizor(self._cod(exc)) from None

    def _folosire(self, usage) -> Folosire:
        parti = [(getattr(i, "model", None) or self.model, i) for i in usage.iterations or []
                 if i.type in ("message", "fallback_message")] or [(self.model, usage)]
        f = Folosire()
        for model, u in parti:
            scris, citit = u.cache_creation_input_tokens or 0, u.cache_read_input_tokens or 0
            f.intrare += u.input_tokens + scris + citit
            f.iesire += u.output_tokens
            f.cost += cost(model, u.input_tokens, u.output_tokens, scris, citit)
        return f

    def citeste(self, instructiuni: str, cerere: str, poze: list[bytes], schema: dict, max_iesire: int):
        """Returns (dict | None, Folosire, error code). The usage comes back even when the answer is unusable."""
        continut = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                 "data": base64.standard_b64encode(p).decode()}} for p in poze]
        mesaj, folosire, eroare = self._trimite(
            max_tokens=max_iesire, system=instructiuni,
            messages=[{"role": "user", "content": [*continut, {"type": "text", "text": cerere}]}],
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}})
        if not eroare and mesaj.stop_reason != "end_turn":
            eroare = "raspuns"
        date = None if eroare else self._json(mesaj)
        return date, folosire, eroare or ("raspuns" if date is None else "")

    def discuta(self, instructiuni: str, unelte: list, mesaje: list, schema: dict, max_iesire: int):
        """One step of a conversation: either tool calls or the final answer, one JSON object.
        Returns (content blocks to keep in the history, dict | None, Folosire, error code)."""
        mesaj, folosire, eroare = self._trimite(
            max_tokens=max_iesire, tools=unelte, messages=mesaje,
            # The instructions and tools are the same in every conversation, so they get their own cache entry.
            system=[{"type": "text", "text": instructiuni, "cache_control": {"type": "ephemeral"}}],
            cache_control={"type": "ephemeral"},
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}})
        if eroare:
            return [], None, folosire, eroare
        continut = [b.to_dict(mode="json") for b in mesaj.content]
        if mesaj.stop_reason == "tool_use":
            return continut, None, folosire, ""
        date = self._json(mesaj) if mesaj.stop_reason == "end_turn" else None
        return continut, date, folosire, "raspuns" if date is None else ""

    @staticmethod
    def _json(mesaj) -> dict | None:
        text = next((b.text for b in reversed(mesaj.content) if b.type == "text"), "")
        try:
            date = json.loads(text)
        except ValueError:
            return None
        return date if isinstance(date, dict) else None

    def _trimite(self, **cerere):
        """Returns (message | None, Folosire, error code). A refused or cut answer is an error, but it is still paid."""
        folosire = Folosire()
        try:
            with self.client.beta.messages.stream(
                model=self.model, **cerere,
                # If a safety filter declines by mistake, the provider retries on another of its models.
                betas=[self.BETA_REZERVA], fallbacks="default",
            ) as stream:
                for ev in stream:
                    if ev.type in ("message_start", "message_delta"):
                        folosire = self._folosire(stream.current_message_snapshot.usage)
                mesaj = stream.get_final_message()
        except self.sdk.AnthropicError as exc:
            return None, folosire, self._cod(exc)
        except ValueError:  # the SDK's JSON errors
            return None, folosire, "raspuns"
        eroare = {"refusal": "refuz", "max_tokens": "prea_lunga"}.get(mesaj.stop_reason, "")
        return mesaj, self._folosire(mesaj.usage), eroare

"""The registers' hash chain (pure functions, also used from migrations).

Every operation in a register (entry, correction, note, status change) gets
a sequence number and a hash that includes the previous operation's hash. Any later change to
any database row breaks the chain and shows up in `manage.py verifica_registre`.
"""
import hashlib
import json
from datetime import date, datetime, timezone
from decimal import Decimal


def valoare(v):
    """Stable JSON form of a field value."""
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)
    if hasattr(v, "name") and hasattr(v, "storage"):  # FieldFile
        return v.name or ""
    return v


def _utc(la):
    if isinstance(la, datetime):
        return la.astimezone(timezone.utc).replace(microsecond=0).isoformat()
    return la


def hash_operatie(nr, registru, obiect, tip, continut, motiv, utilizator_id, la, hash_anterior) -> str:
    date_ = {
        "nr": nr, "registru": registru, "obiect": obiect, "tip": tip, "continut": continut, "motiv": motiv,
        "utilizator": utilizator_id, "la": _utc(la),
        "hash_anterior": hash_anterior,
    }
    return hashlib.sha256(json.dumps(date_, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

"""Encryption of the API key at rest.

The secret stays in the instance's environment (ASSISTANT_ENCRYPTION_KEY, or derived from SECRET_KEY), never in
the database: a database copy or backup on its own doesn't reveal the key.
"""
import base64

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.conf import settings


def _fernet() -> Fernet:
    secret = settings.ASSISTANT_ENCRYPTION_KEY or settings.SECRET_KEY
    cheie = HKDF(algorithm=SHA256(), length=32, salt=None, info=b"asocio.asistent.cheie-api").derive(secret.encode())
    return Fernet(base64.urlsafe_b64encode(cheie))


def cripteaza(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def decripteaza(text: str) -> str | None:
    """None if there is nothing to decrypt or the server's secret has changed (the key must be entered again)."""
    if not text:
        return None
    try:
        return _fernet().decrypt(text.encode()).decode()
    except InvalidToken:
        return None

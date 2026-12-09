"""Setări Asocio. Tot ce diferă între instanțe vine din variabile de mediu.

O instanță = o asociație de proprietari = un container + o bază de date proprie.
Vezi ARCHITECTURE.md.
"""
import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return env(name, str(default)).strip().lower() in {"1", "true", "yes", "da"}


# --- Instanța ---------------------------------------------------------------
ASOCIO_SLUG = env("ASOCIO_SLUG", "local")
ASOCIO_NAME = env("ASOCIO_NAME", "Asociația de Proprietari (local)")
ASOCIO_DOMAIN = env("ASOCIO_DOMAIN", "asocio.ro")
ASOCIO_DEMO = env_bool("ASOCIO_DEMO")
# Adresa publică a instanței, folosită în linkurile din e-mail / SMS.
ASOCIO_BASE_URL = env("ASOCIO_BASE_URL", f"https://{ASOCIO_SLUG}.{ASOCIO_DOMAIN}")
ENROLLMENT_LINK_DAYS = int(env("ENROLLMENT_LINK_DAYS", "14"))

# --- Securitate ---------------------------------------------------------------
DEBUG = env_bool("DEBUG")
SECRET_KEY = env("SECRET_KEY") or ("dev-insecure-key" if DEBUG else None)
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY lipsește (setează-l în .env-ul instanței).")

ALLOWED_HOSTS = [h.strip() for h in env("ALLOWED_HOSTS", "").split(",") if h.strip()]
ALLOWED_HOSTS += ["localhost", "127.0.0.1"]  # healthcheck-ul din container
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
# Traefik termină TLS și trimite X-Forwarded-Proto.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = False  # redirectul http→https îl face Traefik
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = env_bool("SECURE_COOKIES", not DEBUG)
SESSION_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"

# --- Aplicații ----------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "asociatie",
    "sedinte",
    "registre",
    "verificare",
    "documente",
    "vot",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "asocio.urls"
WSGI_APPLICATION = "asocio.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.instance",
                "asociatie.context_processors.asociatie",
            ],
        },
    },
]

# --- Baza de date: una per instanță -----------------------------------------
DATABASES = {
    "default": dj_database_url.parse(
        env("DATABASE_URL", f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
        conn_max_age=60,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Autentificare ----------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["accounts.backends.EmailOrPhoneBackend"]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
MESSAGE_TAGS = {40: "error", 25: "ok"}
LOGOUT_REDIRECT_URL = "home"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Limbă și fus orar ------------------------------------------------------
LANGUAGE_CODE = "ro"
# Doar română: altfel LocaleMiddleware ar alege limba browserului (ex. luni în engleză).
LANGUAGES = [("ro", "Română")]
TIME_ZONE = "Europe/Bucharest"
USE_I18N = True
USE_TZ = True

# --- Fișiere ------------------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", str(BASE_DIR / "media")))
# Fișierele încărcate (ex. acorduri scanate) nu sunt publice: se servesc doar prin view-uri cu verificarea dreptului.
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if not DEBUG
        else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}

# --- E-mail (SMTP din variabile de mediu) ----------------------------------
# Fără SMTP_HOST, mesajele se afișează în consolă (util local).
# Instanța demo nu trimite niciodată e-mailuri sau SMS-uri reale.
SMTP_HOST = None if ASOCIO_DEMO else env("SMTP_HOST")
if SMTP_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = SMTP_HOST
    EMAIL_PORT = int(env("SMTP_PORT", "587"))
    EMAIL_HOST_USER = env("SMTP_USER", "")
    EMAIL_HOST_PASSWORD = env("SMTP_PASSWORD", "")
    EMAIL_USE_TLS = env_bool("SMTP_STARTTLS", True)
    EMAIL_USE_SSL = env_bool("SMTP_SSL", False)
    EMAIL_TIMEOUT = 15
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = env("EMAIL_FROM", f"Asocio <noreply@{ASOCIO_DOMAIN}>")
SERVER_EMAIL = DEFAULT_FROM_EMAIL
# Răspunsurile la e-mailurile automate ajung aici (ex. contact@asocio.ro).
EMAIL_REPLY_TO = env("EMAIL_REPLY_TO", "")

# --- SMS (furnizor terț, ales prin variabilă) ------------------------------
SMS_PROVIDER = "console" if ASOCIO_DEMO else env("SMS_PROVIDER", "console")  # console | bird | smslink (accounts/sms.py)
SMS_SENDER = env("SMS_SENDER", "Asocio")
SMS_API_USER = env("SMS_API_USER", "")
SMS_API_KEY = env("SMS_API_KEY", "")
# SMSLink trimite expeditorul doar dacă e activat în cont (altfel mesajul e respins).
SMS_SENDER_SMSLINK = env_bool("SMS_SENDER_SMSLINK", False)
SMS_BIRD_PROFILE = env("SMS_BIRD_PROFILE", "")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
}

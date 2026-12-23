"""Asocio settings. Everything that differs between instances comes from environment variables.

One instance = one homeowners' association = one container + its own database.
See ARCHITECTURE.md.
"""
import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    return env(name, str(default)).strip().lower() in {"1", "true", "yes", "da"}


# --- Instance ----------------------------------------------------------------
ASOCIO_SLUG = env("ASOCIO_SLUG", "local")
ASOCIO_NAME = env("ASOCIO_NAME", "Asociația de Proprietari (local)")
ASOCIO_DOMAIN = env("ASOCIO_DOMAIN", "asocio.ro")
ASOCIO_DEMO = env_bool("ASOCIO_DEMO")
# The instance's public address, used in email / SMS links.
ASOCIO_BASE_URL = env("ASOCIO_BASE_URL", f"https://{ASOCIO_SLUG}.{ASOCIO_DOMAIN}")
# Which build is running (set in the image, e.g. sha-1a2b3c4); goes along with problem reports.
ASOCIO_VERSION = env("ASOCIO_VERSION", "dev")
# Where reports about the app itself go ("Report a problem"). Empty: users can only write to the president.
ASOCIO_SUPPORT_EMAIL = env("ASOCIO_SUPPORT_EMAIL", "")
# The president's assistant (asistent app). It still starts off until the president turns it on.
ASSISTANT_ENABLED = env_bool("ASSISTANT_ENABLED", True)
# Encrypts the president's key in the database. Empty: derived from SECRET_KEY. Changing it means entering the key again.
ASSISTANT_ENCRYPTION_KEY = env("ASSISTANT_ENCRYPTION_KEY", "")
# A service of the server that holds the provider's key and counts each instance's use (it speaks the provider's API).
# With both set, presidents need no key; empty, the president gives one from the association's account.
ASSISTANT_GATEWAY_URL = env("ASSISTANT_GATEWAY_URL", "").rstrip("/")
ASSISTANT_GATEWAY_TOKEN = env("ASSISTANT_GATEWAY_TOKEN", "")
# The data processing agreement between the association and whoever hosts the app (gazduire app): an HTML file with a
# version and a date. With it, the president accepts it before using the app. Empty (self-hosting): nothing is asked.
HOSTING_AGREEMENT_FILE = env("HOSTING_AGREEMENT_FILE", "")
ENROLLMENT_LINK_DAYS = int(env("ENROLLMENT_LINK_DAYS", "14"))
PASSWORD_RESET_LINK_HOURS = int(env("PASSWORD_RESET_LINK_HOURS", "24"))
# Self-service resets per account in 24 hours (each one is a billed email/SMS).
PASSWORD_RESET_MAX_PER_DAY = int(env("PASSWORD_RESET_MAX_PER_DAY", "3"))

# --- Security ----------------------------------------------------------------
DEBUG = env_bool("DEBUG")
SECRET_KEY = env("SECRET_KEY") or ("dev-insecure-key" if DEBUG else None)
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY lipsește (setează-l în .env-ul instanței).")

ALLOWED_HOSTS = [h.strip() for h in env("ALLOWED_HOSTS", "").split(",") if h.strip()]
ALLOWED_HOSTS += ["localhost", "127.0.0.1"]  # the container healthcheck
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
# Traefik terminates TLS and sends X-Forwarded-Proto.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = False  # Traefik does the http→https redirect
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = env_bool("SECURE_COOKIES", not DEBUG)
SESSION_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
# HSTS: browsers stay on HTTPS for a year. Off locally (DEBUG) so http://*.localhost keeps working.
SECURE_HSTS_SECONDS = int(env("SECURE_HSTS_SECONDS", "0" if DEBUG else "31536000"))
# Content-Security-Policy (core.middleware.AntetSecuritate). Templates have no inline scripts or event
# handlers (core/js/actiuni.js handles data-confirm, data-print, ...); inline styles are still allowed.
CONTENT_SECURITY_POLICY = env("CONTENT_SECURITY_POLICY", "; ".join([
    "default-src 'self'", "script-src 'self'", "style-src 'self' 'unsafe-inline'", "img-src 'self' data:",
    "font-src 'self'", "connect-src 'self'", "object-src 'none'", "base-uri 'self'", "form-action 'self'",
    "frame-ancestors 'none'",
]))
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
# Sessions last 3 days (phones get lent and shared); every login starts a new one.
SESSION_COOKIE_AGE = int(env("SESSION_COOKIE_AGE", str(3 * 24 * 3600)))
# Login throttling (accounts.limitare): failed attempts per account / per IP in the window, then a pause.
LOGIN_MAX_FAILURES_PER_ACCOUNT = int(env("LOGIN_MAX_FAILURES_PER_ACCOUNT", "5"))
LOGIN_MAX_FAILURES_PER_IP = int(env("LOGIN_MAX_FAILURES_PER_IP", "20"))
LOGIN_FAILURE_WINDOW_MINUTES = int(env("LOGIN_FAILURE_WINDOW_MINUTES", "15"))
# After someone else changes a person's email / phone, the new contact can't receive one-time codes or
# password reset links for this many hours, and the old contact is told about the change.
CONTACT_CHANGE_QUARANTINE_HOURS = int(env("CONTACT_CHANGE_QUARANTINE_HOURS", "72"))
# The Django admin is off unless enabled (nothing in the app needs it).
DJANGO_ADMIN_ENABLED = env_bool("DJANGO_ADMIN_ENABLED")

# --- Apps --------------------------------------------------------------------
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
    "consultari",
    "probleme",
    "asistent",
    "gazduire",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.AntetSecuritate",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.middleware.LimbaUtilizator",
    "django.contrib.messages.middleware.MessageMiddleware",
    "gazduire.middleware.AcordGazduire",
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
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.instance",
                "asociatie.context_processors.asociatie",
                "gazduire.context_processors.acord_gazduire",
            ],
            "builtins": ["core.templatetags.limba", "core.templatetags.telefon"],
        },
    },
]

# --- Database: one per instance ---------------------------------------------
DATABASES = {
    "default": dj_database_url.parse(
        env("DATABASE_URL", f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
        conn_max_age=60,
    )
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Authentication -----------------------------------------------------------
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

# --- Language and time zone --------------------------------------------------
# Romanian is the default and the source language of the interface; English comes from locale/en.
# Logged-in users get the language from their profile (or the association's default, see
# core.middleware); logged-out visitors get the language cookie, then the browser's language.
LANGUAGE_CODE = "ro"
LANGUAGES = [("ro", "Română"), ("en", "English")]
LOCALE_PATHS = [BASE_DIR / "locale"]
LANGUAGE_COOKIE_AGE = 365 * 24 * 3600
LANGUAGE_COOKIE_SAMESITE = "Lax"
TIME_ZONE = "Europe/Bucharest"
USE_I18N = True
USE_TZ = True

# --- Files -------------------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", str(BASE_DIR / "media")))
# Uploaded files (e.g. scanned consents) are not public: they are served only through views that check permissions.
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
# The assistant's review form has about 15 fields per person, for up to 200 people.
DATA_UPLOAD_MAX_NUMBER_FIELDS = 4000
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if not DEBUG
        else "django.contrib.staticfiles.storage.StaticFilesStorage"
    },
}

# --- Email (SMTP from environment variables) ---------------------------------
# Without SMTP_HOST, messages are printed to the console (handy locally).
# The demo instance never sends real emails or SMS.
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
# Replies to automatic emails go here (e.g. contact@asocio.ro).
EMAIL_REPLY_TO = env("EMAIL_REPLY_TO", "")

# --- SMS (third-party provider, chosen by variable) --------------------------
SMS_PROVIDER = "console" if ASOCIO_DEMO else env("SMS_PROVIDER", "console")  # console | bird | smslink (accounts/sms.py)
SMS_SENDER = env("SMS_SENDER", "Asocio")
SMS_API_USER = env("SMS_API_USER", "")
SMS_API_KEY = env("SMS_API_KEY", "")
# SMSLink sends the sender name only if it is enabled on the account (otherwise the message is rejected).
SMS_SENDER_SMSLINK = env_bool("SMS_SENDER_SMSLINK", False)
SMS_BIRD_PROFILE = env("SMS_BIRD_PROFILE", "")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
}

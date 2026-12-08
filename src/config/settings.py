"""Django settings for the CampusCare project foundation."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent
REPOSITORY_ROOT = BASE_DIR.parent
load_dotenv(REPOSITORY_ROOT / ".env")


def required_environment_variable(name):
    """Return a required setting without silently inventing credentials."""
    value = os.getenv(name)
    if not value:
        raise ImproperlyConfigured(
            f"The {name} environment variable is required. "
            "Copy .env.example to .env and configure it."
        )
    return value


SECRET_KEY = required_environment_variable("SECRET_KEY")
DEBUG = os.getenv("DEBUG", "False").strip().lower() in {"1", "true", "yes", "on"}
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "accounts",
    "facilities",
    "maintenance",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "maintenance.context_processors.notification_summary",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": required_environment_variable("DATABASE_NAME"),
        "USER": required_environment_variable("DATABASE_USER"),
        "PASSWORD": required_environment_variable("DATABASE_PASSWORD"),
        "HOST": required_environment_variable("DATABASE_HOST"),
        "PORT": required_environment_variable("DATABASE_PORT"),
        "OPTIONS": {
            "connect_timeout": int(os.getenv("DATABASE_CONNECT_TIMEOUT", "5")),
        },
    }
}

DATABASE_ROUTERS = ["config.database_routing.SelectedDatabaseRouter"]
CAMPUSCARE_DEMO_DB_NAME = os.environ.get("CAMPUSCARE_DEMO_DB_NAME", "").strip()
if CAMPUSCARE_DEMO_DB_NAME:
    DATABASES["demo"] = {**DATABASES["default"], "NAME": CAMPUSCARE_DEMO_DB_NAME}


AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "UserAttributeSimilarityValidator"
        ),
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Dhaka"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
MAINTENANCE_EVIDENCE_MAX_BYTES = int(
    os.getenv("MAINTENANCE_EVIDENCE_MAX_BYTES", str(5 * 1024 * 1024))
)
MAINTENANCE_EVIDENCE_ALLOWED_MIME_TYPES = (
    "image/jpeg",
    "image/png",
    "image/webp",
)
MAINTENANCE_EVIDENCE_ALLOWED_EXTENSIONS = ("jpg", "jpeg", "png", "webp")

ESCALATION_LEVEL_1_DAYS = int(os.getenv("ESCALATION_LEVEL_1_DAYS", "3"))
ESCALATION_LEVEL_2_DAYS = int(os.getenv("ESCALATION_LEVEL_2_DAYS", "7"))
RECURRING_FAULT_THRESHOLD = int(os.getenv("RECURRING_FAULT_THRESHOLD", "3"))
RECURRING_FAULT_WINDOW_DAYS = int(os.getenv("RECURRING_FAULT_WINDOW_DAYS", "90"))
if not 0 < ESCALATION_LEVEL_1_DAYS < ESCALATION_LEVEL_2_DAYS:
    raise ImproperlyConfigured(
        "Escalation days must be positive and Level 2 must follow Level 1."
    )
if RECURRING_FAULT_THRESHOLD < 2 or RECURRING_FAULT_WINDOW_DAYS < 1:
    raise ImproperlyConfigured(
        "Recurring-fault threshold must be at least 2 and window days positive."
    )

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "home"

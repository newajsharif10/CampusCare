"""Explicit single-database settings for provisioning or serving the RUET demo."""
from .settings import *

if not CAMPUSCARE_DEMO_DB_NAME or CAMPUSCARE_DEMO_DB_NAME == DATABASES["default"]["NAME"]:
    raise ImproperlyConfigured("Set a dedicated CAMPUSCARE_DEMO_DB_NAME different from DATABASE_NAME.")
DATABASES = {"default": DATABASES["demo"]}

IS_RUET_DEMO = True

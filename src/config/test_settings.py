"""Disposable PostgreSQL test databases; never name the development DB as a test target."""
import tempfile
import uuid

from .settings import *

_run = uuid.uuid4().hex[:16]
DATABASES = {
    alias: {**DATABASES["default"], "NAME": "postgres", "TEST": {"NAME": f"test_campuscare_{alias}_{_run}"}}
    for alias in ("default", "demo")
}
CAMPUSCARE_DEMO_DB_NAME = DATABASES["demo"]["TEST"]["NAME"]
_media = tempfile.TemporaryDirectory(prefix="campuscare-tests-")
MEDIA_ROOT = Path(_media.name)
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

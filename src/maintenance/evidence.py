"""Validated image bytes share the parent transaction; legacy uploads remain readable."""
from io import BytesIO
from uuid import uuid4
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db.models import FileField
from django.db.models.fields.files import FieldFile
from django.urls import reverse
from PIL import Image, UnidentifiedImageError


def validate_evidence_image(upload):
    if upload.size > settings.MAINTENANCE_EVIDENCE_MAX_BYTES:
        raise ValidationError("The image exceeds the configured upload-size limit.")
    formats = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
    expected = formats.get(Path(upload.name).suffix.lower())
    mime = getattr(upload, "content_type", None)
    if mime and mime != {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}.get(expected):
        raise ValidationError("Upload a JPG, PNG, or WebP image.")
    try:
        upload.seek(0)
        raw = upload.read(settings.MAINTENANCE_EVIDENCE_MAX_BYTES + 1)
        if len(raw) > settings.MAINTENANCE_EVIDENCE_MAX_BYTES:
            raise ValueError("oversized image")
        with Image.open(BytesIO(raw)) as image:
            if image.format != expected or image.width * image.height > 25_000_000:
                raise ValueError("Invalid format or dimensions")
            image.verify()
        with Image.open(BytesIO(raw)) as image:
            image.load()
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError, UnidentifiedImageError) as error:
        raise ValidationError("The uploaded content is not a valid supported image.") from error
    finally:
        upload.seek(0)
    return upload


def retain_upload(instance):
    field_file = instance.file
    if instance._state.adding and (not field_file or field_file._committed):
        raise ValidationError("Provide new image bytes for evidence.")
    if field_file and not field_file._committed:
        upload = validate_evidence_image(field_file.file)
        instance.image_bytes = upload.read()
        instance.file = f"{uuid4().hex}{Path(upload.name).suffix.lower()}"


class EvidenceFile(FieldFile):
    """Use the normal Django file API for both database and historical media."""

    @property
    def file(self):
        if self._committed and self.instance.image_bytes is not None:
            if self._file is None or self._file.closed:
                self._file = ContentFile(bytes(self.instance.image_bytes), name=self.name)
            return self._file
        return super().file

    @file.setter
    def file(self, value):
        self._file = value

    def open(self, mode="rb"):
        if self._committed and self.instance.image_bytes is not None:
            if mode not in ("r", "rb"):
                raise ValueError("Stored evidence is read-only.")
            self.file.seek(0)
            return self
        return super().open(mode)

    @property
    def size(self):
        if self._committed and self.instance.image_bytes is not None:
            return len(self.instance.image_bytes)
        return super().size

    @property
    def url(self):
        return reverse(self.field.evidence_route, args=[self.instance.pk])

    @property
    def path(self):
        if self.instance.image_bytes is not None:
            raise NotImplementedError("Database-backed evidence has no filesystem path.")
        return super().path

    def save(self, name, content, save=True):
        if not self.instance._state.adding:
            raise ValidationError("Evidence is retained for accountability.")
        content.name = name
        setattr(self.instance, self.field.attname, content)
        if save:
            self.instance.save()

    def delete(self, save=True):
        raise ValidationError("Evidence is retained for accountability.")


def evidence_file_field(route, **kwargs):
    field = FileField(**kwargs)
    field.attr_class = EvidenceFile
    field.evidence_route = route
    return field

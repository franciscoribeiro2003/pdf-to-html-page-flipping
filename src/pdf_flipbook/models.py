from __future__ import annotations

import shutil
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from . import conf


def pdf_upload_to(instance: Flipbook, filename: str) -> str:
    return f"{conf.get('UPLOAD_TO').rstrip('/')}/{instance.uid.hex}/{Path(filename).name}"


class Flipbook(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        PROCESSING = "processing", _("Processing")
        DONE = "done", _("Done")
        FAILED = "failed", _("Failed")

    uid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    title = models.CharField(_("title"), max_length=255)
    pdf = models.FileField(_("PDF"), upload_to=pdf_upload_to, max_length=500)

    status = models.CharField(_("status"), max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    progress = models.PositiveSmallIntegerField(_("progress"), default=0)
    error = models.TextField(_("error"), blank=True)

    page_count = models.PositiveIntegerField(_("pages"), null=True, blank=True)
    page_width = models.PositiveIntegerField(null=True, blank=True, editable=False)
    page_height = models.PositiveIntegerField(null=True, blank=True, editable=False)
    output_path = models.CharField(
        _("output folder"), max_length=500, blank=True, editable=False,
        help_text=_("Relative to MEDIA_ROOT."),
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="+", verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated"), auto_now=True)
    converted_at = models.DateTimeField(_("converted"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = _("flipbook")
        verbose_name_plural = _("flipbooks")

    def __str__(self) -> str:
        return self.title

    # ---- paths -------------------------------------------------------------

    @property
    def default_output_path(self) -> str:
        return f"{conf.get('OUTPUT_DIR').rstrip('/')}/{self.uid.hex}"

    @property
    def output_dir(self) -> Path | None:
        return Path(settings.MEDIA_ROOT) / self.output_path if self.output_path else None

    @property
    def zip_file(self) -> Path | None:
        return self.output_dir.with_suffix(".zip") if self.output_dir else None

    @property
    def viewer_url(self) -> str:
        if self.status != self.Status.DONE or not self.output_path:
            return ""
        return f"{settings.MEDIA_URL}{self.output_path}/index.html"

    @property
    def cover_url(self) -> str:
        """Thumbnail of the first page (empty until converted)."""
        if not self.viewer_url:
            return ""
        return f"{settings.MEDIA_URL}{self.output_path}/docs/t-001.jpg"

    @property
    def has_zip(self) -> bool:
        return bool(self.zip_file and self.zip_file.exists())

    def get_absolute_url(self) -> str:
        return reverse("pdf_flipbook:detail", args=[self.pk])

    # ---- state -------------------------------------------------------------

    @property
    def is_running(self) -> bool:
        return self.status in (self.Status.PENDING, self.Status.PROCESSING) and not self.is_stale

    @property
    def is_stale(self) -> bool:
        """True if a conversion stopped reporting progress (e.g. the server restarted)."""
        if self.status not in (self.Status.PENDING, self.Status.PROCESSING):
            return False
        return timezone.now() - self.updated_at > timedelta(seconds=conf.get("STALE_AFTER"))

    def delete_output(self) -> None:
        if self.output_dir and self.output_dir.exists():
            shutil.rmtree(self.output_dir, ignore_errors=True)
        if self.zip_file and self.zip_file.exists():
            self.zip_file.unlink()


@receiver(post_delete, sender=Flipbook)
def _flipbook_cleanup(sender, instance: Flipbook, **kwargs) -> None:
    instance.delete_output()
    if instance.pdf:
        instance.pdf.delete(save=False)

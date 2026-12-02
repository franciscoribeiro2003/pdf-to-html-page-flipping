from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PdfFlipbookConfig(AppConfig):
    name = "pdf_flipbook"
    verbose_name = _("PDF flipbooks")
    default_auto_field = "django.db.models.BigAutoField"

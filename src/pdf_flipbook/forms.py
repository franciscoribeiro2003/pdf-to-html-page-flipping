from __future__ import annotations

from pathlib import Path

from django import forms
from django.utils.translation import gettext_lazy as _

from . import conf
from .models import Flipbook


def validate_pdf(f) -> None:
    max_mb = conf.get("MAX_UPLOAD_MB")
    if f.size > max_mb * 1024 * 1024:
        raise forms.ValidationError(_("The file is larger than %(mb)s MB.") % {"mb": max_mb})
    if Path(f.name).suffix.lower() != ".pdf":
        raise forms.ValidationError(_("Choose a PDF file."))
    pos = f.tell()
    f.seek(0)
    head = f.read(1024)
    f.seek(pos)
    if b"%PDF-" not in head:
        raise forms.ValidationError(_("The file is not a valid PDF."))


class FlipbookForm(forms.ModelForm):
    class Meta:
        model = Flipbook
        fields = ("title", "pdf")
        widgets = {"pdf": forms.ClearableFileInput(attrs={"accept": "application/pdf,.pdf"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["title"].required = False
        self.fields["title"].help_text = _("Leave empty to use the file name.")

    def clean_pdf(self):
        f = self.cleaned_data["pdf"]
        if f and hasattr(f, "size") and not getattr(f, "_committed", False):
            validate_pdf(f)
        return f

    def clean(self):
        data = super().clean()
        if not data.get("title") and data.get("pdf"):
            data["title"] = Path(data["pdf"].name).stem.replace("_", " ").replace("-", " ").strip()
        return data

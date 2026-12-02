from django.contrib import admin, messages
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from .forms import FlipbookForm
from .models import Flipbook
from .runner import start_conversion


@admin.register(Flipbook)
class FlipbookAdmin(admin.ModelAdmin):
    form = FlipbookForm
    list_display = ("title", "status_badge", "page_count", "created_at", "links")
    list_filter = ("status",)
    search_fields = ("title",)
    readonly_fields = ("status", "progress", "error", "page_count", "output_path", "converted_at", "links", "created_by")
    actions = ("reconvert",)

    @admin.display(description=_("status"), ordering="status")
    def status_badge(self, obj):
        label = obj.get_status_display()
        if obj.status == Flipbook.Status.PROCESSING:
            label = f"{label} {obj.progress}%"
        return label

    @admin.display(description=_("links"))
    def links(self, obj):
        if not obj.pk:
            return "-"
        parts = [format_html('<a href="{}">{}</a>', reverse("pdf_flipbook:detail", args=[obj.pk]), _("Details"))]
        if obj.viewer_url:
            parts.append(format_html('<a href="{}" target="_blank">{}</a>', obj.viewer_url, _("Open")))
        if obj.has_zip and obj.status == Flipbook.Status.DONE:
            parts.append(format_html('<a href="{}">{}</a>', reverse("pdf_flipbook:download", args=[obj.pk]), "ZIP"))
        return format_html(" · ".join(["{}"] * len(parts)), *parts)

    def save_model(self, request, obj, form, change):
        if not change and request.user.is_authenticated:
            obj.created_by = request.user
        obj.title = form.cleaned_data.get("title") or obj.title
        super().save_model(request, obj, form, change)
        if not change or "pdf" in form.changed_data:
            start_conversion(obj)

    @admin.action(description=_("Convert again"))
    def reconvert(self, request, queryset):
        n = 0
        for fb in queryset:
            if not fb.is_running:
                start_conversion(fb)
                n += 1
        self.message_user(request, ngettext("%d conversion started.", "%d conversions started.", n) % n, messages.SUCCESS)

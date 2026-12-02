from __future__ import annotations

from functools import wraps

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.module_loading import import_string
from django.utils.text import slugify
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from . import conf
from .forms import FlipbookForm
from .models import Flipbook
from .runner import start_conversion


def has_access(request) -> bool:
    rule = conf.get("ACCESS")
    user = request.user
    if rule == "staff":
        return user.is_active and user.is_staff
    if rule == "authenticated":
        return user.is_authenticated
    return bool(import_string(rule)(request))


def access_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not has_access(request):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def status_payload(fb: Flipbook) -> dict:
    return {
        "id": fb.pk,
        "status": fb.status,
        "status_label": fb.get_status_display(),
        "progress": fb.progress,
        "running": fb.is_running,
        "stale": fb.is_stale,
        "error": fb.error,
        "pages": fb.page_count,
        "viewer_url": fb.viewer_url,
        "zip_url": reverse("pdf_flipbook:download", args=[fb.pk])
        if fb.status == Flipbook.Status.DONE and fb.has_zip else "",
    }


@access_required
def flipbook_list(request):
    if request.method == "POST":
        form = FlipbookForm(request.POST, request.FILES)
        if form.is_valid():
            fb = form.save(commit=False)
            fb.title = form.cleaned_data["title"]
            if request.user.is_authenticated:
                fb.created_by = request.user
            fb.save()
            start_conversion(fb)
            if request.headers.get("x-requested-with") == "XMLHttpRequest":
                return JsonResponse({"ok": True, "url": fb.get_absolute_url()})
            return redirect(fb)
        if request.headers.get("x-requested-with") == "XMLHttpRequest":
            return JsonResponse({"ok": False, "errors": form.errors.get_json_data()}, status=400)
    else:
        form = FlipbookForm()
    flipbooks = Flipbook.objects.all()
    q = request.GET.get("q", "").strip()
    if q:
        flipbooks = flipbooks.filter(title__icontains=q)
    return render(request, "pdf_flipbook/list.html", {
        "form": form, "flipbooks": flipbooks[:200], "q": q, "max_mb": conf.get("MAX_UPLOAD_MB"),
    })


@access_required
def flipbook_detail(request, pk):
    fb = get_object_or_404(Flipbook, pk=pk)
    return render(request, "pdf_flipbook/detail.html", {"fb": fb, "status": status_payload(fb)})


@access_required
@require_GET
def flipbook_status(request, pk):
    fb = get_object_or_404(Flipbook, pk=pk)
    return JsonResponse(status_payload(fb))


@access_required
@require_POST
def flipbook_reconvert(request, pk):
    fb = get_object_or_404(Flipbook, pk=pk)
    if fb.is_running:
        messages.warning(request, _("This flipbook is already being converted."))
    else:
        start_conversion(fb)
        messages.success(request, _("Conversion started."))
    return redirect(fb)


@access_required
@require_POST
def flipbook_delete(request, pk):
    fb = get_object_or_404(Flipbook, pk=pk)
    title = fb.title
    fb.delete()
    messages.success(request, _("“%(title)s” was deleted.") % {"title": title})
    return redirect("pdf_flipbook:list")


@access_required
@require_GET
def flipbook_download(request, pk):
    fb = get_object_or_404(Flipbook, pk=pk)
    if fb.status != Flipbook.Status.DONE or not fb.has_zip:
        raise Http404
    name = f"{slugify(fb.title) or 'flipbook'}.zip"
    return FileResponse(fb.zip_file.open("rb"), as_attachment=True, filename=name)

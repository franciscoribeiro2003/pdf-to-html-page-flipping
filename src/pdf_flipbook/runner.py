"""
Runs conversions for Flipbook objects and keeps their status/progress up to date.

``start_conversion(flipbook)`` dispatches according to ``PDF_FLIPBOOK["RUNNER"]``.
To use Celery/RQ, point RUNNER to a function that enqueues a task which calls
``run_conversion(pk)``.
"""

from __future__ import annotations

import logging
import threading
import time

from django.db import close_old_connections, transaction
from django.utils import timezone
from django.utils.module_loading import import_string

from . import conf
from .converter import ConversionError, ConversionOptions, build_zip, convert_pdf
from .models import Flipbook

logger = logging.getLogger(__name__)

_slots: threading.BoundedSemaphore | None = None
_slots_lock = threading.Lock()


def _semaphore() -> threading.BoundedSemaphore:
    global _slots  # noqa: PLW0603
    with _slots_lock:
        if _slots is None:
            _slots = threading.BoundedSemaphore(max(1, int(conf.get("MAX_CONCURRENT"))))
        return _slots


def options_for(flipbook: Flipbook) -> ConversionOptions:
    return ConversionOptions(
        title=flipbook.title,
        page_width=conf.get("PAGE_WIDTH"),
        thumb_width=conf.get("THUMB_WIDTH"),
        jpeg_quality=conf.get("JPEG_QUALITY"),
        thumb_quality=conf.get("THUMB_QUALITY"),
        workers=conf.get("WORKERS"),
        extract_text=conf.get("EXTRACT_TEXT"),
        include_pdf=conf.get("INCLUDE_PDF"),
        flowpaper_compat=conf.get("FLOWPAPER_COMPAT"),
        language=conf.get("VIEWER_LANGUAGE"),
        poppler_path=conf.get("POPPLER_PATH"),
    )


def _update(pk: int, **fields) -> None:
    fields["updated_at"] = timezone.now()
    Flipbook.objects.filter(pk=pk).update(**fields)


def run_conversion(pk: int) -> None:
    """Convert one flipbook. Safe to call from any worker process."""
    flipbook = Flipbook.objects.get(pk=pk)
    _update(pk, status=Flipbook.Status.PROCESSING, progress=0, error="")
    output_path = flipbook.output_path or flipbook.default_output_path
    state = {"pct": -1, "t": 0.0}

    def progress(done: int, total: int, _msg: str) -> None:
        pct = min(99, int(done * 100 / max(1, total)))
        now = time.monotonic()
        if pct != state["pct"] and (now - state["t"] > 0.5 or pct >= 99):
            state.update(pct=pct, t=now)
            _update(pk, progress=pct)

    try:
        flipbook.output_path = output_path
        result = convert_pdf(flipbook.pdf.path, flipbook.output_dir, options_for(flipbook), progress)
        if conf.get("BUILD_ZIP"):
            build_zip(result.output_dir, flipbook.zip_file)
        elif flipbook.zip_file and flipbook.zip_file.exists():
            flipbook.zip_file.unlink()
        _update(
            pk, status=Flipbook.Status.DONE, progress=100, error="", output_path=output_path,
            page_count=result.page_count, page_width=result.page_width, page_height=result.page_height,
            converted_at=timezone.now(),
        )
    except ConversionError as exc:
        logger.warning("Flipbook %s conversion failed: %s", pk, exc)
        _update(pk, status=Flipbook.Status.FAILED, error=str(exc))
    except Exception as exc:  # noqa: BLE001 - report any failure in the UI
        logger.exception("Flipbook %s conversion crashed", pk)
        _update(pk, status=Flipbook.Status.FAILED, error=f"{type(exc).__name__}: {exc}")


def _thread_target(pk: int) -> None:
    try:
        with _semaphore():
            run_conversion(pk)
    finally:
        close_old_connections()


def start_conversion(flipbook: Flipbook) -> None:
    """Mark the flipbook as pending and run/enqueue its conversion after the transaction commits."""
    _update(flipbook.pk, status=Flipbook.Status.PENDING, progress=0, error="")
    flipbook.refresh_from_db()
    runner = conf.get("RUNNER")
    pk = flipbook.pk

    def dispatch() -> None:
        if runner == "sync":
            run_conversion(pk)
        elif runner == "thread":
            threading.Thread(target=_thread_target, args=(pk,), name=f"flipbook-{pk}", daemon=True).start()
        else:
            import_string(runner)(pk)

    transaction.on_commit(dispatch)

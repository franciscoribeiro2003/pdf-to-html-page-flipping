"""
Settings for pdf_flipbook. Override any key in your project settings::

    PDF_FLIPBOOK = {
        "OUTPUT_DIR": "flipbooks/html/",
        "RUNNER": "thread",
    }
"""

from __future__ import annotations

from django.conf import settings

DEFAULTS = {
    # Where uploaded PDFs are stored (FileField upload_to, relative to MEDIA_ROOT)
    "UPLOAD_TO": "flipbooks/pdf/",
    # Where generated packages are written (relative to MEDIA_ROOT, served from MEDIA_URL)
    "OUTPUT_DIR": "flipbooks/html/",
    # Also keep a .zip of every package next to its folder
    "BUILD_ZIP": True,
    # How conversions run:
    #   "thread" - background thread in the web process (default, no extra infrastructure)
    #   "sync"   - inside the request (tests / tiny PDFs)
    #   "dotted.path.to.callable" - called with the flipbook pk, e.g. to enqueue a Celery/RQ task
    "RUNNER": "thread",
    # Max conversions running at the same time with the "thread" runner
    "MAX_CONCURRENT": 2,
    # Conversion considered stuck (e.g. server restarted) after this many seconds without progress
    "STALE_AFTER": 15 * 60,
    # Upload limit in MB (100-page magazines are usually 20-150 MB)
    "MAX_UPLOAD_MB": 400,
    # Who can use the UI: "staff", "authenticated", or "dotted.path.to.callable(request) -> bool"
    "ACCESS": "staff",
    # Rendering
    "PAGE_WIDTH": 1400,
    "THUMB_WIDTH": 180,
    "JPEG_QUALITY": 85,
    "THUMB_QUALITY": 75,
    "WORKERS": 0,  # 0 = automatic
    "EXTRACT_TEXT": True,
    "INCLUDE_PDF": True,
    "FLOWPAPER_COMPAT": True,  # write UI_Zine.xml so legacy FlowPaper importers accept the zip
    "VIEWER_LANGUAGE": "pt",
    "POPPLER_PATH": "",
}


def get(key: str):
    user = getattr(settings, "PDF_FLIPBOOK", {}) or {}
    return user.get(key, DEFAULTS[key])

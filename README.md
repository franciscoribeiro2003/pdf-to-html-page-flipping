# django-pdf-flipbook

A reusable Django app that converts a PDF (e.g. a 100-page magazine) into a
self-contained **HTML page-flipping publication**: page-turn animation,
thumbnails strip, zoom with pan and navigator, text search, share panel and PDF
download. No third-party viewer service, no CDN.

- Import package: `pdf_flipbook`
- Distribution name: `django-pdf-flipbook`
- Django 4.2+ · Python 3.10+
- System dependency: **poppler** (`poppler-utils` on Debian/Ubuntu, `brew install poppler` on macOS)

## Features

- Upload UI (drag & drop, upload progress, live conversion progress, preview, ZIP download, copy link).
- Django admin integration (upload in admin also converts; "Convert again" action).
- Fast: pages rendered in parallel with `pdftoppm` — a 108-page magazine converts in ~5 s on a laptop.
- Output is a plain folder served from `MEDIA_URL`, plus an optional `.zip`.
- Viewer UI in Portuguese (default) or English; management UI translated to pt-PT.
- The converter has **no Django dependency** (`pdf_flipbook.converter`) — usable from scripts, Celery, or other apps.
- Management command for batch / CLI conversions.

## Generated package

```
index.html                  viewer (open this)
assets/viewer.css|js        viewer code
assets/page-flip.browser.js page-turn engine (StPageFlip, MIT)
docs/p-001.jpg …            pages (1400 px wide by default)
docs/t-001.jpg …            thumbnails
docs/text.json              page text, used by search
docs/<name>.pdf             original PDF, for the download button
manifest.json               pages / size info
UI_Zine.xml                 marker so legacy FlowPaper importers accept the zip (optional)
```

Deep links: `index.html#page=12`.

## Installation

```bash
pip install -e /path/to/pdf-to-html-page-flipping   # or from git
```

```python
INSTALLED_APPS = [..., "pdf_flipbook"]

# urls.py
path("flipbooks/", include("pdf_flipbook.urls")),
```

```bash
python manage.py migrate pdf_flipbook
```

The viewer files are written under `MEDIA_ROOT` and must be served at `MEDIA_URL`
(nginx in production; `static()` helper in development). The detail page shows
a preview in an `<iframe>` from the same site, so `X_FRAME_OPTIONS = "SAMEORIGIN"`
(or no header on media files) is needed for the preview.

For big PDFs make sure the web server accepts the upload size
(nginx `client_max_body_size 400m;`).

## Settings

All optional, in one dict:

```python
PDF_FLIPBOOK = {
    "UPLOAD_TO": "flipbooks/pdf/",     # uploaded PDFs (MEDIA_ROOT-relative)
    "OUTPUT_DIR": "flipbooks/html/",   # generated packages (MEDIA_ROOT-relative)
    "BUILD_ZIP": True,
    "RUNNER": "thread",                # "thread" | "sync" | "dotted.path.to.enqueue(pk)"
    "MAX_CONCURRENT": 2,               # simultaneous conversions with the thread runner
    "STALE_AFTER": 900,                # seconds without progress before a job counts as stopped
    "MAX_UPLOAD_MB": 400,
    "ACCESS": "staff",                 # "staff" | "authenticated" | "dotted.path.to.can_use(request)"
    "PAGE_WIDTH": 1400,
    "THUMB_WIDTH": 180,
    "JPEG_QUALITY": 85,
    "THUMB_QUALITY": 75,
    "WORKERS": 0,                      # 0 = automatic (cpu count, max 8)
    "EXTRACT_TEXT": True,
    "INCLUDE_PDF": True,
    "FLOWPAPER_COMPAT": True,
    "VIEWER_LANGUAGE": "pt",           # "pt" | "en"
    "POPPLER_PATH": "",                # folder with pdftoppm etc. if not on PATH
}
```

### Runners

- `thread` (default): the conversion runs in a background thread of the web
  process. No extra infrastructure. If the process restarts mid-conversion the
  job shows as *Stopped* and can be converted again (or run
  `manage.py flipbook_convert --pending`).
- `sync`: converts inside the request (tests).
- Celery/RQ: point `RUNNER` to a function that enqueues a task calling
  `pdf_flipbook.runner.run_conversion(pk)`:

  ```python
  # myapp/tasks.py
  @shared_task
  def convert_flipbook(pk):
      from pdf_flipbook.runner import run_conversion
      run_conversion(pk)

  def enqueue(pk):
      convert_flipbook.delay(pk)

  PDF_FLIPBOOK = {"RUNNER": "myapp.tasks.enqueue"}
  ```

## Command line

```bash
# Convert a file directly (no database), also writing out/revista.zip
python manage.py flipbook_convert --pdf revista.pdf --out out/revista --title "Revista" --zip

# (Re)convert flipbooks from the database
python manage.py flipbook_convert 12 13
python manage.py flipbook_convert --pending
```

## Using the converter from code

```python
from pdf_flipbook.converter import ConversionOptions, build_zip, convert_pdf

result = convert_pdf(
    "revista.pdf",
    "/srv/media/flipbooks/revista",
    ConversionOptions(title="Revista"),
    progress=lambda done, total, step: print(done, total),
)
build_zip(result.output_dir, "/tmp/revista.zip")
```

`convert_pdf` builds into a temporary sibling folder and swaps it in at the end,
so an existing publication keeps working until the new one is ready.

## Replacing a FlowPaper-based import

Sites that currently import FlowPaper zips can move over in two steps:

1. **No code change:** convert here, download the ZIP and use the existing
   importer. The ZIP has `index.html` and `UI_Zine.xml` at the root (with
   `FLOWPAPER_COMPAT` on), which is what such importers usually check.
2. **Direct integration:** accept a PDF instead of a zip and call the converter
   straight into the publication folder:

   ```python
   from pdf_flipbook.converter import ConversionOptions, convert_pdf

   out = Path(settings.MEDIA_ROOT) / "publications" / slug
   convert_pdf(uploaded_pdf_path, out, ConversionOptions(title=title))
   ```

   The original PDF is copied to `docs/`, so code that looks for `*.pdf` in the
   folder (e.g. to build a cover) keeps working.

## Development

```bash
source ~/pyenvs/ci12/bin/activate
pip install -e ".[test]"
pytest

# demo project (sqlite, media served by Django)
python demo/manage.py migrate
python demo/manage.py createsuperuser
python demo/manage.py runserver
# open http://localhost:8000/flipbooks/  (log in via /admin/ first)
```

Translations:

```bash
cd src/pdf_flipbook
django-admin makemessages -l pt_PT --no-location
django-admin compilemessages
```

## Credits

Page-turn animation: [StPageFlip](https://github.com/Nodlik/StPageFlip) by Nodlik,
vendored in `src/pdf_flipbook/viewer/` together with its own license file.

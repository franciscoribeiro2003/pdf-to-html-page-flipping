"""
PDF -> HTML page-flipping package converter.

This module has no Django dependency, so it can be used from a management
command, a Celery task, a script, or another app directly::

    from pdf_flipbook.converter import ConversionOptions, convert_pdf, build_zip

    result = convert_pdf("revista.pdf", "out/revista", ConversionOptions(title="Revista"))
    build_zip(result.output_dir, "out/revista.zip")

It relies on the poppler command line tools (``pdfinfo``, ``pdftoppm`` and
``pdftotext``), which are available as ``poppler-utils`` on Debian/Ubuntu and
``poppler`` on Homebrew.

Output layout::

    index.html                 viewer page (self-contained, no CDN)
    UI_Zine.xml                optional marker so legacy FlowPaper importers accept the zip
    assets/viewer.css
    assets/viewer.js
    assets/page-flip.browser.js
    docs/p-001.jpg ...         full-size page images
    docs/t-001.jpg ...         thumbnails
    docs/text.json             page text used by the viewer search
    docs/<name>.pdf            original PDF (download button)
"""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

VIEWER_DIR = Path(__file__).resolve().parent / "viewer"
ASSET_FILES = ("viewer.css", "viewer.js", "page-flip.browser.js", "LICENSE-page-flip.txt")

ProgressCallback = Callable[[int, int, str], None]


class ConversionError(RuntimeError):
    """Raised when the PDF cannot be converted."""


@dataclass
class ConversionOptions:
    title: str = ""
    page_width: int = 1400          # px width of the full-size page images
    thumb_width: int = 180          # px width of the thumbnails
    jpeg_quality: int = 85
    thumb_quality: int = 75
    workers: int = 0                # 0 = automatic (cpu count, max 8)
    chunk_size: int = 4             # pages rendered per pdftoppm call
    extract_text: bool = True       # enables the viewer search
    include_pdf: bool = True        # copies the PDF so the viewer can offer a download
    pdf_filename: str = ""          # name of the copied PDF (default: source file name)
    flowpaper_compat: bool = True   # writes UI_Zine.xml so FlowPaper-style importers accept the zip
    language: str = "pt"
    poppler_path: str = ""          # folder with the poppler binaries, if not on PATH
    extra: dict = field(default_factory=dict)  # free values exposed to the viewer as FLIPBOOK.extra

    def resolved_workers(self) -> int:
        if self.workers and self.workers > 0:
            return self.workers
        return max(1, min(8, os.cpu_count() or 2))


@dataclass
class ConversionResult:
    output_dir: Path
    page_count: int
    page_width: int
    page_height: int
    has_text: bool


# --------------------------------------------------------------------------- helpers


def _bin(name: str, options: ConversionOptions) -> str:
    if options.poppler_path:
        return str(Path(options.poppler_path) / name)
    found = shutil.which(name)
    if not found:
        msg = f"'{name}' was not found. Install poppler (poppler-utils) or set poppler_path."
        raise ConversionError(msg)
    return found


def _run(cmd: list[str]) -> str:
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)  # noqa: S603
    except FileNotFoundError as exc:
        raise ConversionError(f"Command not found: {cmd[0]}") from exc
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise ConversionError(f"{Path(cmd[0]).name} failed ({proc.returncode}): {err[:500]}")
    return proc.stdout


def pdf_info(pdf_path: str | Path, options: ConversionOptions | None = None) -> dict:
    """Return ``{"pages": int, "width": float, "height": float}`` (points) for the PDF."""
    options = options or ConversionOptions()
    out = _run([_bin("pdfinfo", options), str(pdf_path)])
    pages = re.search(r"^Pages:\s+(\d+)", out, re.M)
    size = re.search(r"^Page size:\s+([\d.]+) x ([\d.]+)", out, re.M)
    if not pages or int(pages.group(1)) < 1:
        raise ConversionError("Could not read the number of pages of the PDF.")
    return {
        "pages": int(pages.group(1)),
        "width": float(size.group(1)) if size else 595.0,
        "height": float(size.group(2)) if size else 842.0,
    }


def _render_chunk(pdf: str, first: int, last: int, width: int, quality: int,
                  prefix: str, dest: Path, options: ConversionOptions) -> int:
    """Render pages first..last into dest as ``{prefix}-{n:03d}.jpg``. Returns pages rendered."""
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        _run([
            _bin("pdftoppm", options), "-jpeg", "-jpegopt", f"quality={quality},progressive=y",
            "-scale-to-x", str(width), "-scale-to-y", "-1",
            "-f", str(first), "-l", str(last), pdf, str(Path(tmp) / "x"),
        ])
        count = 0
        for f in Path(tmp).glob("x-*.jpg"):
            n = int(f.stem.rsplit("-", 1)[1])
            f.replace(dest / f"{prefix}-{n:03d}.jpg")
            count += 1
    return count


def _extract_text(pdf: str, pages: int, options: ConversionOptions) -> list[str]:
    raw = _run([_bin("pdftotext", options), "-enc", "UTF-8", pdf, "-"])
    parts = raw.split("\f")
    texts = [" ".join(p.split()) for p in parts[:pages]]
    texts += [""] * (pages - len(texts))
    return texts


def _safe_pdf_name(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name).stem).strip("._") or "document"
    return f"{stem}.pdf"


def render_viewer_html(*, title: str, page_count: int, page_width: int, page_height: int,
                       pdf_filename: str | None, has_text: bool, language: str = "pt",
                       extra: dict | None = None) -> str:
    """Render ``index.html`` for a converted package."""
    config = {
        "pages": page_count,
        "width": page_width,
        "height": page_height,
        "pdf": f"docs/{pdf_filename}" if pdf_filename else None,
        "search": "docs/text.json" if has_text else None,
        "lang": language,
        "extra": extra or {},
    }
    template = (VIEWER_DIR / "index.html").read_text(encoding="utf-8")
    safe_title = html.escape(title or "Flipbook")
    # json.dumps output is safe inside <script> once "</" is escaped
    config_js = json.dumps(config, ensure_ascii=False).replace("</", "<\\/")
    return (
        template.replace("{{TITLE}}", safe_title)
        .replace("{{LANG}}", html.escape(language))
        .replace("{{CONFIG}}", config_js)
        .replace("{{DOWNLOAD_HIDDEN}}", "" if pdf_filename else " hidden")
        .replace("{{SEARCH_HIDDEN}}", "" if has_text else " hidden")
    )


# --------------------------------------------------------------------------- main API


def convert_pdf(pdf_path: str | Path, output_dir: str | Path,
                options: ConversionOptions | None = None,
                progress: ProgressCallback | None = None) -> ConversionResult:
    """
    Convert ``pdf_path`` into a flipbook package at ``output_dir``.

    The package is built in a temporary sibling folder and swapped in at the end,
    so a previous version keeps being served until the new one is complete.
    ``progress(done, total, message)`` is called as work advances.
    """
    options = options or ConversionOptions()
    pdf_path = Path(pdf_path).resolve()
    output_dir = Path(output_dir).resolve()
    if not pdf_path.is_file():
        raise ConversionError(f"PDF not found: {pdf_path}")
    with pdf_path.open("rb") as fh:
        if fh.read(5) != b"%PDF-":
            raise ConversionError("The file is not a PDF.")

    def report(done: int, total: int, msg: str) -> None:
        if progress:
            progress(done, total, msg)

    info = pdf_info(pdf_path, options)
    pages = info["pages"]
    page_w = options.page_width
    page_h = round(page_w * info["height"] / info["width"])

    total = pages * 2 + 2  # pages + thumbs + text + finishing
    done = 0
    report(done, total, "start")

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=f".{output_dir.name}.", dir=output_dir.parent))
    try:
        docs = work / "docs"
        assets = work / "assets"
        docs.mkdir()
        assets.mkdir()

        # 1) pages and thumbnails, rendered in parallel chunks
        chunk = max(1, options.chunk_size)
        jobs = []
        for first in range(1, pages + 1, chunk):
            last = min(pages, first + chunk - 1)
            jobs.append((first, last, options.page_width, options.jpeg_quality, "p"))
            jobs.append((first, last, options.thumb_width, options.thumb_quality, "t"))
        with ThreadPoolExecutor(max_workers=options.resolved_workers()) as pool:
            futures = [
                pool.submit(_render_chunk, str(pdf_path), f, l, w, q, pre, docs, options)
                for (f, l, w, q, pre) in jobs
            ]
            for fut in as_completed(futures):
                done += fut.result()
                report(done, total, "pages")

        missing = [n for n in range(1, pages + 1) if not (docs / f"p-{n:03d}.jpg").exists()]
        if missing:
            raise ConversionError(f"Pages failed to render: {missing[:10]}")

        # 2) text for search
        has_text = False
        if options.extract_text:
            try:
                texts = _extract_text(str(pdf_path), pages, options)
                has_text = any(texts)
                if has_text:
                    (docs / "text.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")
            except ConversionError:
                has_text = False  # search is optional; never fail the whole conversion for it
        done += 1
        report(done, total, "text")

        # 3) original PDF, viewer and assets
        pdf_name = None
        if options.include_pdf:
            pdf_name = _safe_pdf_name(options.pdf_filename or pdf_path.name)
            shutil.copyfile(pdf_path, docs / pdf_name)
        for name in ASSET_FILES:
            shutil.copyfile(VIEWER_DIR / name, assets / name)
        (work / "index.html").write_text(
            render_viewer_html(
                title=options.title or pdf_path.stem, page_count=pages,
                page_width=page_w, page_height=page_h, pdf_filename=pdf_name,
                has_text=has_text, language=options.language, extra=options.extra,
            ),
            encoding="utf-8",
        )
        if options.flowpaper_compat:
            (work / "UI_Zine.xml").write_text(
                '<?xml version="1.0" encoding="utf-8"?>\n'
                "<!-- Marker for FlowPaper-style importers. Not used by the viewer. -->\n"
                "<UIConfig />\n",
                encoding="utf-8",
            )
        (work / "manifest.json").write_text(json.dumps({
            "generator": "django-pdf-flipbook",
            "pages": pages, "width": page_w, "height": page_h,
            "pdf": pdf_name, "search": has_text,
        }, indent=2), encoding="utf-8")

        # 4) swap into place
        old = None
        if output_dir.exists():
            old = output_dir.with_name(f".{output_dir.name}.old")
            if old.exists():
                shutil.rmtree(old)
            output_dir.rename(old)
        work.rename(output_dir)
        if old is not None:
            shutil.rmtree(old, ignore_errors=True)
        # mkdtemp creates 0700 folders; the web server must be able to read them
        for d in (output_dir, output_dir / "docs", output_dir / "assets"):
            d.chmod(0o755)
        done += 1
        report(done, total, "done")
    except Exception:
        shutil.rmtree(work, ignore_errors=True)
        raise

    return ConversionResult(output_dir, pages, page_w, page_h, has_text)


def build_zip(package_dir: str | Path, zip_path: str | Path) -> Path:
    """Zip the package with ``index.html`` at the root of the archive."""
    package_dir = Path(package_dir)
    zip_path = Path(zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = zip_path.with_name(f".{zip_path.name}.tmp")
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(package_dir.rglob("*")):
            if f.is_file() and f.name != ".DS_Store":
                # jpg/pdf are already compressed; storing them is much faster
                ctype = zipfile.ZIP_STORED if f.suffix.lower() in {".jpg", ".pdf"} else zipfile.ZIP_DEFLATED
                zf.write(f, f.relative_to(package_dir).as_posix(), compress_type=ctype)
    tmp.replace(zip_path)
    return zip_path

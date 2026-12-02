from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from pdf_flipbook.converter import ConversionError, build_zip, convert_pdf
from pdf_flipbook.models import Flipbook
from pdf_flipbook.runner import options_for, run_conversion


class Command(BaseCommand):
    help = (
        "Convert flipbooks. Either pass flipbook ids (uses the database), or "
        "--pdf FILE --out FOLDER to convert a file directly without the database."
    )

    def add_arguments(self, parser):
        parser.add_argument("ids", nargs="*", type=int, help="Flipbook ids to (re)convert.")
        parser.add_argument("--pending", action="store_true", help="Convert all pending, failed or stuck flipbooks.")
        parser.add_argument("--pdf", help="PDF file to convert directly.")
        parser.add_argument("--out", help="Output folder for --pdf.")
        parser.add_argument("--title", default="", help="Title for --pdf.")
        parser.add_argument("--zip", action="store_true", help="Also write OUT.zip for --pdf.")

    def handle(self, *args, **opts):
        if opts["pdf"]:
            return self._convert_file(opts)

        ids = list(opts["ids"])
        if opts["pending"]:
            for fb in Flipbook.objects.exclude(status=Flipbook.Status.DONE):
                if not fb.is_running:
                    ids.append(fb.pk)
        if not ids:
            raise CommandError("Nothing to do: pass ids, --pending, or --pdf/--out.")
        for pk in ids:
            self.stdout.write(f"Converting #{pk}…")
            run_conversion(pk)
            fb = Flipbook.objects.get(pk=pk)
            style = self.style.SUCCESS if fb.status == Flipbook.Status.DONE else self.style.ERROR
            self.stdout.write(style(f"  {fb.get_status_display()} {fb.error}".rstrip()))
        return None

    def _convert_file(self, opts):
        if not opts["out"]:
            raise CommandError("--out is required with --pdf")
        options = options_for(Flipbook(title=opts["title"] or Path(opts["pdf"]).stem))

        def progress(done, total, _msg):
            self.stdout.write(f"\r  {int(done * 100 / total):3d}%", ending="")
            self.stdout.flush()

        try:
            result = convert_pdf(opts["pdf"], opts["out"], options, progress)
            self.stdout.write("")
            if opts["zip"]:
                z = build_zip(result.output_dir, Path(opts["out"]).with_suffix(".zip"))
                self.stdout.write(f"  zip: {z}")
        except ConversionError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Done: {result.page_count} pages -> {result.output_dir}"))

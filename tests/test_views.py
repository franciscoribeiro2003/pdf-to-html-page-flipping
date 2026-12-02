import zipfile
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from pdf_flipbook.models import Flipbook

pytestmark = pytest.mark.django_db(transaction=True)  # runner dispatches on transaction commit


@pytest.fixture
def staff(django_user_model):
    return django_user_model.objects.create_user("staff", password="x", is_staff=True)


@pytest.fixture
def staff_client(client, staff):
    client.force_login(staff)
    return client


def upload(client, pdf_bytes, name="Revista_Novembro.pdf", **extra):
    f = SimpleUploadedFile(name, pdf_bytes, content_type="application/pdf")
    return client.post(reverse("pdf_flipbook:list"), {"pdf": f, "title": ""}, **extra)


def test_anonymous_is_redirected_to_login(client):
    r = client.get(reverse("pdf_flipbook:list"))
    assert r.status_code == 302
    assert "/admin/login/" in r["Location"]


def test_non_staff_is_forbidden(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("u", password="x"))
    assert client.get(reverse("pdf_flipbook:list")).status_code == 403


def test_upload_converts_and_serves(staff_client, pdf_bytes, staff):
    r = upload(staff_client, pdf_bytes)
    fb = Flipbook.objects.get()
    assert r.status_code == 302 and r["Location"] == fb.get_absolute_url()

    fb.refresh_from_db()
    assert fb.status == Flipbook.Status.DONE, fb.error
    assert fb.title == "Revista Novembro"
    assert fb.created_by == staff
    assert fb.page_count == 5 and fb.progress == 100
    assert (fb.output_dir / "index.html").exists()
    assert fb.viewer_url.endswith("/index.html")

    detail = staff_client.get(fb.get_absolute_url())
    assert detail.status_code == 200
    assert fb.viewer_url in detail.content.decode()

    status = staff_client.get(reverse("pdf_flipbook:status", args=[fb.pk])).json()
    assert status["status"] == "done" and status["zip_url"]

    z = staff_client.get(status["zip_url"])
    assert z.status_code == 200
    names = zipfile.ZipFile(BytesIO(b"".join(z.streaming_content))).namelist()
    assert "index.html" in names

    listing = staff_client.get(reverse("pdf_flipbook:list"))
    assert "Revista Novembro" in listing.content.decode()


def test_ajax_upload_returns_json(staff_client, pdf_bytes):
    r = upload(staff_client, pdf_bytes, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_rejects_non_pdf(staff_client):
    r = upload(staff_client, b"not a pdf at all", name="fake.pdf", HTTP_X_REQUESTED_WITH="XMLHttpRequest")
    assert r.status_code == 400
    assert "pdf" in r.json()["errors"]
    assert not Flipbook.objects.exists()


def test_broken_pdf_marks_failed(staff_client):
    upload(staff_client, b"%PDF-1.4\nbroken", name="broken.pdf")
    fb = Flipbook.objects.get()
    assert fb.status == Flipbook.Status.FAILED
    assert fb.error
    assert fb.viewer_url == ""


def test_reconvert_and_delete_remove_files(staff_client, pdf_bytes):
    upload(staff_client, pdf_bytes)
    fb = Flipbook.objects.get()
    out, zf, pdf = fb.output_dir, fb.zip_file, fb.pdf.path

    staff_client.post(reverse("pdf_flipbook:reconvert", args=[fb.pk]))
    fb.refresh_from_db()
    assert fb.status == Flipbook.Status.DONE

    staff_client.post(reverse("pdf_flipbook:delete", args=[fb.pk]))
    assert not Flipbook.objects.exists()
    assert not out.exists() and not zf.exists()
    import os
    assert not os.path.exists(pdf)


def test_admin_upload_starts_conversion(staff_client, pdf_bytes, staff):
    staff.is_superuser = True
    staff.save()
    f = SimpleUploadedFile("Admin.pdf", pdf_bytes, content_type="application/pdf")
    r = staff_client.post(reverse("admin:pdf_flipbook_flipbook_add"), {"title": "Pela admin", "pdf": f})
    assert r.status_code == 302
    fb = Flipbook.objects.get()
    assert fb.title == "Pela admin"
    assert fb.status == Flipbook.Status.DONE

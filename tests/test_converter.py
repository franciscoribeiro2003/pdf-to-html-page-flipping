import json
import zipfile

import pytest

from pdf_flipbook.converter import ConversionError, ConversionOptions, build_zip, convert_pdf, pdf_info


def test_pdf_info(pdf_file):
    info = pdf_info(pdf_file)
    assert info["pages"] == 5
    assert info["width"] == 420


def test_convert_creates_package(pdf_file, tmp_path):
    calls = []
    out = tmp_path / "out" / "book"
    result = convert_pdf(pdf_file, out, ConversionOptions(title="Revista <Teste>", page_width=400, thumb_width=80),
                         progress=lambda d, t, m: calls.append((d, t)))

    assert result.page_count == 5
    assert result.page_width == 400
    assert result.page_height == round(400 * 595 / 420)
    for n in range(1, 6):
        assert (out / "docs" / f"p-{n:03d}.jpg").exists()
        assert (out / "docs" / f"t-{n:03d}.jpg").exists()
    assert (out / "docs" / "Revista_Teste.pdf").exists()
    for asset in ("viewer.js", "viewer.css", "page-flip.browser.js"):
        assert (out / "assets" / asset).exists()
    assert (out / "UI_Zine.xml").exists()

    texts = json.loads((out / "docs" / "text.json").read_text())
    assert texts[1] == "Pagina 2"

    html = (out / "index.html").read_text()
    assert "<title>Revista &lt;Teste&gt;</title>" in html  # escaped
    assert '"pages": 5' in html
    assert "cdn." not in html  # self-contained

    assert calls[-1][0] == calls[-1][1]  # progress reaches 100%
    assert not list(out.parent.glob(".book.*"))  # temp folders cleaned


def test_reconvert_replaces_previous_package(pdf_file, tmp_path):
    out = tmp_path / "book"
    convert_pdf(pdf_file, out, ConversionOptions(page_width=200, thumb_width=60))
    (out / "stale.txt").write_text("old")
    convert_pdf(pdf_file, out, ConversionOptions(page_width=200, thumb_width=60))
    assert not (out / "stale.txt").exists()
    assert (out / "index.html").exists()


def test_options_can_disable_extras(pdf_file, tmp_path):
    out = tmp_path / "book"
    convert_pdf(pdf_file, out, ConversionOptions(page_width=200, thumb_width=60, include_pdf=False,
                                                 extract_text=False, flowpaper_compat=False))
    assert not (out / "docs" / "text.json").exists()
    assert not list((out / "docs").glob("*.pdf"))
    assert not (out / "UI_Zine.xml").exists()
    html = (out / "index.html").read_text()
    assert 'id="dlBtn" download data-tt="download" hidden' in html


def test_zip_has_index_at_root(pdf_file, tmp_path):
    out = tmp_path / "book"
    convert_pdf(pdf_file, out, ConversionOptions(page_width=200, thumb_width=60))
    z = build_zip(out, tmp_path / "book.zip")
    names = zipfile.ZipFile(z).namelist()
    assert "index.html" in names
    assert "UI_Zine.xml" in names
    assert "docs/p-001.jpg" in names


def test_rejects_non_pdf(tmp_path):
    bad = tmp_path / "x.pdf"
    bad.write_bytes(b"hello")
    with pytest.raises(ConversionError):
        convert_pdf(bad, tmp_path / "out")
    assert not (tmp_path / "out").exists()

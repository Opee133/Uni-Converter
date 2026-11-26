import pytest
from PIL import Image

from uniconverter.core import convert
from uniconverter.errors import ConversionError


def test_pdf_to_text(sample_pdf):
    [out] = convert(sample_pdf, "txt")
    text = out.read_text(encoding="utf-8")
    assert "Hello from page 1" in text and "Hello from page 2" in text


@pytest.mark.parametrize("fmt", ["png", "jpg"])
def test_pdf_to_images_one_per_page(sample_pdf, fmt):
    outputs = convert(sample_pdf, fmt)
    assert [p.name for p in outputs] == [f"report - page 1.{fmt}", f"report - page 2.{fmt}"]
    with Image.open(outputs[0]) as img:
        assert img.width > 1000  # 150 dpi of a Letter/A4 page


def test_pdf_to_docx(sample_pdf):
    [out] = convert(sample_pdf, "docx")
    assert out.suffix == ".docx" and out.stat().st_size > 0


def test_scanned_pdf_text_explains_ocr(tmp_path):
    import pymupdf

    path = tmp_path / "blank.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.save(path)
    doc.close()
    with pytest.raises(ConversionError, match="OCR"):
        convert(path, "txt")
    assert not (tmp_path / "blank.txt").exists()

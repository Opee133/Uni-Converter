"""PDF conversion: PyMuPDF for images/text, pdf2docx for Word."""

import logging
import warnings
from pathlib import Path

import pymupdf
from PIL import Image

from .errors import ConversionError
from .images import PIL_FORMATS, SAVE_OPTIONS
from .paths import unique_path


def open_pdf(src: Path) -> pymupdf.Document:
    try:
        doc = pymupdf.open(src)
    except Exception:
        raise ConversionError(f"{src.name} isn't a readable PDF. It may be damaged.") from None
    if doc.needs_pass:
        doc.close()
        raise ConversionError(
            f"{src.name} is password-protected. Remove the password first, then try again."
        )
    return doc


def pdf_to_images(src: Path, ext: str, out_dir: Path, stem: str | None = None,
                  dpi: int = 150) -> list[Path]:
    """Save every page as its own image: 'report - page 01.png', ..."""
    stem = stem or src.stem
    outputs = []
    with open_pdf(src) as doc:
        digits = len(str(doc.page_count))
        for number, page in enumerate(doc, start=1):
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            dst = unique_path(out_dir / f"{stem} - page {number:0{digits}d}.{ext}")
            img.save(dst, PIL_FORMATS[ext], **SAVE_OPTIONS.get(ext, {}))
            outputs.append(dst)
    return outputs


def pdf_to_text(src: Path, dst: Path) -> None:
    with open_pdf(src) as doc:
        pages = [page.get_text() for page in doc]
    text = "\n\n".join(p.strip() for p in pages)
    if not text.strip():
        raise ConversionError(
            f"No text found in {src.name}. It's probably scanned pictures of pages, "
            "which would need OCR. Try converting it to png instead."
        )
    dst.write_text(text + "\n", encoding="utf-8")


def pdf_to_docx(src: Path, dst: Path) -> None:
    open_pdf(src).close()  # friendly errors for damaged/locked files first

    # Imported here because it's slow to load (it pulls in OpenCV and NumPy).
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)  # it uses PyMuPDF's old "fitz" name
        from pdf2docx import Converter

    # pdf2docx switches on INFO logging for the whole program when imported; quiet it.
    logging.getLogger().setLevel(logging.WARNING)

    converter = Converter(str(src))
    try:
        converter.convert(str(dst))
    finally:
        converter.close()

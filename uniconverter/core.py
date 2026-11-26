"""One entry point that picks the right converter for each file."""

from collections.abc import Callable
from pathlib import Path

from .documents import convert_document
from .errors import ConversionError
from .formats import category_of, normalize, targets_for
from .images import convert_image, images_to_pdf
from .media import convert_media
from .options import clean
from .paths import clean_stem, unique_path
from .pdfs import pdf_to_docx, pdf_to_images, pdf_to_text


def _output_folder(src: Path, out_dir: Path | None) -> Path:
    folder = Path(out_dir) if out_dir else src.parent
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _check(src: Path, to: str) -> str:
    """Make sure `src` exists and can become `to`; return the file's category."""
    if not src.is_file():
        raise ConversionError(f"File not found: {src}")
    category = category_of(src)
    if category is None:
        raise ConversionError(f"{src.name}: {src.suffix or 'files without an extension'} isn't supported.")
    options = targets_for(src)
    if to not in options:
        raise ConversionError(
            f"{src.name} can't be converted to {to}. Options: {', '.join(options)}"
        )
    return category


def convert(src: Path | str, to: str, out_dir: Path | str | None = None,
            name: str | None = None, options: dict | None = None,
            on_progress: Callable[[float], None] | None = None) -> list[Path]:
    """Convert one file. Returns the file(s) created. Never touches the original.

    `name` is the output file name (without extension); default is the original's name.
    `options` are quality/size settings (see options.py); `on_progress` gets 0..1 for video/audio.
    """
    src = Path(src)
    to = normalize(to)
    category = _check(src, to)
    options = clean(options, category, to)
    stem = clean_stem(name, to) if name else src.stem
    folder = _output_folder(src, out_dir)

    if category == "pdf" and to in ("png", "jpg"):
        return pdf_to_images(src, to, folder, stem, dpi=options.get("dpi", 150))

    dst = unique_path(folder / f"{stem}.{to}")
    try:
        if category == "image":
            convert_image(src, dst, options)
        elif category in ("video", "audio"):
            convert_media(src, dst, options, on_progress)
        elif category in ("document", "spreadsheet", "presentation"):
            convert_document(src, dst)
        elif to == "txt":
            pdf_to_text(src, dst)
        else:
            pdf_to_docx(src, dst)
    except BaseException:
        dst.unlink(missing_ok=True)  # don't leave half-written files behind
        raise
    return [dst]


def combine_images_to_pdf(sources: list[Path | str], out_dir: Path | str | None = None,
                          name: str | None = None) -> Path:
    """Put several images into one PDF ('combined.pdf' next to the first image)."""
    sources = [Path(s) for s in sources]
    if not sources:
        raise ConversionError("No images given to combine.")
    for src in sources:
        if _check(src, "pdf") != "image":
            raise ConversionError(f"{src.name} isn't an image, so it can't go in the combined PDF.")

    stem = clean_stem(name, "pdf") if name else "combined"
    dst = unique_path(_output_folder(sources[0], out_dir) / f"{stem}.pdf")
    try:
        images_to_pdf(sources, dst)
    except BaseException:
        dst.unlink(missing_ok=True)
        raise
    return dst


def convert_in_helper(src: str, to: str, out_dir: str | None, name: str | None,
                      options: dict | None, progress_queue=None) -> list[Path]:
    """convert(), for running in a helper process: progress goes back through a queue."""
    report = (lambda fraction: progress_queue.put((src, fraction))) if progress_queue else None
    return convert(src, to, out_dir, name, options, report)

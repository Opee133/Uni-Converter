"""Image conversion with Pillow (+ pillow-heif for iPhone HEIC photos)."""

from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

from .errors import ConversionError
from .options import image_save_options

register_heif_opener()  # teaches Pillow to open .heic files

PIL_FORMATS = {
    "png": "PNG",
    "jpg": "JPEG",
    "webp": "WEBP",
    "bmp": "BMP",
    "gif": "GIF",
    "tiff": "TIFF",
    "ico": "ICO",
    "pdf": "PDF",
}
SAVE_OPTIONS = {
    "jpg": {"quality": 92, "optimize": True},
    "webp": {"quality": 90},
    "pdf": {"resolution": 150},
}
NO_TRANSPARENCY = {"jpg", "bmp", "pdf"}
SIMPLE_MODES = {"RGB", "RGBA", "L", "LA", "P", "1"}


def open_image(src: Path) -> Image.Image:
    try:
        return Image.open(src)
    except UnidentifiedImageError:
        raise ConversionError(
            f"{src.name} isn't a readable image. It may be damaged, or not really a {src.suffix} file."
        ) from None


def flatten(img: Image.Image, background=(255, 255, 255)) -> Image.Image:
    """Put a (possibly transparent) image on a white background and return it as RGB."""
    has_alpha = img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info
    if not has_alpha:
        return img.convert("RGB")
    rgba = img.convert("RGBA")
    canvas = Image.new("RGBA", rgba.size, (*background, 255))
    return Image.alpha_composite(canvas, rgba).convert("RGB")


def prepare(img: Image.Image, target: str) -> Image.Image:
    """Rotate by EXIF and switch to a color mode the target format can store."""
    img = ImageOps.exif_transpose(img)
    if target in NO_TRANSPARENCY:
        return flatten(img)
    if img.mode not in SIMPLE_MODES:  # e.g. CMYK, 16-bit
        return img.convert("RGBA" if "A" in img.getbands() else "RGB")
    return img


def shrink(img: Image.Image, longest: int | None) -> Image.Image:
    """Scale down so the longest side is at most `longest` px. Never scales up."""
    if not longest or max(img.size) <= longest:
        return img
    img = img.copy()
    img.thumbnail((longest, longest), Image.Resampling.LANCZOS)
    return img


def convert_image(src: Path, dst: Path, options: dict | None = None) -> None:
    options = options or {}
    target = dst.suffix.lstrip(".").lower()
    with open_image(src) as img:
        if getattr(img, "n_frames", 1) > 1 and target in ("gif", "webp"):
            # keep animation: GIF <-> animated WebP (resizing every frame isn't supported)
            img.save(dst, PIL_FORMATS[target], save_all=True)
            return
        save = image_save_options(target, options) if options else SAVE_OPTIONS.get(target, {})
        shrink(prepare(img, target), options.get("size")).save(dst, PIL_FORMATS[target], **save)


def images_to_pdf(sources: list[Path], dst: Path) -> None:
    """Combine several images into one PDF, one image per page, in the given order."""
    pages = []
    for src in sources:
        with open_image(src) as img:
            pages.append(prepare(img, "pdf"))
    first, *rest = pages
    first.save(dst, "PDF", save_all=True, append_images=rest, **SAVE_OPTIONS["pdf"])

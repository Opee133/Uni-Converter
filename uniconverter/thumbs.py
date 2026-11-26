"""Small square previews for the file list: photos, a page of a PDF, a frame of a video."""

import subprocess
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from .formats import category_of
from .images import open_image
from .tools import _NO_WINDOW, find_ffmpeg

SIZE = 80  # px; shown at 40, so it stays sharp on 200% screens


def _square(img: Image.Image) -> Image.Image:
    img = ImageOps.exif_transpose(img).convert("RGB")
    return ImageOps.fit(img, (SIZE, SIZE), Image.Resampling.LANCZOS)


def thumbnail(path: Path) -> Image.Image | None:
    """A preview, or None when the file has nothing to show (audio, Office files) or fails."""
    kind = category_of(path)
    try:
        if kind == "image":
            with open_image(path) as img:
                img.draft("RGB", (SIZE * 2, SIZE * 2))  # JPEGs decode at a fraction of full size
                return _square(img)
        if kind == "pdf":
            import pymupdf

            with pymupdf.open(path) as doc:
                page = doc[0]
                zoom = SIZE * 2 / max(page.rect.width, page.rect.height)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
                return _square(Image.frombytes("RGB", (pix.width, pix.height), pix.samples))
        if kind == "video":
            for seek in ("1", "0"):  # a second in skips black intros; very short clips need 0
                frame = subprocess.run(
                    [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-ss", seek, "-i", str(path),
                     "-frames:v", "1", "-vf", f"scale={SIZE * 2}:-2", "-f", "image2pipe", "-c:v", "png",
                     "-"],
                    capture_output=True, timeout=15, stdin=subprocess.DEVNULL, creationflags=_NO_WINDOW,
                ).stdout
                if frame:
                    return _square(Image.open(BytesIO(frame)))
    except Exception:  # a preview is a nicety: never let it break anything
        return None
    return None

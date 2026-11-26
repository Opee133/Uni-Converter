import pymupdf
import pytest
from PIL import Image

from uniconverter.core import combine_images_to_pdf, convert
from uniconverter.errors import ConversionError


def test_transparent_png_to_jpg_gets_white_background(transparent_png):
    [out] = convert(transparent_png, "jpg")
    assert out.name == "logo.jpg"
    with Image.open(out) as img:
        assert img.mode == "RGB"
        r, g, b = img.getpixel((35, 10))  # the transparent half
        assert min(r, g, b) > 240  # white, not black


def test_png_to_webp_keeps_transparency(transparent_png):
    [out] = convert(transparent_png, "webp")
    with Image.open(out) as img:
        assert img.mode == "RGBA"
        assert img.getpixel((35, 10))[3] == 0


@pytest.mark.parametrize("fmt", ["png", "bmp", "gif", "tiff", "ico", "pdf"])
def test_every_image_target_works(transparent_png, fmt):
    [out] = convert(transparent_png, "jpg")  # start from a jpg so png is a valid target
    [result] = convert(out, fmt)
    assert result.suffix == f".{fmt}" and result.stat().st_size > 0


def test_never_overwrites_and_never_modifies_original(transparent_png):
    original = transparent_png.read_bytes()
    first = convert(transparent_png, "jpg")[0]
    second = convert(transparent_png, "jpg")[0]
    third = convert(transparent_png, "jpg")[0]
    assert [p.name for p in (first, second, third)] == ["logo.jpg", "logo (1).jpg", "logo (2).jpg"]
    assert transparent_png.read_bytes() == original


def test_output_folder_is_created(transparent_png, tmp_path):
    [out] = convert(transparent_png, "jpg", tmp_path / "out" / "nested")
    assert out.parent == tmp_path / "out" / "nested"


def test_fake_image_gives_friendly_error(tmp_path):
    fake = tmp_path / "notreally.png"
    fake.write_text("hello")
    with pytest.raises(ConversionError, match="isn't a readable image"):
        convert(fake, "jpg")
    assert not (tmp_path / "notreally.jpg").exists()  # no half-written leftovers


def test_combine_images_into_one_pdf(transparent_png, tmp_path):
    second = tmp_path / "second.jpg"
    Image.new("RGB", (30, 50), "blue").save(second)
    out = combine_images_to_pdf([transparent_png, second])
    assert out.name == "combined.pdf"
    with pymupdf.open(out) as doc:
        assert doc.page_count == 2


def test_heic_roundtrip(transparent_png):
    from pillow_heif import from_pillow

    heic = transparent_png.with_suffix(".heic")
    with Image.open(transparent_png) as img:
        from_pillow(img.convert("RGB")).save(heic)
    [out] = convert(heic, "jpg")
    with Image.open(out) as img:
        assert img.size == (40, 20)

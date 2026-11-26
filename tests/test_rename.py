import pytest

from uniconverter.cli import main
from uniconverter.core import combine_images_to_pdf, convert
from uniconverter.errors import ConversionError
from uniconverter.paths import clean_stem


@pytest.mark.parametrize("typed, ext, expected", [
    ("beach day", "jpg", "beach day"),
    ("  beach day  ", "jpg", "beach day"),
    ("beach day.jpg", "jpg", "beach day"),    # typed the extension too
    ("beach day.JPEG", "jpg", "beach day"),   # ...in another spelling
    ("v1.2 final", "pdf", "v1.2 final"),       # dots that aren't the extension stay
    ("notes.txt", "pdf", "notes.txt"),         # a different extension stays
    ("trailing dots...", None, "trailing dots"),
])
def test_clean_stem_accepts(typed, ext, expected):
    assert clean_stem(typed, ext) == expected


@pytest.mark.parametrize("typed, message", [
    ("", "empty"),
    ("   ", "empty"),
    ("a/b", "can't contain /"),
    ('what?"', 'can\'t contain " ?'),
    ("CON", "reserves"),
    ("nul.txt", "reserves"),
    ("x" * 201, "too long"),
])
def test_clean_stem_rejects(typed, message):
    with pytest.raises(ConversionError, match=message.replace("?", r"\?")):
        clean_stem(typed, "jpg")


def test_convert_with_custom_name(transparent_png):
    [out] = convert(transparent_png, "jpg", name="My Logo")
    assert out.name == "My Logo.jpg"
    [again] = convert(transparent_png, "jpg", name="My Logo.jpg")
    assert again.name == "My Logo (1).jpg"  # custom names still never overwrite


def test_pdf_pages_use_custom_name(sample_pdf):
    outputs = convert(sample_pdf, "png", name="slides")
    assert [p.name for p in outputs] == ["slides - page 1.png", "slides - page 2.png"]


def test_merge_with_custom_name(transparent_png):
    out = combine_images_to_pdf([transparent_png, transparent_png], name="album")
    assert out.name == "album.pdf"


def test_bad_name_creates_nothing(transparent_png):
    with pytest.raises(ConversionError):
        convert(transparent_png, "jpg", name="a*b")
    assert sorted(p.name for p in transparent_png.parent.iterdir()) == ["logo.png"]


def test_cli_name(transparent_png, capsys):
    assert main([str(transparent_png), "--to", "jpg", "--name", "cli name"], gui_fallback=False) == 0
    assert (transparent_png.parent / "cli name.jpg").exists()


def test_cli_name_needs_single_file(transparent_png, capsys):
    assert main([str(transparent_png), str(transparent_png), "--to", "jpg", "-n", "x"],
                gui_fallback=False) == 2

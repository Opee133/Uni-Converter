from pathlib import Path

import pytest

from uniconverter.core import convert
from uniconverter.errors import ConversionError
from uniconverter.formats import category_of, common_targets, normalize, targets_for
from uniconverter.paths import unique_path


def test_unique_path_free_name_is_kept(tmp_path):
    assert unique_path(tmp_path / "photo.jpg") == tmp_path / "photo.jpg"


def test_unique_path_counts_up(tmp_path):
    (tmp_path / "photo.jpg").touch()
    assert unique_path(tmp_path / "photo.jpg").name == "photo (1).jpg"
    (tmp_path / "photo (1).jpg").touch()
    assert unique_path(tmp_path / "photo.jpg").name == "photo (2).jpg"


def test_normalize_aliases():
    assert normalize(".JPEG") == "jpg"
    assert normalize("tif") == "tiff"


def test_own_format_only_when_reencoding_helps():
    assert targets_for(Path("a.png"))[-1] == "png"  # resize / recompress, listed last
    assert targets_for(Path("a.jpeg"))[-1] == "jpg"
    assert "mp4" in targets_for(Path("a.mp4"))  # shrink a video
    assert "bmp" not in targets_for(Path("a.bmp"))
    assert "docx" not in targets_for(Path("a.docx"))
    assert "jpg" in targets_for(Path("a.png"))


def test_categories():
    assert category_of(Path("a.HEIC")) == "image"
    assert category_of(Path("a.mkv")) == "video"
    assert category_of(Path("a.xlsx")) == "spreadsheet"
    assert category_of(Path("a.xyz")) is None


def test_common_targets():
    both_images = common_targets([Path("a.png"), Path("b.jpg")])
    assert "png" in both_images and "jpg" in both_images  # each can re-encode to its own
    assert "webp" in both_images
    assert "bmp" in common_targets([Path("a.png"), Path("b.jpg")])
    assert "gif" not in common_targets([Path("a.gif"), Path("b.jpg")])
    assert common_targets([Path("a.png"), Path("b.docx")]) == ["pdf"]
    assert "pdf" in common_targets([Path("a.png"), Path("b.docx")])
    assert common_targets([Path("a.mp3"), Path("b.png")]) == []


def test_missing_file_gives_friendly_error(tmp_path):
    with pytest.raises(ConversionError, match="not found"):
        convert(tmp_path / "nope.png", "jpg")


def test_unsupported_target_lists_options(transparent_png):
    with pytest.raises(ConversionError, match="Options:.*jpg"):
        convert(transparent_png, "mp3")

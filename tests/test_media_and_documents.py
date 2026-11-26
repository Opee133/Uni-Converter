import pytest

from uniconverter.core import convert

from .conftest import needs_ffmpeg, needs_libreoffice


@needs_ffmpeg
@pytest.mark.parametrize("fmt", ["mp3", "wav", "gif", "webm", "mkv"])
def test_video_conversions(sample_video, fmt):
    [out] = convert(sample_video, fmt)
    assert out.suffix == f".{fmt}" and out.stat().st_size > 0


@needs_ffmpeg
def test_audio_to_audio(sample_video):
    [wav] = convert(sample_video, "wav")
    [mp3] = convert(wav, "mp3")
    assert mp3.stat().st_size > 0


@needs_ffmpeg
def test_media_never_overwrites(sample_video):
    first = convert(sample_video, "mp3")[0]
    second = convert(sample_video, "mp3")[0]
    assert second.name == "clip (1).mp3" and first.exists()


@needs_libreoffice
@pytest.mark.parametrize("fmt", ["xlsx", "pdf"])
def test_spreadsheet_conversions(sample_csv, fmt):
    [out] = convert(sample_csv, fmt)
    assert out.suffix == f".{fmt}" and out.stat().st_size > 0


@needs_libreoffice
def test_document_roundtrip_to_docx_and_back_to_text(sample_csv, tmp_path):
    rtf = tmp_path / "note.rtf"
    rtf.write_text(r"{\rtf1\ansi Hello from RTF\par}", encoding="ascii")
    [docx] = convert(rtf, "docx")
    [txt] = convert(docx, "txt")
    assert "Hello from RTF" in txt.read_text(encoding="utf-8-sig")

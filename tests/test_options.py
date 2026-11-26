import json
import shutil
import subprocess

import pytest

from PIL import Image

from uniconverter.core import convert
from uniconverter.media import convert_media
from uniconverter.options import PRESETS, clean, ffmpeg_args, option_fields, presets_for
from uniconverter.tools import find_ffmpeg, parse_duration, parse_progress

from .conftest import needs_ffmpeg


def _video_info(path):
    probe = shutil.which("ffprobe")
    if probe is None:
        pytest.skip("ffprobe not installed")
    out = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=codec_name,height", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)["streams"][0]


def test_option_fields_depend_on_kind_and_format():
    assert option_fields("image", "jpg") == ["quality", "size"]
    assert option_fields("image", "png") == ["size"]
    assert option_fields("video", "mov") == ["quality", "size", "proxy"]
    assert option_fields("video", "mp3") == ["quality"]
    assert option_fields("pdf", "png") == ["dpi"]
    assert option_fields("pdf", "docx") == []


def test_clean_drops_options_that_dont_apply():
    assert clean({"quality": "small", "dpi": 300, "size": 1920}, "image", "png") == {"size": 1920}
    assert clean({"quality": "loud"}, "image", "jpg") == {}


def test_ffmpeg_args():
    assert "-crf" in ffmpeg_args("mp4", {"quality": "high"})
    assert ffmpeg_args("mp4", {"quality": "high"})[ffmpeg_args("mp4", {"quality": "high"}).index("-crf") + 1] == "18"
    assert "scale=-2:'min(720,ih)'" in ffmpeg_args("mp4", {"size": 720})
    assert "dnxhr_lb" in ffmpeg_args("mov", {"proxy": True})
    assert ffmpeg_args("mp3", {"quality": "small"})[-1] == "128k"
    assert ffmpeg_args("wav", {"rate": 48000})[-1] == "48000"


def test_presets_are_valid():
    for preset in PRESETS:
        for kind in preset.kinds:
            assert clean(preset.options, kind, preset.format) == preset.options, preset.id
    assert [p.id for p in presets_for("pdf")] == ["sharp_pages"]


def test_image_quality_and_size(tmp_path):
    src = tmp_path / "big.png"
    Image.effect_noise((3000, 2000), 60).convert("RGB").save(src)
    [small] = convert(src, "jpg", name="small", options={"quality": "small", "size": 1280})
    [high] = convert(src, "jpg", name="high", options={"quality": "high"})
    with Image.open(small) as img:
        assert img.size == (1280, 853)
    assert small.stat().st_size < high.stat().st_size


def test_image_never_scaled_up(transparent_png):
    [out] = convert(transparent_png, "png", options={"size": 1920})
    assert out.name == "logo (1).png"  # same format: a new file, the original untouched
    with Image.open(out) as img:
        assert img.size == (40, 20)


def test_pdf_dpi(sample_pdf):
    [low, *_] = convert(sample_pdf, "png", name="low")
    [sharp, *_] = convert(sample_pdf, "png", name="sharp", options={"dpi": 300})
    with Image.open(low) as a, Image.open(sharp) as b:
        assert b.width == a.width * 2


def test_parse_ffmpeg_output():
    assert parse_duration("  Duration: 00:01:23.45, start: 0.000000, bitrate: 1 kb/s") == 83.45
    assert parse_duration("Stream #0:0: Video") is None
    assert parse_progress("out_time_us=2500000\n") == 2.5
    assert parse_progress("out_time_us=N/A") is None
    assert parse_progress("frame=12") is None


@needs_ffmpeg
def test_video_size_and_progress(sample_video):
    seen = []
    [out] = convert(sample_video, "mp4", options={"size": 480}, on_progress=seen.append)
    assert out.name == "clip (1).mp4"  # shrinking an MP4 into a new MP4
    assert _video_info(out)["height"] == 120  # never scaled up past the original
    assert seen and seen[-1] == 1.0 and seen == sorted(seen)
    small = out.with_name("tiny.mp4")
    convert_media(sample_video, small, {"size": 72})  # any height works at the engine level
    assert _video_info(small)["height"] == 72


@needs_ffmpeg
def test_editing_proxy(tmp_path):
    src = tmp_path / "a7s_clip.mp4"  # DNxHR needs at least 256x120, like any real footage
    subprocess.run([find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                    "testsrc=duration=1:size=320x240:rate=25", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    str(src)], check=True)
    [out] = convert(src, "mov", options={"proxy": True})
    assert _video_info(out)["codec_name"] == "dnxhd"

"""The window's wording helpers: no window needed."""

from pathlib import Path

from uniconverter.wording import (clip, default_target, describe_files, human_size, plan_sentence,
                                  size_change, time_left)


def test_describe_files_uses_the_kind_when_all_match():
    assert describe_files([Path("a.png"), Path("b.heic")]) == "2 images"
    assert describe_files([Path("a.pdf")]) == "1 PDF"
    assert describe_files([Path("a.mp3"), Path("b.wav")]) == "2 audio files"
    assert describe_files([Path("a.png"), Path("b.mp4")]) == "2 files"


def test_plan_sentence():
    imgs = [Path("a.png"), Path("b.png"), Path("c.png")]
    pdf = Path("report.pdf")
    same = {p: ("jpg", {}) for p in imgs}
    assert plan_sentence(same, None, [], None) == \
        "Convert 3 images to JPG and save them next to the originals."
    assert plan_sentence({imgs[0]: ("webp", {})}, Path("D:/Exports"), [], None) == \
        "Convert 1 image to WEBP and save it in Exports."
    mixed = {pdf: ("png", {}), imgs[0]: ("webp", {}), imgs[1]: ("webp", {})}
    assert plan_sentence(mixed, None, [], None) == \
        "Convert 2 images to WEBP and 1 PDF to PNG, and save them next to the originals."
    merge = {p: ("pdf", {}) for p in imgs}
    assert plan_sentence(merge, None, imgs, "album") == \
        "Combine 3 images into album.pdf and save it next to the originals."
    assert plan_sentence({**merge, pdf: ("docx", {})}, None, imgs, "album") == \
        "Combine 3 images into album.pdf, convert 1 PDF to DOCX, and save them next to the originals."


def test_plan_sentence_mentions_options():
    clips = {Path("a.mp4"): ("mp4", {"quality": "small", "size": 720}),
             Path("b.mov"): ("mp4", {"quality": "small", "size": 720})}
    assert plan_sentence(clips, None, [], None) == \
        "Convert 2 videos to MP4 (720p, small) and save them next to the originals."
    proxy = {Path("a.mp4"): ("mov", {"proxy": True, "size": 1080})}
    assert "1 video to MOV (editing proxy, 1080p)" in plan_sentence(proxy, None, [], None)


def test_size_change_and_time_left():
    assert size_change(2_400_000, 640_000) == "2.3 MB → 625.0 KB, 73% smaller"
    assert size_change(1000, 1100).endswith("10% bigger")
    assert time_left(10, 0.5) == "0:10 left"
    assert time_left(0.5, 0.5) == ""  # too early to guess
    assert time_left(3600, 0.5) == "1:00:00 left"


def test_default_target_remembers_per_kind():
    assert default_target(Path("a.png"), {"image": "webp"}) == "webp"
    assert default_target(Path("a.webp"), {"image": "webp"}) == "png"  # prefers a real change
    assert default_target(Path("a.pdf"), {}) == "docx"


def test_clip_keeps_start_and_extension():
    name = "a very long holiday photo name from the beach trip.jpg"
    clipped = clip(name, 30)
    assert len(clipped) == 30 and clipped.endswith("trip.jpg") and "…" in clipped
    assert clip("short.png", 30) == "short.png"


def test_human_size():
    assert human_size(512) == "512 B"
    assert human_size(2048) == "2.0 KB"

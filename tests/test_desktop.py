"""The desktop extras: one window for every launch, right-click menu entries, thumbnails."""

import time

import pytest

from uniconverter import instance, shellmenu, thumbs

from .conftest import needs_ffmpeg


@pytest.fixture
def private_instance(tmp_path, monkeypatch):
    monkeypatch.setattr(instance, "INFO_FILE", tmp_path / "instance.json")
    monkeypatch.setattr(instance, "PORT", 48700 + (time.time_ns() // 1000) % 200)
    server = instance.claim()
    assert server is not None
    yield server
    server.close()


def test_second_launch_hands_files_to_the_first(private_instance):
    received = []
    private_instance.on_message = received.append
    assert instance.claim() is None  # only one window
    assert instance.send(["C:/a.png", "C:/b.png"], "jpg")
    deadline = time.monotonic() + 3
    while not received and time.monotonic() < deadline:
        time.sleep(0.02)
    assert received == [{"files": ["C:/a.png", "C:/b.png"], "to": "jpg"}]


def test_messages_without_the_token_are_ignored(private_instance):
    import json
    import socket

    received = []
    private_instance.on_message = received.append
    with socket.create_connection(("127.0.0.1", instance.PORT)) as conn:
        conn.sendall(json.dumps({"token": "guess", "files": ["C:/x.png"]}).encode())
    time.sleep(0.3)
    assert received == []


def test_menu_entries_skip_the_files_own_format():
    entries = menu_entries = shellmenu.menu_entries("jpeg", '"UniConverter.exe"')
    labels = [label for _key, label, _cmd in menu_entries]
    assert labels[0] == "Open in Uni-Converter"
    assert "Convert to JPG" not in labels and "Convert to PNG" in labels
    assert entries[1][2] == '"UniConverter.exe" "%1" --to png --quick'


def test_thumbnails(transparent_png, sample_pdf):
    assert thumbs.thumbnail(transparent_png).size == (thumbs.SIZE, thumbs.SIZE)
    assert thumbs.thumbnail(sample_pdf).size == (thumbs.SIZE, thumbs.SIZE)


@needs_ffmpeg
def test_video_thumbnail(sample_video):
    assert thumbs.thumbnail(sample_video).size == (thumbs.SIZE, thumbs.SIZE)


def test_no_thumbnail_for_audio_or_broken_files(tmp_path):
    broken = tmp_path / "broken.jpg"
    broken.write_bytes(b"not an image")
    assert thumbs.thumbnail(broken) is None
    assert thumbs.thumbnail(tmp_path / "song.mp3") is None

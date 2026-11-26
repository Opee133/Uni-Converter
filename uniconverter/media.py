"""Video and audio conversion with FFmpeg."""

from collections.abc import Callable
from pathlib import Path

from .options import ffmpeg_args
from .tools import find_ffmpeg, run_ffmpeg


def convert_media(src: Path, dst: Path, options: dict | None = None,
                  on_progress: Callable[[float], None] | None = None) -> None:
    target = dst.suffix.lstrip(".").lower()
    cmd = [
        find_ffmpeg(),
        "-hide_banner", "-loglevel", "info" if on_progress else "error",
        "-nostdin",
        "-n",  # never overwrite: fail instead
        "-i", str(src),
        *ffmpeg_args(target, options or {}),
        str(dst),
    ]
    run_ffmpeg(cmd, on_progress)

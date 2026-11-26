"""Finding and running the external engines (FFmpeg, LibreOffice)."""

import os
import re
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable
from pathlib import Path

from .errors import ConversionError

# Stops a black console window from flashing up when the GUI runs FFmpeg/LibreOffice.
_NO_WINDOW = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def _find(name: str, fallbacks: list[Path]) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    for path in fallbacks:
        if path.is_file():
            return str(path)
    return None


def _winget_links(name: str) -> list[Path]:
    """winget puts a shortcut here; it works even before the PATH change reaches this app."""
    base = os.environ.get("LOCALAPPDATA")
    return [Path(base) / "Microsoft" / "WinGet" / "Links" / f"{name}.exe"] if base else []


def find_ffmpeg() -> str:
    exe = _find("ffmpeg", [Path(r"C:\ffmpeg\bin\ffmpeg.exe"), *_winget_links("ffmpeg")])
    if exe is None:
        raise ConversionError(
            "FFmpeg isn't installed: run  winget install Gyan.FFmpeg  then restart Uni-Converter."
        )
    return exe


def find_soffice() -> str:
    program_dirs = [os.environ.get(var) for var in ("ProgramFiles", "ProgramFiles(x86)")]
    fallbacks = [Path(d) / "LibreOffice" / "program" / "soffice.exe" for d in program_dirs if d]
    exe = _find("soffice", fallbacks)
    if exe is None:
        raise ConversionError(
            "LibreOffice isn't installed: run  winget install TheDocumentFoundation.LibreOffice"
            "  then restart Uni-Converter."
        )
    return exe


def run(cmd: list[str], name: str, timeout: float | None = None) -> None:
    """Run an engine; raise ConversionError with the engine's own message if it fails."""
    try:
        result = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        raise ConversionError(f"{name} took too long and was stopped.") from None
    except OSError as exc:
        raise ConversionError(f"Couldn't start {name}: {exc}") from None

    if result.returncode != 0:
        lines = (result.stderr or result.stdout).strip().splitlines()
        detail = "\n".join(lines[-3:]) or f"exit code {result.returncode}"
        raise ConversionError(f"{name} failed: {detail}")


DURATION = re.compile(r"Duration: (\d+):(\d\d):(\d\d(?:\.\d+)?)")


def parse_duration(line: str) -> float | None:
    """'  Duration: 00:01:23.45, start: ...' -> 83.45 seconds."""
    match = DURATION.search(line)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def parse_progress(line: str) -> float | None:
    """An FFmpeg '-progress' line 'out_time_us=12345678' -> seconds done."""
    key, _, value = line.strip().partition("=")
    if key in ("out_time_us", "out_time_ms") and value.lstrip("-").isdigit():
        return max(0, int(value)) / 1_000_000  # both are microseconds, despite the name
    return None


def run_ffmpeg(cmd: list[str], on_progress: Callable[[float], None] | None = None) -> None:
    """Run FFmpeg, reporting progress (0..1) as it goes; raise ConversionError if it fails.

    FFmpeg prints the input's duration on stderr and, with '-progress pipe:1', how far it
    has got on stdout. Both are read at once so neither pipe can fill up and stall it.
    """
    if on_progress is None:
        run(cmd, "FFmpeg")
        return
    cmd = [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]]
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, encoding="utf-8",
                                errors="replace", creationflags=_NO_WINDOW)
    except OSError as exc:
        raise ConversionError(f"Couldn't start FFmpeg: {exc}") from None

    duration: list[float] = []
    errors: list[str] = []

    def read_stderr() -> None:
        for line in proc.stderr:
            if not duration and (found := parse_duration(line)):
                duration.append(found)
            errors.append(line.rstrip())
            del errors[:-20]  # keep the last few lines for the error message

    reader = threading.Thread(target=read_stderr, daemon=True)
    reader.start()
    for line in proc.stdout:
        done = parse_progress(line)
        if done is not None and duration and duration[0] > 0:
            on_progress(min(done / duration[0], 1.0))
    proc.wait()
    reader.join(timeout=5)
    if proc.returncode != 0:
        detail = "\n".join(line for line in errors if line.strip())[-600:] or f"exit code {proc.returncode}"
        raise ConversionError(f"FFmpeg failed: {detail.splitlines()[-1]}")
    on_progress(1.0)


# Which engine each kind of file needs, and the winget package that installs it.
ENGINES = {
    "FFmpeg": {"kinds": {"video", "audio"}, "find": find_ffmpeg, "winget": "Gyan.FFmpeg"},
    "LibreOffice": {"kinds": {"document", "spreadsheet", "presentation"}, "find": find_soffice,
                    "winget": "TheDocumentFoundation.LibreOffice"},
}


def missing_engines() -> set[str]:
    """Engines that aren't installed right now, e.g. {"FFmpeg"}."""
    missing = set()
    for name, engine in ENGINES.items():
        try:
            engine["find"]()
        except ConversionError:
            missing.add(name)
    return missing


def engine_for(kind: str) -> str | None:
    return next((name for name, engine in ENGINES.items() if kind in engine["kinds"]), None)


def install_with_winget(engine: str) -> None:
    """Open a console window that installs the engine with winget (it may ask for permission)."""
    package = ENGINES[engine]["winget"]
    subprocess.Popen(
        ["cmd", "/c", "winget", "install", "-e", "--id", package,
         "--accept-source-agreements", "--accept-package-agreements", "&&", "pause"],
        creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
    )

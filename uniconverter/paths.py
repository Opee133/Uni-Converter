"""Choosing output file names without ever overwriting anything."""

from pathlib import Path

from .errors import ConversionError
from .formats import normalize

INVALID_CHARS = set('<>:"/\\|?*')
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL",
                  *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
MAX_NAME_LENGTH = 200


def clean_stem(name: str, ext: str | None = None) -> str:
    """Check a file name the user typed and return it without extension.

    'Holiday.JPEG' with ext 'jpg' -> 'Holiday'. Raises ConversionError if Windows won't allow it.
    """
    stem = name.strip()
    bad = sorted(set(stem) & INVALID_CHARS)
    if bad or any(ord(ch) < 32 for ch in stem):
        shown = " ".join(bad) if bad else "control characters"
        raise ConversionError(f'A file name can\'t contain {shown}  (not allowed: \\ / : * ? " < > |)')
    if ext and normalize(Path(stem).suffix) == normalize(ext):
        stem = stem[: -len(Path(stem).suffix)]  # they typed the extension too
    stem = stem.rstrip(". ")  # Windows silently drops trailing dots/spaces
    if not stem:
        raise ConversionError("The file name can't be empty.")
    if len(stem) > MAX_NAME_LENGTH:
        raise ConversionError(f"That file name is too long (max {MAX_NAME_LENGTH} characters).")
    if stem.split(".")[0].upper() in RESERVED_NAMES:
        raise ConversionError(f"“{stem}” is a name Windows reserves for devices. Pick another name.")
    return stem


def unique_path(path: Path) -> Path:
    """Return `path` if it's free, otherwise `name (1).ext`, `name (2).ext`, ..."""
    if not path.exists():
        return path
    n = 1
    while True:
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        if not candidate.exists():
            return candidate
        n += 1

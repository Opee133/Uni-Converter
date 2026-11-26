"""The format table: which file types we read, and what each can become."""

from pathlib import Path

# (category, input extensions, output formats)
CATEGORIES: list[tuple[str, set[str], tuple[str, ...]]] = [
    (
        "image",
        {"png", "jpg", "webp", "bmp", "gif", "tiff", "ico", "heic"},
        ("png", "jpg", "webp", "bmp", "gif", "tiff", "ico", "pdf"),
    ),
    (
        "video",
        {"mp4", "mov", "mkv", "avi", "webm", "m4v", "wmv", "flv"},
        ("mp4", "mkv", "mov", "webm", "avi", "gif", "mp3", "wav", "flac", "m4a", "ogg"),
    ),
    (
        "audio",
        {"mp3", "wav", "flac", "aac", "m4a", "ogg", "opus", "wma"},
        ("mp3", "wav", "flac", "m4a", "aac", "ogg", "opus"),
    ),
    (
        "document",
        {"docx", "doc", "odt", "rtf"},
        ("pdf", "docx", "odt", "rtf", "txt"),
    ),
    (
        "spreadsheet",
        {"xlsx", "xls", "ods", "csv"},
        ("pdf", "xlsx", "ods", "csv"),
    ),
    (
        "presentation",
        {"pptx", "ppt", "odp"},
        ("pdf", "pptx", "odp"),
    ),
    (
        "pdf",
        {"pdf"},
        ("docx", "txt", "png", "jpg"),
    ),
]

# Different spellings of the same format.
ALIASES = {"jpeg": "jpg", "tif": "tiff", "heif": "heic"}

# extension -> (category, outputs), built from the table above.
FORMAT_TABLE: dict[str, tuple[str, tuple[str, ...]]] = {
    ext: (category, outputs) for category, inputs, outputs in CATEGORIES for ext in inputs
}


def normalize(ext: str) -> str:
    """'.JPEG' -> 'jpg'."""
    ext = ext.lower().lstrip(".")
    return ALIASES.get(ext, ext)


def all_input_extensions() -> list[str]:
    """Every extension we can open, including aliases (for file dialogs)."""
    return sorted(set(FORMAT_TABLE) | set(ALIASES))


def category_of(path: Path) -> str | None:
    entry = FORMAT_TABLE.get(normalize(path.suffix))
    return entry[0] if entry else None


# Formats where converting to the same format is useful: it re-encodes, which is how you
# shrink, resize or recompress (e.g. a big MP4 into a small MP4). Others would just be a copy.
REENCODE = {"mp4", "mov", "mkv", "webm", "avi", "jpg", "png", "webp", "mp3", "m4a", "ogg", "opus"}


def targets_for(path: Path) -> list[str]:
    """Formats this file can be converted to, in table order.

    Its own format is included only when re-encoding is useful (see REENCODE), listed last.
    """
    ext = normalize(path.suffix)
    entry = FORMAT_TABLE.get(ext)
    if entry is None:
        return []
    others = [fmt for fmt in entry[1] if fmt != ext]
    return others + ([ext] if ext in REENCODE and ext in entry[1] else [])


def common_targets(paths: list[Path]) -> list[str]:
    """Formats that *every* file in the list can be converted to, in table order."""
    if not paths:
        return []
    common = targets_for(paths[0])
    for path in paths[1:]:
        allowed = set(targets_for(path))
        common = [fmt for fmt in common if fmt in allowed]
    return common

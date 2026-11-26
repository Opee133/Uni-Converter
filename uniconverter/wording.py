"""The words the window shows: counts, sizes, plans and results. No window needed to test."""

from pathlib import Path

from .errors import describe
from .formats import CATEGORIES, category_of, normalize, targets_for

KIND_ORDER = [category for category, _inputs, _outputs in CATEGORIES]
NOUNS = {  # category -> (one, many), for sentences like "Convert 3 images to JPG"
    "image": ("image", "images"), "video": ("video", "videos"), "audio": ("audio file", "audio files"),
    "document": ("document", "documents"), "spreadsheet": ("spreadsheet", "spreadsheets"),
    "presentation": ("presentation", "presentations"), "pdf": ("PDF", "PDFs"),
}
GROUP_TITLES = {"image": "Images", "video": "Videos", "audio": "Audio", "document": "Documents",
                "spreadsheet": "Spreadsheets", "presentation": "Presentations", "pdf": "PDFs"}
QUALITY_LABELS = {"high": "High", "balanced": "Balanced", "small": "Small"}


def human_size(n_bytes: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n_bytes < 1024 or unit == "GB":
            return f"{n_bytes:.0f} {unit}" if unit == "B" else f"{n_bytes:.1f} {unit}"
        n_bytes /= 1024


def size_change(before: int, after: int) -> str:
    """'2.4 MB → 640.0 KB, 73% smaller'."""
    text = f"{human_size(before)} → {human_size(after)}"
    if before <= 0:
        return text
    change = round((after - before) / before * 100)
    if change == 0:
        return f"{text}, same size"
    return f"{text}, {abs(change)}% {'smaller' if change < 0 else 'bigger'}"


def describe_files(paths: list[Path]) -> str:
    """'3 images', '1 PDF', '4 files' (mixed kinds)."""
    n = len(paths)
    kinds = {category_of(p) for p in paths}
    one, many = NOUNS.get(kinds.pop(), ("file", "files")) if len(kinds) == 1 else ("file", "files")
    return f"{n} {one if n == 1 else many}"


def describe_options(kind: str, fmt: str, options: dict) -> str:
    """A short note for the plan sentence: '720p, small', 'max 1920 px', 'editing proxy'."""
    notes = []
    if options.get("proxy"):
        notes.append("editing proxy")
    size = options.get("size")
    if size:
        notes.append(f"{size}p" if kind == "video" else f"max {size} px")
    if "quality" in options:
        notes.append(QUALITY_LABELS[options["quality"]].lower())
    if "dpi" in options and options["dpi"] != 150:
        notes.append(f"{options['dpi']} dpi")
    if options.get("rate"):
        notes.append(f"{options['rate'] / 1000:g} kHz")
    return ", ".join(notes)


def plan_sentence(plan: dict[Path, tuple[str, dict]], folder: Path | None, merged: list[Path],
                  merge_name: str | None) -> str:
    """What Convert is about to do, in one plain sentence.

    plan maps each file to (format, options); merged images are combined into one PDF instead.
    """
    where = f"in {folder.name or folder}" if folder else "next to the originals"
    batches: dict[tuple[int, str, str], list[Path]] = {}  # (kind order, format, note) -> files
    for path, (fmt, options) in plan.items():
        if path not in merged:
            kind = category_of(path)
            key = (KIND_ORDER.index(kind), fmt, describe_options(kind, fmt, options))
            batches.setdefault(key, []).append(path)
    converts = [f"{describe_files(paths)} to {fmt.upper()}" + (f" ({note})" if note else "")
                for (_order, fmt, note), paths in sorted(batches.items())]
    outputs = len(plan) - len(merged) + (1 if merged else 0)
    save = f"save {'it' if outputs == 1 else 'them'} {where}."

    if len(converts) > 3:  # too many to list: summarize
        formats = {fmt for _order, fmt, _note in batches}
        rest = [p for p in plan if p not in merged]
        converts = [f"{describe_files(rest)} to {len(formats)} formats"]
    clauses = []
    if merged:
        clauses.append(f"Combine {describe_files(merged)} into {merge_name or 'combined'}.pdf")
    if converts:
        listed = converts[0] if len(converts) == 1 else ", ".join(converts[:-1]) + " and " + converts[-1]
        clauses.append(("convert " if merged else "Convert ") + listed)
    if len(clauses) == 1 and len(converts) <= 1:
        return f"{clauses[0]} and {save}"
    return f"{', '.join(clauses)}, and {save}"


def clip(text: str, limit: int) -> str:
    """Shorten long text in the middle, so both the start and the extension stay visible."""
    if len(text) <= limit:
        return text
    keep = limit - 1
    return text[: keep - keep // 3] + "…" + text[-(keep // 3):]


def short_reason(exc: BaseException, limit: int = 60) -> str:
    """First line of the friendly error, short enough for a file row."""
    line = (describe(exc).strip().splitlines() or ["Failed"])[0]
    return clip(line, limit)


def time_left(elapsed: float, fraction: float) -> str:
    """'0:38 left' from how long it's taken so far; '' until there's enough to go on."""
    if fraction <= 0.02 or elapsed < 1.5:
        return ""
    seconds = round(elapsed * (1 - fraction) / fraction)
    if seconds < 1:
        return ""  # nearly done: "0:00 left" just looks stuck
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return (f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}") + " left"


def kind_label(path: Path) -> str:
    kind = category_of(path)
    return "PDF" if kind == "pdf" else kind.capitalize()


def default_target(path: Path, remembered: dict[str, str]) -> str:
    """The format a newly added file starts with: the last one picked for its kind, if it fits."""
    options = targets_for(path)
    wanted = remembered.get(category_of(path))
    if wanted in options and wanted != normalize(path.suffix):  # not "WEBP to WEBP" by default
        return wanted
    return options[0] if options else ""

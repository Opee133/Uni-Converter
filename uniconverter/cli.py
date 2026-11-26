"""Command line: uniconverter photo.png --to jpg -o outfolder"""

import argparse
import glob
from pathlib import Path

from .core import combine_images_to_pdf, convert
from .errors import describe
from .formats import ALIASES, CATEGORIES, category_of
from .options import PRESETS, QUALITIES, find_preset

EXAMPLES = """\
examples:
  uniconverter photo.heic --to jpg
  uniconverter IMG_2041.heic --to jpg --name "beach day"
  uniconverter *.png --to webp -o converted
  uniconverter clip.mp4 --to mp3
  uniconverter report.docx --to pdf
  uniconverter scan1.jpg scan2.jpg --to pdf --merge
  uniconverter vacation.mp4 --to mp4 --quality small --size 720
  uniconverter *.mov --preset proxy
  uniconverter --formats
  uniconverter --presets

Run with no --to to open the window instead.
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="uniconverter",
        description="Convert images, video, audio, Office documents and PDFs. "
        "Everything stays on your computer.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("files", nargs="*", help="files to convert (wildcards like *.png work)")
    parser.add_argument("-t", "--to", metavar="FORMAT", help="format to convert to, e.g. jpg, mp3, pdf")
    parser.add_argument("-o", "--output", type=Path, metavar="FOLDER",
                        help="where to save (default: next to each file)")
    parser.add_argument("-n", "--name", metavar="NAME",
                        help="name for the converted file (one file, or with --merge)")
    parser.add_argument("--merge", action="store_true",
                        help="combine all the images into one PDF (with --to pdf)")
    parser.add_argument("-q", "--quality", choices=QUALITIES,
                        help="images (JPG/WEBP), video and MP3-style audio")
    parser.add_argument("-s", "--size", type=int, metavar="PX",
                        help="images: longest side, e.g. 1920; video: height, e.g. 1080 or 720")
    parser.add_argument("--dpi", type=int, choices=(150, 300), help="PDF pages to images")
    parser.add_argument("--preset", metavar="NAME", help="a ready-made setting; see --presets")
    parser.add_argument("--presets", action="store_true", help="list the presets and exit")
    parser.add_argument("--notify", action="store_true", help="show a Windows notification when done")
    parser.add_argument("--quick", action="store_true",
                        help="open the window, add the files and start converting (used by the "
                             "right-click menu)")
    parser.add_argument("--install-menu", action="store_true",
                        help="add Uni-Converter to the File Explorer right-click menu")
    parser.add_argument("--uninstall-menu", action="store_true",
                        help="remove it from the right-click menu")
    parser.add_argument("--formats", action="store_true", help="list supported formats and exit")
    parser.add_argument("--gui", action="store_true", help="open the window")
    return parser


def expand_files(patterns: list[str]) -> list[Path]:
    """PowerShell and cmd don't expand *.png for us, so do it here."""
    files = []
    for pattern in patterns:
        matches = sorted(glob.glob(pattern)) if glob.has_magic(pattern) else []
        files.extend(Path(m) for m in matches) if matches else files.append(Path(pattern))
    return files


def print_formats() -> None:
    for category, inputs, outputs in CATEGORIES:
        aliases = [alias for alias, real in ALIASES.items() if real in inputs]
        print(f"{category}:")
        print(f"  from: {', '.join(sorted(inputs | set(aliases)))}")
        print(f"  to:   {', '.join(outputs)}")


def print_presets() -> None:
    for preset in PRESETS:
        kinds = " / ".join(preset.kinds)
        print(f"{preset.id:<12} {preset.label:<22} {kinds} -> {preset.format}")


def run_conversions(files: list[Path], to: str, out_dir: Path | None, merge: bool,
                    name: str | None = None, options: dict | None = None) -> tuple[int, int]:
    """Convert and print one line per file. Returns (converted, failed)."""
    if merge:
        try:
            dst = combine_images_to_pdf(files, out_dir, name)
        except Exception as exc:
            print(f"FAILED  {describe(exc)}")
            return 0, len(files)
        print(f"OK      {len(files)} images -> {dst}")
        return len(files), 0

    failures = 0
    for src in files:
        try:
            outputs = convert(src, to, out_dir, name, options)
        except Exception as exc:
            failures += 1
            print(f"FAILED  {src.name}: {describe(exc)}")
            continue
        for out in outputs:
            print(f"OK      {src.name} -> {out}")
    if len(files) > 1:
        print(f"\nDone: {len(files) - failures} converted, {failures} failed.")
    return len(files) - failures, failures


def main(argv: list[str] | None = None, gui_fallback: bool = True) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    files = expand_files(args.files)

    if args.formats:
        print_formats()
        return 0
    if args.presets:
        print_presets()
        return 0
    if args.install_menu or args.uninstall_menu:
        from . import shellmenu

        shellmenu.install() if args.install_menu else shellmenu.uninstall()
        print("Right-click menu " + ("added." if args.install_menu else "removed."))
        return 0

    preset = None
    if args.preset:
        preset = find_preset(args.preset)
        if preset is None:
            print(f"error: no preset called {args.preset!r}. Try --presets.")
            return 2
    to = args.to or (preset.format if preset else None)

    if args.quick or args.gui or (gui_fallback and not to):
        from .gui import run_gui  # only load tkinter when we need it

        run_gui(files, args.output, quick_to=to if args.quick else None)
        return 0
    if not files or not to:
        parser.print_usage()
        print("error: give at least one file and --to FORMAT  (try --help for examples)")
        return 2
    if args.merge and to.lower() != "pdf":
        print("error: --merge only works with --to pdf")
        return 2
    if args.name and len(files) > 1 and not args.merge:
        print("error: --name works with one file (or with --merge)")
        return 2
    if preset:
        wrong = [f.name for f in files if not preset.applies_to(category_of(f) or "")]
        if wrong:
            print(f"error: the {preset.id} preset is for {' / '.join(preset.kinds)} files, "
                  f"not {', '.join(wrong)}")
            return 2

    options = dict(preset.options) if preset else {}
    for key in ("quality", "size", "dpi"):
        if getattr(args, key) is not None:
            options[key] = getattr(args, key)
    ok, failed = run_conversions(files, to, args.output, args.merge, args.name, options)
    if args.notify:
        from .notify import toast

        toast("Uni-Converter", f"{ok} converted" + (f", {failed} failed" if failed else "") + ".")
    return 1 if failed else 0

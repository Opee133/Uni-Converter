"""Word/Excel/PowerPoint conversion with headless LibreOffice."""

import shutil
import tempfile
from pathlib import Path

from .errors import ConversionError
from .tools import find_soffice, run

# Some targets need an explicit LibreOffice export filter to get UTF-8 output.
FILTERS = {
    "txt": "txt:Text (encoded):UTF8",
    "csv": "csv:Text - txt - csv (StarCalc):44,34,76",  # comma, double quote, UTF-8
}

# A private LibreOffice profile, so conversion works even while you have LibreOffice open.
PROFILE_DIR = Path(tempfile.gettempdir()) / "uniconverter-libreoffice-profile"


def convert_document(src: Path, dst: Path) -> None:
    target = dst.suffix.lstrip(".").lower()
    with tempfile.TemporaryDirectory(prefix="uniconverter-") as tmp:
        out_dir = Path(tmp)
        cmd = [
            find_soffice(),
            f"-env:UserInstallation={PROFILE_DIR.as_uri()}",
            "--headless", "--norestore", "--nologo",
            "--convert-to", FILTERS.get(target, target),
            "--outdir", str(out_dir),
            str(src),
        ]
        run(cmd, "LibreOffice", timeout=300)

        # LibreOffice often exits "successfully" even when it couldn't convert,
        # so check that the file really appeared.
        produced = out_dir / f"{src.stem}.{target}"
        if not produced.is_file():
            raise ConversionError(
                f"LibreOffice couldn't convert {src.name} to {target}. "
                "The file may be damaged or password-protected."
            )
        shutil.move(produced, dst)

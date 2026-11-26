"""The File Explorer right-click menu: "Uni-Converter ▸ Open / To JPG / To PDF / ...".

Everything lives under HKEY_CURRENT_USER, so no admin rights are needed and nothing
system-wide changes. On Windows 11 it's under "Show more options" (Shift+F10), like
other classic menu entries. Uninstall removes exactly the keys it added.
"""

import sys
from pathlib import Path

from .formats import ALIASES, FORMAT_TABLE, category_of

KEY_NAME = "UniConverter"
# The quick choices shown per kind of file (others are in the window).
QUICK = {
    "image": ("jpg", "png", "webp", "pdf"),
    "video": ("mp4", "mp3", "gif"),
    "audio": ("mp3", "wav"),
    "document": ("pdf", "docx"),
    "spreadsheet": ("pdf", "xlsx"),
    "presentation": ("pdf",),
    "pdf": ("docx", "png", "txt"),
}


def launch_command() -> str:
    """How Explorer should start the app: the .exe, or pythonw + app.py when run from source."""
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    python = pythonw if pythonw.exists() else Path(sys.executable)
    return f'"{python}" "{Path(__file__).resolve().parent.parent / "app.py"}"'


def menu_entries(ext: str, launch: str) -> list[tuple[str, str, str]]:
    """(subkey, label, command) for one extension's submenu."""
    real = ALIASES.get(ext, ext)
    kind = category_of(Path(f"x.{real}"))
    entries = [("01_open", "Open in Uni-Converter", f'{launch} "%1"')]
    for index, fmt in enumerate(QUICK.get(kind, ()), start=2):
        if fmt != real:
            entries.append((f"{index:02d}_{fmt}", f"Convert to {fmt.upper()}",
                            f'{launch} "%1" --to {fmt} --quick'))
    return entries


def _extensions() -> list[str]:
    return sorted(set(FORMAT_TABLE) | set(ALIASES))


def _classes():
    import winreg

    return winreg, winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes", 0,
                                  winreg.KEY_ALL_ACCESS)


def install() -> None:
    winreg, classes = _classes()
    launch = launch_command()
    icon = launch.split('"')[1]
    for ext in _extensions():
        base = rf"SystemFileAssociations\.{ext}\shell\{KEY_NAME}"
        with winreg.CreateKey(classes, base) as key:
            winreg.SetValueEx(key, "MUIVerb", 0, winreg.REG_SZ, "Uni-Converter")
            winreg.SetValueEx(key, "SubCommands", 0, winreg.REG_SZ, "")
            winreg.SetValueEx(key, "Icon", 0, winreg.REG_SZ, icon)
        for sub, label, command in menu_entries(ext, launch):
            with winreg.CreateKey(classes, rf"{base}\shell\{sub}") as key:
                winreg.SetValueEx(key, "MUIVerb", 0, winreg.REG_SZ, label)
                # "Player": works with any number of selected files (the default stops at 15).
                # Each file still starts its own process; instance.py gathers them into one window.
                winreg.SetValueEx(key, "MultiSelectModel", 0, winreg.REG_SZ, "Player")
            with winreg.CreateKey(classes, rf"{base}\shell\{sub}\command") as key:
                winreg.SetValueEx(key, "", 0, winreg.REG_SZ, command)
    _refresh_explorer()


def _delete_tree(winreg, root, path: str) -> None:
    try:
        with winreg.OpenKey(root, path, 0, winreg.KEY_ALL_ACCESS) as key:
            while True:
                try:
                    child = winreg.EnumKey(key, 0)
                except OSError:
                    break
                _delete_tree(winreg, root, rf"{path}\{child}")
        winreg.DeleteKey(root, path)
    except FileNotFoundError:
        pass


def uninstall() -> None:
    winreg, classes = _classes()
    for ext in _extensions():
        _delete_tree(winreg, classes, rf"SystemFileAssociations\.{ext}\shell\{KEY_NAME}")
    _refresh_explorer()


def is_installed() -> bool:
    if sys.platform != "win32":
        return False
    try:
        winreg, classes = _classes()
        winreg.OpenKey(classes, rf"SystemFileAssociations\.png\shell\{KEY_NAME}").Close()
        return True
    except OSError:
        return False


def _refresh_explorer() -> None:
    """Tell Explorer that file associations changed, so the menu updates without a restart."""
    try:
        import ctypes

        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # SHCNE_ASSOCCHANGED
    except (AttributeError, OSError):
        pass

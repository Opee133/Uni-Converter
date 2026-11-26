"""Remembers small preferences (text size, dark mode, last format and save folder) between runs."""

import json
import os
from pathlib import Path

SETTINGS_FILE = Path(os.environ.get("APPDATA") or Path.home()) / "Uni-Converter" / "settings.json"


def load() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}  # first run, or the file got damaged: just use defaults


def save(settings: dict) -> None:
    try:
        SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    except OSError:
        pass  # not being able to save preferences shouldn't break the app

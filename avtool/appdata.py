"""The per-user app data folder, and the Claude API key kept in it.

The key is private. It is stored here, outside the project folder, so it is
never copied by an update, zipped with the app or committed to git:

    Windows  %LOCALAPPDATA%\\AV Transcriber
    macOS    ~/Library/Application Support/AV Transcriber
    Linux    $XDG_CONFIG_HOME/av-transcriber  (or ~/.config/av-transcriber)

The key is never logged and never sent to the page in full: the page only
learns whether a key is saved and its last four characters.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Optional

from . import APP_NAME

PROJECT_DIR = Path(__file__).resolve().parent.parent
KEY_FILE = "claude_api_key.txt"
# Anthropic keys look like "sk-ant-api03-…": letters, digits, "-" and "_".
KEY_PATTERN = re.compile(r"^sk-ant-[A-Za-z0-9_\-]{20,200}$")


def app_data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        folder = base / APP_NAME
    elif sys.platform == "darwin":
        folder = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        folder = base / "av-transcriber"
    return folder


def _inside_project(path: Path) -> bool:
    try:
        path.resolve().relative_to(PROJECT_DIR)
        return True
    except ValueError:
        return False


def key_path() -> Path:
    path = app_data_dir() / KEY_FILE
    if _inside_project(path):  # never, by design; refuse rather than risk a commit
        raise RuntimeError("The app data folder must be outside the AV Transcriber folder.")
    return path


def valid_key(key: str) -> bool:
    return bool(KEY_PATTERN.match(key or ""))


def save_key(key: str) -> None:
    key = (key or "").strip()
    if not valid_key(key):
        raise ValueError("That doesn't look like a Claude API key. It starts with sk-ant-.")
    path = key_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".partial")
    # Readable by this user only (on macOS/Linux; Windows keeps per-user folders private).
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(key + "\n")
    os.replace(tmp, path)


def load_key() -> Optional[str]:
    try:
        key = key_path().read_text(encoding="utf-8").strip()
    except (OSError, RuntimeError):
        return None
    return key if valid_key(key) else None


def delete_key() -> None:
    try:
        key_path().unlink()
    except (FileNotFoundError, RuntimeError):
        pass


def key_hint() -> str:
    """What the page may show: '…AB12', never the key itself."""
    key = load_key()
    return "…" + key[-4:] if key else ""

"""One window at a time: a second launch hands its files to the window that's already open.

Selecting 20 files in Explorer and choosing "Convert to JPG" starts the app 20 times, once
per file. The first one opens the window and listens on a local-only socket; the others
send it their file (and format) and quit, so everything lands in one window.

Only this computer can connect (127.0.0.1), and each message must carry a random token
kept in your own AppData folder, so other users' programs can't send files in.
"""

import json
import os
import secrets
import socket
import threading
import time
from collections.abc import Callable
from pathlib import Path

from .settings import SETTINGS_FILE

PORT = 48613
INFO_FILE = SETTINGS_FILE.with_name("instance.json")


class Server:
    """Listens for files from later launches and passes them to `on_message` (on a thread)."""

    def __init__(self, sock: socket.socket, token: str):
        self.sock, self.token = sock, token
        self.on_message: Callable[[dict], None] | None = None
        self.pending: list[dict] = []  # messages that arrive before the window is ready
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                conn, _addr = self.sock.accept()
            except OSError:
                return  # closed
            with conn:
                conn.settimeout(2)
                try:
                    data = b""
                    while chunk := conn.recv(65536):
                        data += chunk
                    message = json.loads(data.decode("utf-8"))
                except (OSError, ValueError):
                    continue
            if not isinstance(message, dict) or message.get("token") != self.token:
                continue
            clean = {"files": [str(f) for f in message.get("files", [])][:5000],
                     "to": message.get("to") if isinstance(message.get("to"), str) else None}
            if self.on_message:
                self.on_message(clean)
            else:
                self.pending.append(clean)

    def close(self) -> None:
        try:
            self.sock.close()
        finally:
            INFO_FILE.unlink(missing_ok=True)


def claim() -> Server | None:
    """Become the one window. Returns None if another window is already listening."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == "nt":
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        sock.bind(("127.0.0.1", PORT))
    except OSError:
        sock.close()
        return None
    sock.listen(16)
    token = secrets.token_hex(16)
    try:
        INFO_FILE.parent.mkdir(parents=True, exist_ok=True)
        INFO_FILE.write_text(json.dumps({"token": token, "pid": os.getpid()}), encoding="utf-8")
    except OSError:
        pass
    return Server(sock, token)


def send(files: list[str], to: str | None, wait: float = 3.0) -> bool:
    """Hand files to the open window. True if it took them."""
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        try:
            token = json.loads(INFO_FILE.read_text(encoding="utf-8"))["token"]
            with socket.create_connection(("127.0.0.1", PORT), timeout=1) as conn:
                conn.sendall(json.dumps({"token": token, "files": files, "to": to}).encode("utf-8"))
            return True
        except (OSError, ValueError, KeyError):
            time.sleep(0.1)  # the window may still be starting up
    return False


def resolve(files) -> list[str]:
    return [str(Path(f).resolve()) for f in files]

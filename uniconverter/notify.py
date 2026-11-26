"""Telling you a long batch is done, even when the window is behind something else."""

import ctypes
import os
import subprocess
import sys

# Windows shows toasts only for registered apps; PowerShell is registered on every PC,
# so the toast says it's from Windows PowerShell. No extra library or installer needed.
_APP_ID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"
_SCRIPT = r"""
$null = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime]
$null = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime]
$title = [Security.SecurityElement]::Escape($env:UC_TITLE)
$body = [Security.SecurityElement]::Escape($env:UC_BODY)
$xml = New-Object Windows.Data.Xml.Dom.XmlDocument
$xml.LoadXml("<toast><visual><binding template='ToastGeneric'><text>$title</text><text>$body</text></binding></visual></toast>")
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:UC_APP).Show([Windows.UI.Notifications.ToastNotification]::new($xml))
"""


def toast(title: str, body: str) -> None:
    """Show a Windows notification. Does nothing elsewhere, and never raises."""
    if sys.platform != "win32":
        return
    # The text travels in environment variables, so no file name can break out of the script.
    env = {**os.environ, "UC_TITLE": title, "UC_BODY": body, "UC_APP": _APP_ID}
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
                         env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    except OSError:
        pass


class _FlashInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("hwnd", ctypes.c_void_p), ("dwFlags", ctypes.c_uint),
                ("uCount", ctypes.c_uint), ("dwTimeout", ctypes.c_uint)]


def flash_taskbar(window_id: int) -> None:
    """Make the taskbar button blink until the window is brought to the front."""
    if sys.platform != "win32":
        return
    try:
        hwnd = ctypes.windll.user32.GetParent(window_id)
        info = _FlashInfo(ctypes.sizeof(_FlashInfo), hwnd, 0x2 | 0xC, 0, 0)  # TRAY | TIMERNOFG
        ctypes.windll.user32.FlashWindowEx(ctypes.byref(info))
    except (AttributeError, OSError):
        pass

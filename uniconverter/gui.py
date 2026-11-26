"""The window: files grouped by type on the left, the Output panel on the right.

Every file has its own target format and options. The Output panel sets them for whatever
is selected (a file, a group, or everything), so mixed batches convert in one go.
Conversions run in helper processes, several at once, so the window never freezes.
"""

import multiprocessing
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, ThreadPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk

from . import instance, notify, settings, shellmenu, thumbs
from .core import combine_images_to_pdf, convert_in_helper
from .errors import ConversionError, describe
from .formats import all_input_extensions, category_of, common_targets, normalize, targets_for
from .options import (GIF_SIZES, IMAGE_SIZES, PDF_DPIS, VIDEO_SIZES, clean, option_fields,
                      presets_for)
from .paths import clean_stem
from .tools import engine_for, install_with_winget, missing_engines
from .wording import (GROUP_TITLES, KIND_ORDER, QUALITY_LABELS, clip, default_target, describe_files,
                      human_size, plan_sentence, short_reason, size_change, time_left)

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:  # app still works, just without drag & drop
    TkinterDnD = None

# Every color is (light mode, dark mode). One accent, used only for the main action,
# what's chosen, and work in progress.
C = {
    "bg": ("#F4F5F7", "#1B1C1F"),
    "panel": ("#FFFFFF", "#222327"),
    "popover": ("#FFFFFF", "#2A2C31"),
    "line": ("#E1E3E7", "#34363C"),
    "hover": ("#ECEEF1", "#26282D"),
    "selected": ("#E4E7EC", "#2C2E33"),
    "badge": ("#E9EBEF", "#2F3136"),
    "secondary": ("#E6E8EC", "#34363C"),
    "secondary_hover": ("#DADDE2", "#3D4046"),
    "text": ("#1D1F23", "#EDEDEF"),
    "soft": ("#3B3E44", "#C9CBD0"),
    "muted": ("#5F636B", "#9A9DA4"),
    "accent": ("#F2B544", "#F2B544"),
    "accent_hover": ("#E3A532", "#E3A532"),
    "on_accent": ("#1B1C1F", "#1B1C1F"),
    "accent_text": ("#8A5A00", "#F2B544"),
    "ok": ("#1E7A3C", "#7BD389"),
    "fail": ("#B3261E", "#FF8A80"),
}
TICK_BUSY_MS, TICK_IDLE_MS = 40, 150  # how often the window checks for news
ZOOM_STEPS = (0.8, 0.9, 1.0, 1.1, 1.25, 1.4, 1.6)
SAME_FOLDER = "Next to the originals"
CHOOSE_FOLDER = "Choose a folder…"
OFFICE = {"document", "spreadsheet", "presentation"}  # LibreOffice: one at a time
WORKERS = max(1, min(4, (os.cpu_count() or 2) // 2))
NOTIFY_AFTER_S = 8  # only notify for batches that took a while


def size_label(kind: str, size: int | None) -> str:
    if size is None:
        return "Original size"
    return f"{size}p" if kind == "video" else f"Up to {size} px"


def pick_family() -> str | None:
    """Windows 11's Segoe UI Variable if it's installed, else Segoe UI, else CustomTkinter's default."""
    families = set(tkfont.families())
    for name in ("Segoe UI Variable Text", "Segoe UI", "Inter"):
        if name in families:
            return name
    return None


def expand_dropped(paths) -> list[Path]:
    """Dropped folders become every supported file inside them."""
    files = []
    for path in map(Path, paths):
        if path.is_dir():
            files.extend(sorted(p for p in path.rglob("*") if p.is_file() and category_of(p)))
        else:
            files.append(path)
    return files


# ---------- list items ----------

class Clickable(ctk.CTkFrame):
    """A row that highlights on hover and when selected, and reports clicks to the app."""

    def __init__(self, master, height: int):
        super().__init__(master, height=height, corner_radius=8, fg_color="transparent")
        self.selected = False

    def wire(self, *widgets) -> None:
        for widget in (self, *widgets):
            widget.bind("<Button-1>", self.on_click, add="+")
            widget.bind("<Double-Button-1>", self.on_double_click, add="+")
            widget.bind("<Enter>", lambda _e: self.paint(hover=True), add="+")
            widget.bind("<Leave>", lambda _e: self.paint(), add="+")

    def paint(self, hover: bool = False) -> None:
        color = C["selected"] if self.selected else (C["hover"] if hover else "transparent")
        self.configure(fg_color=color)

    def set_selected(self, selected: bool) -> None:
        if selected != self.selected:
            self.selected = selected
            self.paint()

    def on_click(self, event) -> None: ...

    def on_double_click(self, event) -> None: ...


class GroupHeader(Clickable):
    """'Images  3 ........ to PNG': click it to select the whole group."""

    def __init__(self, master, app: "App", kind: str):
        super().__init__(master, height=36)
        self.app, self.kind = app, kind
        self.columnconfigure(1, weight=1)
        self.title = ctk.CTkLabel(self, text=GROUP_TITLES[kind], font=app.f_group, text_color=C["text"],
                                  height=26)
        self.title.grid(row=0, column=0, sticky="w", padx=(12, 8), pady=(6, 4))
        self.count = ctk.CTkLabel(self, text="", font=app.f_small, text_color=C["muted"], height=26)
        self.count.grid(row=0, column=1, sticky="w", pady=(6, 4))
        self.target = ctk.CTkLabel(self, text="", font=app.f_small, text_color=C["muted"], height=26)
        self.target.grid(row=0, column=2, sticky="e", padx=(8, 4), pady=(6, 4))
        self.install_btn = app._text_button(self, "Install", self.on_install)
        self.wire(self.title, self.count, self.target)

    def update_info(self, count: int, formats: set[str], merged: bool, missing: str | None,
                    installing: bool) -> None:
        self.count.configure(text=str(count))
        if missing:
            self.target.configure(text=f"Needs {missing}", text_color=C["fail"])
            self.install_btn.configure(text="Check again" if installing else "Install")
            self.install_btn.grid(row=0, column=3, sticky="e", padx=(0, 8))
            return
        self.install_btn.grid_remove()
        if merged:
            text = "into one PDF"
        elif len(formats) == 1:
            text = f"to {next(iter(formats)).upper()}"
        else:
            text = "mixed formats"
        self.target.configure(text=text, text_color=C["muted"])
        self.target.grid_configure(padx=(8, 14))

    def on_install(self) -> None:
        self.app.on_install_engine(self.kind)

    def on_click(self, event) -> None:
        self.app.select_group(self.kind, ctrl=bool(event.state & 0x4))


class FileRow(Clickable):
    def __init__(self, master, app: "App", path: Path):
        super().__init__(master, height=60)
        self.app, self.path = app, path
        self.size = path.stat().st_size
        self.columnconfigure(1, weight=1)

        ext = path.suffix.lstrip(".").upper()[:4]
        self.badge = ctk.CTkLabel(self, text=ext, width=40, height=40, corner_radius=6,
                                  fg_color=C["badge"], text_color=C["muted"], font=app.f_badge)
        self.badge.grid(row=0, column=0, rowspan=2, padx=(10, 12), pady=8)
        self.name = ctk.CTkLabel(self, text=clip(path.name, 38), anchor="w", font=app.f_body,
                                 text_color=C["text"], height=20)
        self.name.grid(row=0, column=1, sticky="sw", pady=(8, 0))
        self.meta = ctk.CTkLabel(self, text=human_size(self.size), anchor="w",
                                 font=app.f_small, text_color=C["muted"], height=18)
        self.meta.grid(row=1, column=1, sticky="nw", pady=(0, 8))
        self.status = ctk.CTkLabel(self, text="", anchor="e", font=app.f_small,
                                   text_color=C["muted"], width=200)
        self.status.grid(row=0, column=2, rowspan=2, sticky="e", padx=(12, 14))
        self.wire(self.badge, self.name, self.meta, self.status)

    def set_thumbnail(self, image: ctk.CTkImage) -> None:
        self.thumb = image  # keep a reference, or Tk drops the picture
        self.badge.configure(image=image, text="", fg_color="transparent")

    def set_status(self, text: str, tone: str = "muted") -> None:
        self.status.configure(text=clip(text, 30), text_color=C[tone])

    def set_result(self, after: int | None) -> None:
        self.meta.configure(text=size_change(self.size, after) if after is not None else human_size(self.size))

    def on_click(self, event) -> None:
        self.app.select(self.path, ctrl=bool(event.state & 0x4), shift=bool(event.state & 0x1))

    def on_double_click(self, _event) -> None:
        self.app.on_row_double_click(self.path)


# ---------- the window ----------

class App:
    def __init__(self, root: ctk.CTk, files=(), out_dir: Path | None = None, dnd: bool = False,
                 quick_to: str | None = None):
        self.root = root
        self.dnd = dnd
        self.files: list[Path] = []  # in the order they were added
        self.order: list[Path] = []  # as shown: grouped by kind
        self.rows: dict[Path, FileRow] = {}
        self.headers: dict[str, GroupHeader] = {}
        self.target: dict[Path, str] = {}  # each file's own output format
        self.opts: dict[Path, dict] = {}  # each file's own options (quality, size, ...)
        self.selection: set[Path] = set()
        self.anchor: Path | None = None  # for shift-click ranges
        self.names: dict[Path, str] = {}  # custom output names (without extension)
        self.outputs: dict[Path, Path] = {}  # original -> first converted file
        self.editor: ctk.CTkEntry | None = None  # the inline rename box, while open
        self.events: queue.Queue = queue.Queue()  # worker threads -> window
        self.worker: threading.Thread | None = None
        self.pool: ProcessPoolExecutor | None = None  # where conversions run, see _submit()
        self.manager = None  # carries progress back from the helper processes
        self.progress_queue = None
        self.thumb_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="thumbs")
        self.cancel_event = threading.Event()
        self.last_folder: Path | None = None
        self.busy = False
        self.done_text: str | None = None  # result of the last run, shown until something changes
        self.started: dict[Path, float] = {}  # when each running file started
        self.fraction: dict[Path, float] = {}  # how far each running file is
        self.run_total = self.run_done = 0
        self.run_started = 0.0
        self.quick_files: set[Path] = set()  # from the right-click menu: convert these right away
        self.quick_job: str | None = None
        self.missing = missing_engines()
        self.installing: set[str] = set()
        self.server: instance.Server | None = None

        self.prefs = settings.load()
        if "appearance" not in self.prefs and "dark" in self.prefs:  # older settings file
            self.prefs["appearance"] = "dark" if self.prefs["dark"] else "light"
        self.remembered: dict[str, str] = dict(self.prefs.get("formats", {}))  # kind -> format
        if self.prefs.get("format"):  # older settings file: one format for everything
            for kind in KIND_ORDER:
                self.remembered.setdefault(kind, self.prefs["format"])
        self.remembered_opts: dict[str, dict] = dict(self.prefs.get("options", {}))  # "kind:fmt" -> {}
        self.zoom = self.prefs.get("zoom", 1.0)
        if self.zoom not in ZOOM_STEPS:
            self.zoom = 1.0
        self.out_dir: Path | None = Path(self.prefs["out_dir"]) if self.prefs.get("out_dir") else None
        self.same_folder = self.prefs.get("same_folder", True) or self.out_dir is None
        if out_dir:
            self.out_dir, self.same_folder = Path(out_dir), False

        ctk.set_appearance_mode(self.prefs.get("appearance", "system"))
        ctk.set_widget_scaling(self.zoom)
        family = pick_family()
        self.f_title = ctk.CTkFont(family, 18, "bold")
        self.f_heading = ctk.CTkFont(family, 16, "bold")
        self.f_group = ctk.CTkFont(family, 13, "bold")
        self.f_body = ctk.CTkFont(family, 14)
        self.f_small = ctk.CTkFont(family, 13)
        self.f_badge = ctk.CTkFont(family, 11, "bold")
        self.f_button = ctk.CTkFont(family, 15, "bold")
        self.f_sentence = ctk.CTkFont(family, 15)
        self.f_log = ctk.CTkFont("Consolas", 12)

        root.title("Uni-Converter")
        self._set_icon()
        root.configure(fg_color=C["bg"])
        root.geometry("1080x740")
        root.minsize(860, 600)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)

        self._build_files(root).grid(row=0, column=0, sticky="nsew")
        self._build_panel(root).grid(row=0, column=1, sticky="nsew")
        self.popover = self._build_settings_popover(root)  # built last so it sits on top
        self._shortcuts()
        if dnd:
            root.drop_target_register(DND_FILES)
            root.dnd_bind("<<Drop>>", self.on_drop)

        self.log("Everything is converted on this computer. Nothing is uploaded.")
        if not dnd:
            self.log("Drag & drop isn't available, so use “Add files” instead.")
        self.add_files(files, to=quick_to, quick=bool(quick_to))
        self.root.after(TICK_IDLE_MS, self._tick)

    def _set_icon(self) -> None:
        """The amber U-turn arrow in the title bar and taskbar (drawn by scripts/make_icon.py)."""
        assets = Path(__file__).resolve().parent / "assets"
        try:
            if sys.platform == "win32":
                self.root.iconbitmap(str(assets / "icon.ico"))  # also stops CustomTkinter's own icon
            else:
                self.icon_image = tk.PhotoImage(file=str(assets / "icon.png"))
                self.root.iconphoto(True, self.icon_image)
        except tk.TclError:
            pass  # a missing icon is no reason not to open

    # ---------- layout: the file side ----------

    def _build_files(self, parent) -> ctk.CTkFrame:
        side = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=0)
        side.columnconfigure(0, weight=1)
        side.rowconfigure(2, weight=1)

        top = ctk.CTkFrame(side, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=28, pady=(22, 0))
        top.columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text="Uni-Converter", font=self.f_title, text_color=C["text"]
                     ).grid(row=0, column=0, sticky="w")
        self.add_btn = ctk.CTkButton(top, text="+  Add files", command=self.on_add, width=110, height=34,
                                     corner_radius=8, font=self.f_body, fg_color="transparent",
                                     border_width=1, border_color=C["line"], text_color=C["text"],
                                     hover_color=C["hover"])
        self.add_btn.grid(row=0, column=1, sticky="e")

        bar = ctk.CTkFrame(side, fg_color="transparent")
        bar.grid(row=1, column=0, sticky="ew", padx=28, pady=(14, 4))
        bar.columnconfigure(1, weight=1)
        self.count_label = ctk.CTkLabel(bar, text="", font=self.f_small, text_color=C["muted"], height=28)
        self.count_label.grid(row=0, column=0, sticky="w")
        self.hint_label = ctk.CTkLabel(bar, text="", font=self.f_small, text_color=C["muted"], height=28)
        self.hint_label.grid(row=0, column=1, sticky="w", padx=(14, 0))
        self.remove_btn = self._text_button(bar, "Remove", self.on_remove)
        self.remove_btn.grid(row=0, column=2, padx=(8, 0))
        self.clear_btn = self._text_button(bar, "Clear all", self.on_clear)
        self.clear_btn.grid(row=0, column=3, padx=(8, 0))

        # The list and the empty-state drop zone share one cell; only one shows at a time.
        self.list = ctk.CTkScrollableFrame(side, fg_color="transparent", corner_radius=0,
                                           scrollbar_button_color=C["secondary"],
                                           scrollbar_button_hover_color=C["secondary_hover"])
        self.list.grid(row=2, column=0, sticky="nsew", padx=(18, 10))
        self.list.columnconfigure(0, weight=1)
        self.dropzone = self._build_dropzone(side)
        self.dropzone.grid(row=2, column=0, sticky="nsew", padx=28, pady=(6, 0))

        foot = ctk.CTkFrame(side, fg_color="transparent")
        foot.grid(row=3, column=0, sticky="ew", padx=28, pady=(8, 16))
        foot.columnconfigure(0, weight=1)
        tip = "Drop files or folders anywhere in this window" if self.dnd else "Add files with Ctrl+O"
        self.tip_label = ctk.CTkLabel(foot, text=tip, font=self.f_small, text_color=C["muted"])
        self.tip_label.grid(row=0, column=0, sticky="w")
        self.details_btn = self._text_button(foot, "Show details", self.toggle_details, tone="muted")
        self.details_btn.grid(row=0, column=1, sticky="e")
        self.log_box = ctk.CTkTextbox(foot, height=120, font=self.f_log, fg_color=C["panel"],
                                      text_color=C["soft"], corner_radius=8, wrap="word",
                                      state="disabled")
        return side

    def _build_dropzone(self, parent) -> ctk.CTkFrame:
        zone = ctk.CTkFrame(parent, fg_color="transparent", border_width=2, border_color=C["line"],
                            corner_radius=12)
        inner = ctk.CTkFrame(zone, fg_color="transparent")
        inner.place(relx=0.5, rely=0.5, anchor="center")
        title = "Drop files or folders here" if self.dnd else "Add the files you want to convert"
        ctk.CTkLabel(inner, text=title, font=self.f_heading, text_color=C["text"]).pack()
        ctk.CTkLabel(inner, text="Images, video, audio, Office documents and PDFs. Nothing is uploaded.",
                     font=self.f_small, text_color=C["muted"]).pack(pady=(4, 16))
        ctk.CTkButton(inner, text="Choose files", command=self.on_add, width=130, height=36,
                      corner_radius=8, font=self.f_body, fg_color=C["secondary"],
                      hover_color=C["secondary_hover"], text_color=C["text"]).pack()
        return zone

    # ---------- layout: the Output panel ----------

    def _build_panel(self, parent) -> ctk.CTkFrame:
        panel = ctk.CTkFrame(parent, width=320, fg_color=C["panel"], corner_radius=0, border_width=0)
        panel.grid_propagate(False)
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)

        head = ctk.CTkFrame(panel, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=22, pady=(22, 8))
        head.columnconfigure(0, weight=1)
        ctk.CTkLabel(head, text="Output", font=self.f_heading, text_color=C["text"]
                     ).grid(row=0, column=0, sticky="w")
        self.settings_btn = ctk.CTkButton(head, text="⚙", width=34, height=34, corner_radius=8,
                                          font=ctk.CTkFont(size=17), fg_color="transparent",
                                          hover_color=C["hover"], text_color=C["muted"],
                                          command=self.toggle_settings)
        self.settings_btn.grid(row=0, column=1, sticky="e")

        # The middle scrolls when presets, formats and options don't all fit.
        body = ctk.CTkScrollableFrame(panel, fg_color="transparent", corner_radius=0,
                                      scrollbar_button_color=C["panel"],
                                      scrollbar_button_hover_color=C["secondary"])
        body.grid(row=1, column=0, sticky="nsew", padx=(12, 4))
        body.columnconfigure(0, weight=1)
        pad = {"padx": (10, 6)}
        self.body = body

        self.presets_title = ctk.CTkLabel(body, text="Presets", font=self.f_small, text_color=C["muted"])
        self.presets_box = ctk.CTkFrame(body, fg_color="transparent")
        self.presets_box.columnconfigure((0, 1), weight=1, uniform="presets")
        self.preset_buttons: dict[str, ctk.CTkButton] = {}
        self.presets_title.grid(row=0, column=0, sticky="w", pady=(4, 6), **pad)
        self.presets_box.grid(row=1, column=0, sticky="ew", **pad)

        self.format_title = ctk.CTkLabel(body, text="Format", font=self.f_small, text_color=C["muted"],
                                         anchor="w", justify="left", wraplength=262)
        self.format_title.grid(row=2, column=0, sticky="ew", pady=(16, 6), **pad)
        self.tiles = ctk.CTkFrame(body, fg_color="transparent")
        self.tiles.grid(row=3, column=0, sticky="ew", **pad)
        for col in range(3):
            self.tiles.columnconfigure(col, weight=1, uniform="tiles")
        self.tile_buttons: dict[str, ctk.CTkButton] = {}
        self.no_format = ctk.CTkLabel(self.tiles, text="", font=self.f_small, text_color=C["soft"],
                                      wraplength=262, justify="left", anchor="w")

        self.options_box = ctk.CTkFrame(body, fg_color="transparent")
        self.options_box.grid(row=4, column=0, sticky="ew", pady=(10, 0), **pad)
        self.options_box.columnconfigure(0, weight=1)
        self.option_key: tuple | None = None  # what the options controls were built for

        self.merge_box = ctk.CTkFrame(body, fg_color="transparent")
        self.merge_box.grid(row=5, column=0, sticky="ew", pady=(14, 0), **pad)
        self.merge_box.columnconfigure(0, weight=1)
        self.merge_var = tk.BooleanVar()
        self.merge_switch = ctk.CTkSwitch(self.merge_box, text="Combine into one PDF",
                                          variable=self.merge_var, command=self.on_merge_toggle,
                                          font=self.f_body, text_color=C["text"],
                                          progress_color=C["accent"], button_color=("#FFFFFF", "#EDEDEF"))
        self.merge_switch.grid(row=0, column=0, sticky="w")
        self.merge_name_var = tk.StringVar(value="combined")
        self.merge_name_entry = ctk.CTkEntry(self.merge_box, textvariable=self.merge_name_var, height=36,
                                             corner_radius=8, font=self.f_body, border_color=C["line"],
                                             fg_color=C["bg"])
        self.merge_name_var.trace_add("write", lambda *_: self.refresh_texts())
        self.merge_box.grid_remove()

        # Bottom, always visible: where to save, what's about to happen, the main button.
        bottom = ctk.CTkFrame(panel, fg_color="transparent")
        bottom.grid(row=2, column=0, sticky="ew", padx=22, pady=(8, 20))
        bottom.columnconfigure(0, weight=1)
        save_row = ctk.CTkFrame(bottom, fg_color="transparent")
        save_row.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        save_row.columnconfigure(0, weight=1)
        ctk.CTkLabel(save_row, text="Save to", font=self.f_small, text_color=C["muted"]
                     ).grid(row=0, column=0, sticky="w", pady=(0, 6))
        self.dest_menu = self._option_menu(save_row, [SAME_FOLDER, CHOOSE_FOLDER], self.on_destination)
        self.dest_menu.grid(row=1, column=0, sticky="ew")
        self.refresh_destination()
        self.sentence = ctk.CTkLabel(bottom, text="", font=self.f_sentence, text_color=C["soft"],
                                     wraplength=272, justify="left", anchor="w")
        self.sentence.grid(row=1, column=0, sticky="ew", pady=(0, 12))
        self.progress_box = ctk.CTkFrame(bottom, fg_color="transparent")
        self.progress_box.columnconfigure(0, weight=1)
        self.now_label = ctk.CTkLabel(self.progress_box, text="", font=self.f_sentence,
                                      text_color=C["text"], anchor="w")
        self.now_label.grid(row=0, column=0, columnspan=2, sticky="w")
        self.count_done = ctk.CTkLabel(self.progress_box, text="", font=self.f_small,
                                       text_color=C["muted"], anchor="w")
        self.count_done.grid(row=1, column=0, sticky="w")
        self.target_label = ctk.CTkLabel(self.progress_box, text="", font=self.f_small,
                                         text_color=C["muted"], anchor="e")
        self.target_label.grid(row=1, column=1, sticky="e")
        self.progress = ctk.CTkProgressBar(self.progress_box, height=4, corner_radius=2,
                                           fg_color=C["secondary"], progress_color=C["accent"])
        self.progress.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 14))
        self.progress.set(0)

        self.main_btn = ctk.CTkButton(bottom, text="Convert", height=46, corner_radius=10,
                                      font=self.f_button, command=self.on_convert_or_cancel)
        self.main_btn.grid(row=3, column=0, sticky="ew")
        self.open_btn = self._text_button(bottom, "Show converted files", self.on_open_folder)
        return panel

    def _text_button(self, parent, text: str, command, tone: str = "accent_text") -> ctk.CTkButton:
        return ctk.CTkButton(parent, text=text, command=command, width=10, height=28, corner_radius=6,
                             font=self.f_small, fg_color="transparent", hover_color=C["hover"],
                             text_color=C[tone], text_color_disabled=C["muted"])

    def _choice_button(self, parent, text: str, command) -> ctk.CTkButton:
        """The tile style used for formats, presets and settings: outlined, accent-filled when chosen."""
        return ctk.CTkButton(parent, text=text, command=command, width=60, height=36, corner_radius=8,
                             font=self.f_body, border_width=1)  # width: a minimum; grid stretches it

    def _option_menu(self, parent, values: list[str], command) -> ctk.CTkOptionMenu:
        return ctk.CTkOptionMenu(parent, values=values, command=command, height=36, corner_radius=8,
                                 font=self.f_body, dropdown_font=self.f_body, fg_color=C["bg"],
                                 button_color=C["bg"], button_hover_color=C["hover"],
                                 text_color=C["text"], dropdown_fg_color=C["popover"],
                                 dropdown_text_color=C["text"], dropdown_hover_color=C["hover"],
                                 dynamic_resizing=False)

    @staticmethod
    def paint_choice(button: ctk.CTkButton, chosen: bool) -> None:
        button.configure(fg_color=C["accent"] if chosen else "transparent",
                         hover_color=C["accent_hover"] if chosen else C["hover"],
                         text_color=C["on_accent"] if chosen else C["soft"],
                         border_color=C["accent"] if chosen else C["line"])

    # ---------- settings popover ----------

    def _build_settings_popover(self, parent) -> ctk.CTkFrame:
        pop = ctk.CTkFrame(parent, width=280, corner_radius=12, fg_color=C["popover"],
                           border_width=1, border_color=C["line"])
        pop.columnconfigure(0, weight=1)
        ctk.CTkLabel(pop, text="Appearance", font=self.f_small, text_color=C["muted"]
                     ).grid(row=0, column=0, sticky="w", padx=16, pady=(14, 6))
        modes = ctk.CTkFrame(pop, fg_color="transparent")
        modes.grid(row=1, column=0, sticky="ew", padx=13)
        self.mode_buttons: dict[str, ctk.CTkButton] = {}
        for col, (label, value) in enumerate((("Windows", "system"), ("Light", "light"), ("Dark", "dark"))):
            modes.columnconfigure(col, weight=1, uniform="modes")
            button = self._choice_button(modes, label, lambda v=value: self.set_appearance(v))
            button.grid(row=0, column=col, sticky="ew", padx=3)
            self.mode_buttons[value] = button

        ctk.CTkLabel(pop, text="Text size", font=self.f_small, text_color=C["muted"]
                     ).grid(row=2, column=0, sticky="w", padx=16, pady=(16, 6))
        sizes = ctk.CTkFrame(pop, fg_color="transparent")
        sizes.grid(row=3, column=0, sticky="ew", padx=13)
        sizes.columnconfigure(1, weight=1)
        step = dict(width=44, height=36, corner_radius=8, font=self.f_heading, fg_color=C["secondary"],
                    hover_color=C["secondary_hover"], text_color=C["text"])
        ctk.CTkButton(sizes, text="−", command=lambda: self.change_zoom(-1), **step
                      ).grid(row=0, column=0, padx=3)
        self.zoom_label = ctk.CTkLabel(sizes, text=self.zoom_text(), font=self.f_body, text_color=C["text"])
        self.zoom_label.grid(row=0, column=1)
        ctk.CTkButton(sizes, text="+", command=lambda: self.change_zoom(+1), **step
                      ).grid(row=0, column=2, padx=3)

        last = 3
        if sys.platform == "win32":
            self.menu_var = tk.BooleanVar(value=shellmenu.is_installed())
            ctk.CTkSwitch(pop, text="Show in File Explorer's\nright-click menu", variable=self.menu_var,
                          command=self.on_toggle_shell_menu, font=self.f_small, text_color=C["text"],
                          progress_color=C["accent"], button_color=("#FFFFFF", "#EDEDEF")
                          ).grid(row=4, column=0, sticky="w", padx=16, pady=(16, 0))
            last = 4
        ctk.CTkFrame(pop, height=14, fg_color="transparent").grid(row=last + 1, column=0)
        self.paint_modes()

        # Close when clicking anywhere else, or with Escape.
        self.root.bind_all("<Button-1>", self.maybe_close_settings, add="+")
        self.root.bind("<Escape>", lambda _e: self.close_settings(), add="+")
        return pop

    def toggle_settings(self) -> None:
        if self.popover.winfo_manager():
            self.close_settings()
        else:
            self.popover.place(relx=1.0, x=-16, y=60, anchor="ne")
            self.popover.lift()

    def close_settings(self) -> None:
        self.popover.place_forget()

    def maybe_close_settings(self, event) -> None:
        if not self.popover.winfo_manager():
            return
        inside = str(event.widget)
        if not (inside.startswith(str(self.popover)) or inside.startswith(str(self.settings_btn))):
            self.close_settings()

    def paint_modes(self) -> None:
        current = self.prefs.get("appearance", "system")
        for value, button in self.mode_buttons.items():
            self.paint_choice(button, value == current)

    def set_appearance(self, value: str) -> None:
        ctk.set_appearance_mode(value)
        self.save_prefs(appearance=value)
        self.paint_modes()

    def on_toggle_shell_menu(self) -> None:
        try:
            shellmenu.install() if self.menu_var.get() else shellmenu.uninstall()
            self.log("Right-click menu " + ("added. On Windows 11 it's under “Show more options”."
                                            if self.menu_var.get() else "removed."))
        except OSError as exc:
            self.menu_var.set(not self.menu_var.get())
            self.log(f"Couldn't change the right-click menu: {exc}")

    def zoom_text(self) -> str:
        return f"{round(self.zoom * 100)}%"

    def change_zoom(self, step: int) -> None:
        if step == 0:
            new = 1.0
        else:
            index = ZOOM_STEPS.index(self.zoom) + step
            new = ZOOM_STEPS[max(0, min(index, len(ZOOM_STEPS) - 1))]
        if new != self.zoom:
            self.close_editor(save=True)
            self.zoom = new
            ctk.set_widget_scaling(new)
            self.zoom_label.configure(text=self.zoom_text())
            self.save_prefs(zoom=new)

    def save_prefs(self, **changes) -> None:
        self.prefs.update(changes)
        self.prefs.pop("dark", None)  # replaced by "appearance"
        self.prefs.pop("format", None)  # replaced by "formats", one per kind
        settings.save(self.prefs)

    def _shortcuts(self) -> None:
        bind = self.root.bind
        bind("<Control-o>", lambda _e: self.on_add())
        bind("<Control-Return>", lambda _e: self.on_convert())
        bind("<Delete>", lambda _e: None if self.typing() else self.on_remove())
        bind("<F2>", lambda _e: self.start_rename())
        bind("<Control-a>", lambda _e: None if self.typing() else self.select_all())
        bind("<Escape>", lambda _e: None if self.typing() else self.clear_selection(), add="+")
        for key in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
            bind(key, lambda _e: self.change_zoom(+1))
        for key in ("<Control-minus>", "<Control-KP_Subtract>"):
            bind(key, lambda _e: self.change_zoom(-1))
        bind("<Control-0>", lambda _e: self.change_zoom(0))

    def typing(self) -> bool:
        return isinstance(self.root.focus_get(), tk.Entry)

    # ---------- one window for every launch ----------

    def attach_server(self, server: instance.Server) -> None:
        """Files sent by later launches (Explorer's right-click menu) arrive here."""
        self.server = server
        server.on_message = lambda message: self.events.put(("incoming", message))
        for message in server.pending:
            self.events.put(("incoming", message))
        server.pending.clear()

    def on_incoming(self, message: dict) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self.add_files(message["files"], to=message["to"], quick=bool(message["to"]))

    def schedule_quick(self) -> None:
        """Right-click "Convert to" starts one launch per file; wait a moment to gather them all."""
        if self.quick_job:
            self.root.after_cancel(self.quick_job)
        self.quick_job = self.root.after(700, self.run_quick)

    def run_quick(self) -> None:
        self.quick_job = None
        if self.busy:
            self.quick_job = self.root.after(500, self.run_quick)
            return
        files, self.quick_files = self.quick_files & set(self.files), set()
        if files:
            self.on_convert(only=files)

    # ---------- the file list ----------

    def add_files(self, paths, to: str | None = None, quick: bool = False) -> None:
        skipped = []
        kinds_before = {category_of(p) for p in self.files}
        added = []
        for path in map(Path, paths):
            path = path.resolve()
            if path in self.rows:
                if to and to in targets_for(path):
                    self.set_format([path], to)
                    added.append(path)
                continue
            if not path.is_file() or category_of(path) is None:
                skipped.append(path.name)
                continue
            # Join the format the rest of its group already uses, if this file can do it.
            group = {self.target[p] for p in self.files if category_of(p) == category_of(path)}
            shared = next(iter(group)) if len(group) == 1 else None
            self.files.append(path)
            if to and to in targets_for(path):
                fmt = to
            elif shared in targets_for(path) and shared != normalize(path.suffix):
                fmt = shared
            else:
                fmt = default_target(path, self.remembered)
            self.target[path] = fmt
            self.opts[path] = self.remembered_options(path, fmt)
            self.rows[path] = FileRow(self.list, self, path)
            self.thumb_pool.submit(self._make_thumbnail, path)
            added.append(path)
        # A brand-new group (say a JPG and a PNG) starts on one format they can all use.
        for kind in {category_of(p) for p in self.files} - kinds_before:
            group = [p for p in self.files if category_of(p) == kind]
            own = {normalize(p.suffix) for p in group}
            shared = common_targets(group)
            shared = [f for f in shared if f not in own] or shared  # prefer a real change
            if shared and len({self.target[p] for p in group}) > 1 and not to:
                fmt = self.remembered.get(kind) if self.remembered.get(kind) in shared else shared[0]
                self.set_format(group, fmt)
        if skipped:
            self.log(f"Skipped (not found or not supported): {', '.join(skipped)}")
        self.done_text = None
        self.layout_list()
        self.refresh()
        if skipped:
            self.sentence.configure(text=f"Skipped {len(skipped)} unsupported file"
                                         f"{'s' if len(skipped) != 1 else ''}. See details.")
        if quick and added:
            self.quick_files.update(added)
            self.schedule_quick()

    def _make_thumbnail(self, path: Path) -> None:
        """Runs on a helper thread: make the picture, hand it to the window."""
        image = thumbs.thumbnail(path)
        if image is not None:
            self.events.put(("thumb", path, image))

    def kinds(self) -> list[str]:
        present = {category_of(p) for p in self.files}
        return [kind for kind in KIND_ORDER if kind in present]

    def layout_list(self) -> None:
        """Place group headers and rows: one group per file kind, in a fixed order."""
        kinds = self.kinds()
        for kind in list(self.headers):
            if kind not in kinds:
                self.headers.pop(kind).destroy()
        self.order = []
        index = 0
        for kind in kinds:
            header = self.headers.get(kind) or GroupHeader(self.list, self, kind)
            self.headers[kind] = header
            header.grid(row=index, column=0, sticky="ew", pady=(10 if index else 0, 2))
            index += 1
            for path in self.files:
                if category_of(path) == kind:
                    self.rows[path].grid(row=index, column=0, sticky="ew", pady=1)
                    self.order.append(path)
                    index += 1

    def select(self, path: Path, ctrl: bool = False, shift: bool = False) -> None:
        self.close_editor(save=True)
        if shift and self.anchor in self.rows:
            a, b = sorted((self.order.index(self.anchor), self.order.index(path)))
            self.selection = set(self.order[a:b + 1])
        elif ctrl:
            self.selection ^= {path}
            self.anchor = path
        else:
            self.selection = {path}
            self.anchor = path
        self.after_selection()

    def select_group(self, kind: str, ctrl: bool = False) -> None:
        self.close_editor(save=True)
        group = {p for p in self.files if category_of(p) == kind}
        if ctrl:
            self.selection ^= group
        else:
            self.selection = group
        self.after_selection()

    def select_all(self) -> None:
        self.selection = set(self.files)
        self.after_selection()

    def clear_selection(self) -> None:
        if self.selection:
            self.selection.clear()
            self.after_selection()

    def after_selection(self) -> None:
        for path, row in self.rows.items():
            row.set_selected(path in self.selection)
        for kind, header in self.headers.items():
            group = {p for p in self.files if category_of(p) == kind}
            header.set_selected(bool(group) and group <= self.selection)
        self.refresh_panel()
        self.refresh_controls()

    def on_row_double_click(self, path: Path) -> None:
        output = self.outputs.get(path)
        if self.done_text and output and output.exists() and not self.busy:
            self.show_in_explorer(output)
        else:
            self.start_rename(path)

    # ---------- formats, presets and options ----------

    def scope(self) -> list[Path]:
        """The files the panel is about: the selection, or every file."""
        return [p for p in self.order if p in self.selection] if self.selection else list(self.order)

    def scope_kind_format(self) -> tuple[str | None, str | None]:
        """The one kind and one format the scope shares, if it does."""
        scope = self.scope()
        kinds = {category_of(p) for p in scope}
        formats = {self.target[p] for p in scope}
        return (next(iter(kinds)) if len(kinds) == 1 else None,
                next(iter(formats)) if len(formats) == 1 else None)

    def remembered_options(self, path: Path, fmt: str) -> dict:
        kind = category_of(path)
        return clean(self.remembered_opts.get(f"{kind}:{fmt}", {}), kind, fmt)

    def set_format(self, paths: list[Path], fmt: str, options: dict | None = None) -> None:
        for path in paths:
            self.target[path] = fmt
            kind = category_of(path)
            keep = options if options is not None else {**self.remembered_options(path, fmt),
                                                        **self.opts.get(path, {})}
            self.opts[path] = clean(keep, kind, fmt)

    def merge_candidates(self) -> list[Path]:
        return [p for p in self.order if category_of(p) == "image" and self.target[p] == "pdf"]

    def merged(self, among: set[Path] | None = None) -> list[Path]:
        candidates = [p for p in self.merge_candidates() if among is None or p in among]
        return candidates if self.merge_var.get() and len(candidates) > 1 else []

    def scope_title(self, scope: list[Path]) -> str:
        if not scope or not common_targets(scope):
            return "Format"
        if len(scope) == 1:
            return f"Format for {clip(scope[0].name, 30)}"
        kinds = {category_of(p) for p in scope}
        if self.selection:
            return f"Format for the {describe_files(scope)} you selected"
        if len(kinds) == 1:
            return f"Format for all {describe_files(scope)}"
        return f"Format for all {len(scope)} files"

    def refresh_panel(self) -> None:
        self.refresh_presets()
        self.refresh_tiles()
        self.refresh_options()
        self.refresh_merge()

    def refresh_presets(self) -> None:
        kind, _fmt = self.scope_kind_format()
        presets = presets_for(kind) if kind else []
        if [p.id for p in presets] != list(self.preset_buttons):
            for button in self.preset_buttons.values():
                button.destroy()
            self.preset_buttons = {}
            for index, preset in enumerate(presets):
                button = self._choice_button(self.presets_box, preset.label,
                                             lambda p=preset: self.on_preset(p))
                button.configure(font=self.f_small)
                button.grid(row=index // 2, column=index % 2, sticky="ew", padx=3, pady=3)
                self.preset_buttons[preset.id] = button
        if presets:
            self.presets_title.grid()
            self.presets_box.grid()
        else:
            self.presets_title.grid_remove()
            self.presets_box.grid_remove()
        scope = self.scope()
        for preset in presets:
            chosen = bool(scope) and all(
                self.target[p] == preset.format and self.opts[p] == clean(preset.options, kind, preset.format)
                for p in scope)
            self.paint_choice(self.preset_buttons[preset.id], chosen)

    def refresh_tiles(self) -> None:
        scope = self.scope()
        options = common_targets(scope)
        self.format_title.configure(text=self.scope_title(scope))
        if list(self.tile_buttons) != options:
            for button in self.tile_buttons.values():
                button.destroy()
            self.tile_buttons = {}
            for index, fmt in enumerate(options):
                button = self._choice_button(self.tiles, fmt.upper(), lambda f=fmt: self.on_format(f))
                button.grid(row=index // 3, column=index % 3, sticky="ew", padx=3, pady=3)
                self.tile_buttons[fmt] = button
        if options:
            self.no_format.grid_remove()
        else:
            if not self.files:
                text = "Add files to see the formats you can pick."
            elif len(self.kinds()) > 1 and not self.selection:
                text = ("These files can't share one format. Click a group or a file to choose "
                        "its format. Each one keeps its own.")
            else:
                text = "These files can't share one format. Select fewer, or one group at a time."
            self.no_format.configure(text=text)
            self.no_format.grid(row=0, column=0, columnspan=3, sticky="ew")
        chosen = {self.target[p] for p in scope}
        for fmt, button in self.tile_buttons.items():
            self.paint_choice(button, chosen == {fmt})

    def refresh_options(self) -> None:
        """Quality / size / ... for the scope, when it's one kind going to one format."""
        kind, fmt = self.scope_kind_format()
        fields = option_fields(kind, fmt) if kind and fmt else []
        key = (kind, fmt, tuple(fields))
        if key != self.option_key:
            for child in self.options_box.winfo_children():
                child.destroy()
            self.option_key = key
            self.option_widgets: dict[str, object] = {}
            for row, name in enumerate(fields):
                self._build_option(row, name, kind, fmt)
        if not fields:
            self.options_box.grid_remove()
            return
        self.options_box.grid()
        scope = self.scope()
        for name, widget in self.option_widgets.items():
            values = {self.opts[p].get(name, self.option_default(name, kind, fmt)) for p in scope}
            current = next(iter(values)) if len(values) == 1 else None
            if name in ("quality", "dpi", "rate"):
                for value, button in widget.items():
                    self.paint_choice(button, value == current)
            elif name == "size":
                widget.set(size_label(kind, current) if len(values) == 1 else "Mixed sizes")
            elif name == "proxy":
                widget.select() if current else widget.deselect()

    @staticmethod
    def option_default(name: str, kind: str, fmt: str):
        return {"quality": "high" if fmt == "jpg" else "balanced", "size": None, "dpi": 150,
                "proxy": False, "rate": None}.get(name)

    def _build_option(self, row: int, name: str, kind: str, fmt: str) -> None:
        box = ctk.CTkFrame(self.options_box, fg_color="transparent")
        box.grid(row=row, column=0, sticky="ew", pady=(8, 0))
        box.columnconfigure((0, 1, 2), weight=1, uniform="opt")
        titles = {"quality": "Quality", "size": "Video size" if kind == "video" else "Size",
                  "dpi": "Page images", "proxy": "", "rate": "Sample rate"}
        if titles[name]:
            ctk.CTkLabel(box, text=titles[name], font=self.f_small, text_color=C["muted"]
                         ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 4))
        if name in ("quality", "dpi", "rate"):
            choices = {"quality": [(q, QUALITY_LABELS[q]) for q in ("high", "balanced", "small")],
                       "dpi": [(150, "Standard"), (300, "Sharp (300 dpi)")],
                       "rate": [(None, "Original"), (44100, "44.1 kHz"), (48000, "48 kHz")]}[name]
            row_box = ctk.CTkFrame(box, fg_color="transparent")
            row_box.grid(row=1, column=0, columnspan=3, sticky="ew")
            buttons = {}
            for col, (value, label) in enumerate(choices):
                row_box.columnconfigure(col, weight=1, uniform="choices")
                button = self._choice_button(row_box, label, lambda v=value: self.on_option(name, v))
                button.configure(font=self.f_small, height=32)
                button.grid(row=0, column=col, sticky="ew", padx=3)
                buttons[value] = button
            self.option_widgets[name] = buttons
        elif name == "size":
            sizes = GIF_SIZES if fmt == "gif" else (IMAGE_SIZES if kind == "image" else VIDEO_SIZES)
            labels = {size_label(kind, s): s for s in sizes}
            menu = self._option_menu(box, list(labels), lambda label: self.on_option("size", labels[label]))
            menu.grid(row=1, column=0, columnspan=3, sticky="ew", padx=3)
            self.option_widgets[name] = menu
        elif name == "proxy":
            switch = ctk.CTkSwitch(box, text="Editing proxy (DNxHR)", font=self.f_body,
                                   text_color=C["text"], progress_color=C["accent"],
                                   button_color=("#FFFFFF", "#EDEDEF"),
                                   command=lambda: self.on_option("proxy", bool(switch.get())))
            switch.grid(row=1, column=0, columnspan=3, sticky="w", padx=3)
            self.option_widgets[name] = switch

    def refresh_merge(self) -> None:
        scope = self.scope()
        candidates = self.merge_candidates()
        show = len(candidates) > 1 and scope and all(p in candidates for p in scope)
        if show:
            self.merge_box.grid()
        else:
            self.merge_box.grid_remove()
        if len(candidates) < 2:
            self.merge_var.set(False)
        if self.merge_var.get() and show:
            self.merge_name_entry.grid(row=1, column=0, sticky="ew", pady=(10, 0))
        else:
            self.merge_name_entry.grid_remove()

    def changed(self) -> None:
        """After the plan changes: the last run's results no longer apply."""
        self.done_text = None
        self.refresh_panel()
        self.refresh_controls()

    def on_format(self, fmt: str) -> None:
        scope = self.scope()
        self.set_format(scope, fmt)
        for kind in {category_of(p) for p in scope}:
            self.remembered[kind] = fmt
        self.save_prefs(formats=self.remembered)
        self.changed()

    def on_preset(self, preset) -> None:
        scope = self.scope()
        self.set_format(scope, preset.format, dict(preset.options))
        self.changed()

    def on_option(self, name: str, value) -> None:
        scope = self.scope()
        for path in scope:
            kind, fmt = category_of(path), self.target[path]
            self.opts[path] = clean({**self.opts[path], name: value}, kind, fmt)
            self.remembered_opts[f"{kind}:{fmt}"] = self.opts[path]
        self.save_prefs(options=self.remembered_opts)
        self.changed()

    # ---------- renaming ----------

    def output_label(self, path: Path) -> str:
        fmt = self.target.get(path, "")
        if path in self.merged():
            return f"in {self.merge_name_var.get().strip() or 'combined'}.pdf"
        stem = self.names.get(path, path.stem)
        if not fmt:
            return ""
        if category_of(path) == "pdf" and fmt in ("png", "jpg"):
            return f"{stem} - page 1.{fmt}, …"
        if stem == path.stem and fmt == normalize(path.suffix) and self.same_folder:
            return f"{stem} (1).{fmt}"  # same format, same folder: never overwrites the original
        return f"{stem}.{fmt}"

    def start_rename(self, path: Path | None = None) -> None:
        if self.busy or not self.files:
            return
        path = path or (self.scope()[0] if self.scope() else None)
        if path is None:
            return
        if path in self.merged():
            self.merge_name_entry.focus_set()
            return
        self.close_editor(save=True)
        row = self.rows[path]
        entry = ctk.CTkEntry(row, width=200, height=32, corner_radius=6, font=self.f_small,
                             border_color=C["accent"], fg_color=C["bg"], text_color=C["text"])
        entry.insert(0, self.names.get(path, path.stem))
        entry.grid(row=0, column=2, rowspan=2, sticky="e", padx=(12, 10))
        entry.focus_set()
        entry.select_range(0, "end")
        entry.bind("<Return>", lambda _e: self.close_editor(save=True))
        entry.bind("<Escape>", lambda _e: self.close_editor(save=False))
        entry.bind("<FocusOut>", lambda _e: self.close_editor(save=True))
        entry.rename_path = path
        self.editor = entry

    def close_editor(self, save: bool) -> None:
        entry, self.editor = self.editor, None
        if entry is None:
            return
        path, text = entry.rename_path, entry.get()
        entry.destroy()
        if save:
            try:
                stem = clean_stem(text, self.target.get(path)) if text.strip() else path.stem
            except ConversionError as exc:
                self.root.bell()
                self.sentence.configure(text=f"Name not changed: {exc}")
                return
            if stem == path.stem:
                self.names.pop(path, None)
            else:
                self.names[path] = stem
            self.done_text = None
        self.refresh_texts()

    # ---------- keeping everything in step ----------

    def refresh(self) -> None:
        """Update everything that depends on the file list."""
        if self.files:
            self.dropzone.grid_remove()
            self.list.grid()
        else:
            self.list.grid_remove()
            self.dropzone.grid()
        self.selection &= set(self.files)
        self.after_selection()

    def refresh_destination(self) -> None:
        values = [SAME_FOLDER] + ([str(self.out_dir)] if self.out_dir else []) + [CHOOSE_FOLDER]
        self.dest_menu.configure(values=values)
        self.dest_menu.set(SAME_FOLDER if self.same_folder else str(self.out_dir))

    def refresh_controls(self) -> None:
        """Enable only what makes sense right now."""
        idle, has_files = not self.busy, bool(self.files)
        state = lambda ok: "normal" if ok else "disabled"  # noqa: E731
        self.add_btn.configure(state=state(idle))
        if has_files and idle:
            self.remove_btn.grid() if self.selection else self.remove_btn.grid_remove()
            self.clear_btn.grid()
        else:
            self.remove_btn.grid_remove()
            self.clear_btn.grid_remove()
        for button in (*self.tile_buttons.values(), *self.preset_buttons.values()):
            button.configure(state=state(idle))
        for widget in getattr(self, "option_widgets", {}).values():
            for item in (widget.values() if isinstance(widget, dict) else [widget]):
                item.configure(state=state(idle))
        self.dest_menu.configure(state=state(idle))
        self.merge_switch.configure(state=state(idle))
        self.merge_name_entry.configure(state=state(idle))

        if self.busy:
            cancelling = self.cancel_event.is_set()
            self.main_btn.configure(text="Cancelling…" if cancelling else "Cancel",
                                    state=state(not cancelling), fg_color=C["secondary"],
                                    hover_color=C["secondary_hover"], text_color=C["text"],
                                    text_color_disabled=C["muted"])
        else:
            ready = has_files and all(self.target.get(p) for p in self.files)
            self.main_btn.configure(text="Convert", state=state(ready),
                                    fg_color=C["accent"] if ready else C["secondary"],
                                    hover_color=C["accent_hover"], text_color=C["on_accent"],
                                    text_color_disabled=C["muted"])
        self.refresh_texts()

    def refresh_texts(self) -> None:
        """Counts, hints, group headers, the 'Save as' names, and the sentence above Convert."""
        n = len(self.files)
        self.count_label.configure(text=describe_files(self.files) if n else "No files yet")
        if self.busy:
            hint = ""
        elif self.selection and self.done_text and any(p in self.outputs for p in self.selection):
            hint = "Double-click to show the converted file"
        elif self.selection:
            hint = "Double-click or press F2 to rename"
        elif len(self.kinds()) > 1:
            hint = "Click a group or file to set its format"
        else:
            hint = ""
        self.hint_label.configure(text=hint)
        merged = self.merged()
        for kind, header in self.headers.items():
            group = [p for p in self.files if category_of(p) == kind]
            engine = engine_for(kind)
            header.update_info(len(group), {self.target[p] for p in group},
                               merged=bool(group) and all(p in merged for p in group),
                               missing=engine if engine in self.missing else None,
                               installing=engine in self.installing)
        if self.busy:
            return
        if not self.done_text:  # while a result is shown, the rows keep their ✓ / ✗ / Cancelled
            for row in self.rows.values():
                engine = engine_for(category_of(row.path))
                if engine in self.missing:
                    row.set_status(f"Needs {engine}", "fail")
                else:
                    row.set_status(self.output_label(row.path))
                row.set_result(None)
        if self.done_text:
            text = self.done_text
        elif not n:
            text = "Add some files to get started."
        else:
            merge_name = self.merge_name_var.get().strip() or "combined"
            plan = {p: (self.target[p], self.opts[p]) for p in self.order}
            text = plan_sentence(plan, None if self.same_folder else self.out_dir, merged, merge_name)
        self.sentence.configure(text=text)

    # ---------- user actions ----------

    def on_install_engine(self, kind: str) -> None:
        engine = engine_for(kind)
        if engine in self.installing:  # "Check again"
            self.missing = missing_engines()
            if engine not in self.missing:
                self.installing.discard(engine)
                self.log(f"{engine} found. Ready to convert.")
            else:
                self.log(f"{engine} still isn't found. If the install finished, try restarting "
                         "Uni-Converter.")
        else:
            try:
                install_with_winget(engine)
                self.installing.add(engine)
                self.log(f"Installing {engine} in a new window. Click “Check again” when it's done.")
            except OSError as exc:
                self.log(f"Couldn't start the installer: {exc}")
        self.refresh_texts()

    def on_merge_toggle(self) -> None:
        self.changed()

    def on_destination(self, choice: str) -> None:
        if choice == CHOOSE_FOLDER:
            folder = filedialog.askdirectory(title="Choose where to save",
                                             initialdir=str(self.out_dir) if self.out_dir else None)
            if folder:
                self.out_dir, self.same_folder = Path(folder), False
        elif choice == SAME_FOLDER:
            self.same_folder = True
        else:
            self.same_folder = False
        self.save_prefs(same_folder=self.same_folder, out_dir=str(self.out_dir or ""))
        self.done_text = None
        self.refresh_destination()
        self.refresh_texts()

    def on_drop(self, event):
        if not self.busy:
            # event.data is a Tcl list: paths with spaces come wrapped in {braces}
            self.add_files(expand_dropped(self.root.tk.splitlist(event.data)))
        return event.action

    def on_add(self) -> None:
        if self.busy:
            return
        patterns = " ".join(f"*.{ext}" for ext in all_input_extensions())
        chosen = filedialog.askopenfilenames(
            title="Choose files to convert",
            filetypes=[("Supported files", patterns), ("All files", "*.*")],
        )
        self.add_files(chosen)

    def on_remove(self) -> None:
        if self.busy or not self.selection:
            return
        self.close_editor(save=False)
        for path in list(self.selection):
            self.files.remove(path)
            self.rows.pop(path).destroy()
            for store in (self.names, self.outputs, self.target, self.opts):
                store.pop(path, None)
        self.selection.clear()
        self.done_text = None
        self.layout_list()
        self.refresh()

    def on_clear(self) -> None:
        if self.busy:
            return
        self.close_editor(save=False)
        for widget in (*self.rows.values(), *self.headers.values()):
            widget.destroy()
        for store in (self.rows, self.headers, self.names, self.outputs, self.target, self.opts):
            store.clear()
        self.files.clear()
        self.order.clear()
        self.selection.clear()
        self.done_text = None
        self.open_btn.grid_remove()
        self.refresh()

    def toggle_details(self) -> None:
        if self.log_box.winfo_manager():
            self.log_box.grid_remove()
            self.details_btn.configure(text="Show details")
        else:
            self.log_box.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
            self.details_btn.configure(text="Hide details")

    def on_open_folder(self) -> None:
        if self.last_folder and self.last_folder.exists():
            os.startfile(self.last_folder)

    @staticmethod
    def show_in_explorer(path: Path) -> None:
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            os.startfile(path.parent)

    def on_convert_or_cancel(self) -> None:
        if self.busy:
            self.on_cancel()
        else:
            self.on_convert()

    def on_cancel(self) -> None:
        self.cancel_event.set()
        self.now_label.configure(text="Stopping after the files in progress…")
        self.refresh_controls()

    def on_convert(self, only: set[Path] | None = None) -> None:
        """Convert every file (or just `only`), each to its own format with its own options."""
        files = [p for p in self.order if only is None or p in only]
        if self.busy or not files or not all(self.target.get(p) for p in files):
            return  # the button is disabled then; this guards Ctrl+Enter
        self.close_editor(save=True)
        self.close_settings()
        out_dir = None if self.same_folder else self.out_dir
        merged = self.merged(among=set(files))
        merge_name = self.merge_name_var.get().strip() or None
        jobs = [(p, self.target[p], self.names.get(p), dict(self.opts[p])) for p in files if p not in merged]
        formats = {fmt for _p, fmt, _n, _o in jobs} | ({"pdf"} if merged else set())

        for path in files:
            self.outputs.pop(path, None)
            self.rows[path].set_status("Waiting")
            self.rows[path].set_result(None)
        self.started.clear()
        self.fraction.clear()
        self.run_total, self.run_done, self.run_started = len(files), 0, time.monotonic()
        self.progress.set(0)
        self.count_done.configure(text=f"0 of {len(files)} done")
        where = "next to originals" if not out_dir else out_dir.name
        self.target_label.configure(text=f"{next(iter(formats)).upper()}, {where}"
                                    if len(formats) == 1 else where.capitalize())
        self.now_label.configure(text="Starting…")
        self.sentence.grid_remove()
        self.progress_box.grid(row=1, column=0, sticky="ew")  # where the sentence was
        self.open_btn.grid_remove()
        self.cancel_event.clear()
        self.done_text = None
        self.set_busy(True)
        self.log(f"--- Converting {len(files)} file(s) ---")
        self.worker = threading.Thread(
            target=self._work, args=(jobs, merged, merge_name, out_dir), daemon=True)
        self.worker.start()

    def set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.close_editor(save=True)
        self.refresh_controls()

    def on_close(self) -> None:
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno("Uni-Converter", "A conversion is still running. Quit anyway?"):
                return
            self.cancel_event.set()  # don't start any more files
        if self.pool:
            self.pool.shutdown(wait=False, cancel_futures=True)
        if self.manager:
            self.manager.shutdown()
        self.thumb_pool.shutdown(wait=False, cancel_futures=True)
        if self.server:
            self.server.close()
        self.root.destroy()

    def log(self, message: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", message + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    # ---------- background work ----------

    def _submit(self, fn, *args) -> Future:
        """Run one conversion in a helper process; several run side by side.

        Engines like PyMuPDF hold Python's GIL while they work, which froze the window even
        from a background thread. Helper processes have their own, so the window stays smooth.
        """
        if self.pool is None:
            try:
                context = multiprocessing.get_context("spawn")
                self.pool = ProcessPoolExecutor(max_workers=WORKERS, mp_context=context)
                if self.manager is None:
                    self.manager = context.Manager()
                    self.progress_queue = self.manager.Queue()
            except (OSError, ValueError, EOFError):
                self.pool = None
        if self.pool is None:  # no helper processes available: convert right here, one by one
            future: Future = Future()
            try:
                future.set_result(fn(*args))
            except Exception as exc:
                future.set_exception(exc)
            return future
        return self.pool.submit(fn, *args)

    def _work(self, jobs: list[tuple[Path, str, str | None, dict]], merged: list[Path],
              merge_name: str | None, out_dir: Path | None) -> None:
        """Runs in a background thread. Never touch widgets here; send events instead.

        Keeps up to WORKERS conversions going at once, but only one LibreOffice job at a time
        (two copies of LibreOffice trip over each other).
        """
        put = self.events.put
        tasks = []  # (sources, is_office, kind, make_call)
        if merged:
            tasks.append((merged, False, "merge",
                          lambda: self._submit(combine_images_to_pdf, merged, out_dir, merge_name)))
        for src, to, name, options in jobs:
            tasks.append(([src], category_of(src) in OFFICE, "file",
                          lambda s=src, t=to, n=name, o=options: self._submit(
                              convert_in_helper, str(s), t, str(out_dir) if out_dir else None, n, o,
                              self.progress_queue)))
        running: dict[Future, tuple] = {}
        ok = failed = cancelled = 0
        while tasks or running:
            if self.cancel_event.is_set() and tasks:
                for sources, _office, _kind, _call in tasks:
                    for src in sources:
                        put(("row", src, "Cancelled", "muted"))
                    cancelled += len(sources)
                tasks = []
            office_busy = any(task[1] for task in running.values())
            while tasks and len(running) < WORKERS and not self.cancel_event.is_set():
                index = next((i for i, t in enumerate(tasks) if not (t[1] and office_busy)), None)
                if index is None:
                    break
                task = tasks.pop(index)
                for src in task[0]:
                    put(("start", src, "Combining…" if task[2] == "merge" else "Converting…"))
                running[task[3]()] = task
                office_busy = office_busy or task[1]
            names = [t[0][0].name if t[2] == "file" else f"{len(t[0])} images into one PDF"
                     for t in running.values()]
            put(("now", f"Converting {names[0]}" if len(names) == 1 else f"Converting {len(names)} files at once"
                 if names else ""))
            if not running:
                continue
            finished, _ = wait(list(running), timeout=0.25, return_when=FIRST_COMPLETED)
            for future in finished:
                sources, _office, kind, _call = running.pop(future)
                try:
                    result = future.result()
                    outputs = [result] if kind == "merge" else list(result)
                    size = sum(Path(o).stat().st_size for o in outputs if Path(o).exists())
                    for src in sources:
                        label = (f"✓  in {outputs[0].name}" if kind == "merge" else
                                 f"✓  {outputs[0].name}" if len(outputs) == 1 else f"✓  {len(outputs)} files")
                        put(("row", src, label, "ok"))
                        put(("output", src, Path(outputs[0]), None if kind == "merge" else size))
                    for out in outputs:
                        put(("log", f"OK      {', '.join(s.name for s in sources)} -> {out}"))
                    put(("folder", Path(outputs[0]).parent))
                    ok += len(sources)
                except BrokenProcessPool:
                    self.pool = None  # start fresh helpers for the rest
                    for src in sources:
                        put(("row", src, "✗  The converter stopped unexpectedly", "fail"))
                    put(("log", f"FAILED  {', '.join(s.name for s in sources)}: the helper process stopped. "
                                "The file may be damaged."))
                    failed += len(sources)
                except Exception as exc:
                    for src in sources:
                        put(("row", src, f"✗  {short_reason(exc)}", "fail"))
                    put(("log", f"FAILED  {', '.join(s.name for s in sources)}: {describe(exc)}"))
                    failed += len(sources)
                put(("finished", sources))
        put(("done", (ok, failed, cancelled)))

    def _tick(self) -> None:
        """The window's heartbeat: applies news from workers, helpers and other launches."""
        try:
            self._drain_events()
            self._drain_progress()
        finally:
            self.root.after(TICK_BUSY_MS if self.busy else TICK_IDLE_MS, self._tick)

    def _drain_events(self) -> None:
        while True:
            try:
                kind, *data = self.events.get_nowait()
            except queue.Empty:
                return
            if kind == "log":
                self.log(data[0])
            elif kind == "now":
                if not self.cancel_event.is_set() and data[0]:
                    self.now_label.configure(text=clip(data[0], 34))
            elif kind == "start":
                path, text = data
                self.started[path] = time.monotonic()
                self.fraction[path] = 0.0
                if path in self.rows:
                    self.rows[path].set_status(text, "accent_text")
            elif kind == "row":
                path, text, tone = data
                if path in self.rows:
                    self.rows[path].set_status(text, tone)
            elif kind == "finished":
                for path in data[0]:
                    self.started.pop(path, None)
                    self.fraction.pop(path, None)
                self.run_done += len(data[0])
                self.update_overall()
            elif kind == "output":
                path, output, size = data
                self.outputs[path] = output
                if path in self.rows and size is not None:
                    self.rows[path].set_result(size)
            elif kind == "folder":
                self.last_folder = data[0]
            elif kind == "thumb":
                path, image = data
                if path in self.rows:
                    self.rows[path].set_thumbnail(ctk.CTkImage(light_image=image, dark_image=image,
                                                               size=(40, 40)))
            elif kind == "incoming":
                self.on_incoming(data[0])
            elif kind == "done":
                self.finish(*data[0])

    def _drain_progress(self) -> None:
        """Video/audio progress from the helper processes: per-row percent and time left."""
        if not (self.busy and self.progress_queue):
            return
        changed = False
        for _ in range(500):
            try:
                src, fraction = self.progress_queue.get_nowait()
            except (queue.Empty, OSError, EOFError):
                break
            path = Path(src)
            if path in self.started:
                self.fraction[path] = fraction
                changed = True
        if not changed:
            return
        for path, fraction in self.fraction.items():
            if path in self.rows and 0 < fraction < 1:
                left = time_left(time.monotonic() - self.started[path], fraction)
                self.rows[path].set_status(f"{fraction:.0%}" + (f", {left}" if left else ""), "accent_text")
        self.update_overall()

    def update_overall(self) -> None:
        if not self.run_total:
            return
        done = self.run_done + sum(self.fraction.values())
        self.progress.set(min(done / self.run_total, 1))
        self.count_done.configure(text=f"{self.run_done} of {self.run_total} done")

    def finish(self, ok: int, failed: int, cancelled: int) -> None:
        parts = [f"{ok} converted"] + ([f"{failed} failed"] if failed else []) \
            + ([f"{cancelled} cancelled"] if cancelled else [])
        self.done_text = "Done: " + ", ".join(parts) + "."
        self.log(self.done_text)
        self.progress_box.grid_remove()
        self.sentence.grid()
        if ok and self.last_folder:
            self.open_btn.grid(row=4, column=0, pady=(8, 0))
        self.set_busy(False)
        if failed and not self.log_box.winfo_manager():
            self.toggle_details()
        took = time.monotonic() - self.run_started
        if took > NOTIFY_AFTER_S and self.root.focus_displayof() is None:
            notify.flash_taskbar(self.root.winfo_id())
            notify.toast("Uni-Converter", self.done_text.replace("Done: ", "").capitalize())


def make_root() -> tuple[ctk.CTk, bool]:
    """A drag-and-drop-capable window if tkinterdnd2 works, otherwise a plain one."""
    if sys.platform == "win32":
        try:  # its own taskbar identity, so Windows shows our icon rather than Python's
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("UniConverter.App")
        except (AttributeError, OSError):
            pass
    if TkinterDnD is not None:
        class DnDWindow(ctk.CTk, TkinterDnD.DnDWrapper):
            def __init__(self):
                super().__init__()
                self.TkdndVersion = TkinterDnD._require(self)
        try:
            return DnDWindow(), True
        except (RuntimeError, tk.TclError):
            pass
    return ctk.CTk(), False


def run_gui(files=(), out_dir: Path | None = None, quick_to: str | None = None) -> None:
    """Open the window, or hand the files to the one that's already open."""
    server = instance.claim()
    if server is None and instance.send(instance.resolve(files), quick_to):
        return  # the open window took them
    root, dnd = make_root()
    app = App(root, files, out_dir, dnd=dnd, quick_to=quick_to)
    if server:
        app.attach_server(server)
    root.mainloop()


def main() -> None:
    run_gui(sys.argv[1:])

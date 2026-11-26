"""Quality and size options, and the named presets built from them.

Options are a plain dict so they can be saved in settings and sent to the helper process:

    quality  "high" | "balanced" | "small"   images (JPG/WEBP), video, lossy audio
    size     int | None                       images: longest side in px; video/GIF: height in px
    dpi      int                              PDF pages to images
    proxy    bool                             video to MOV: DNxHR editing proxy instead of H.264
    rate     int                              audio sample rate (Hz), e.g. 48000 for editing

Anything not given uses the defaults, which match how the app worked before options existed.
"""

from dataclasses import dataclass, field

QUALITIES = ("high", "balanced", "small")
LOSSY_IMAGE = {"jpg", "webp"}
VIDEO_OUT = {"mp4", "mov", "mkv", "webm", "avi"}
LOSSY_AUDIO = {"mp3", "m4a", "aac", "ogg", "opus"}

IMAGE_QUALITY = {"jpg": {"high": 95, "balanced": 85, "small": 72},
                 "webp": {"high": 92, "balanced": 82, "small": 68}}
VIDEO_CRF = {"high": 18, "balanced": 23, "small": 28}  # lower = better quality, bigger file
WEBM_CRF = {"high": 24, "balanced": 32, "small": 38}
AUDIO_KBPS = {"high": 320, "balanced": 192, "small": 128}

IMAGE_SIZES = (None, 3840, 1920, 1280)  # longest side
VIDEO_SIZES = (None, 2160, 1080, 720, 480)  # height
GIF_SIZES = (480, 320, 720)  # height; GIFs are always scaled down
PDF_DPIS = (150, 300)


def option_fields(kind: str, fmt: str) -> list[str]:
    """Which options make sense when converting a `kind` file to `fmt`, in display order."""
    if kind == "image":
        return (["quality"] if fmt in LOSSY_IMAGE else []) + (["size"] if fmt not in ("ico", "pdf") else [])
    if kind == "video" and fmt in VIDEO_OUT:
        return ["quality", "size"] + (["proxy"] if fmt == "mov" else [])
    if kind == "video" and fmt == "gif":
        return ["size"]
    if kind in ("video", "audio") and fmt in LOSSY_AUDIO:
        return ["quality"]
    if kind in ("video", "audio") and fmt == "wav":
        return ["rate"]
    if kind == "pdf" and fmt in ("png", "jpg"):
        return ["dpi"]
    return []


def clean(options: dict | None, kind: str, fmt: str) -> dict:
    """Keep only the options that apply, with valid values."""
    options = options or {}
    allowed = {
        "quality": QUALITIES,
        "size": GIF_SIZES if fmt == "gif" else (IMAGE_SIZES if kind == "image" else VIDEO_SIZES),
        "dpi": PDF_DPIS,
        "proxy": (True, False),
        "rate": (44100, 48000),
    }
    return {key: options[key] for key in option_fields(kind, fmt)
            if key in options and options[key] in allowed[key]}


# ---------- what each option means to the engines ----------

def image_save_options(fmt: str, options: dict) -> dict:
    if fmt in IMAGE_QUALITY:
        quality = IMAGE_QUALITY[fmt][options.get("quality", "balanced" if fmt == "webp" else "high")]
        return {"quality": quality, **({"optimize": True} if fmt == "jpg" else {})}
    return {"resolution": 150} if fmt == "pdf" else {}


def ffmpeg_args(fmt: str, options: dict) -> list[str]:
    """FFmpeg output options for one target format, with the user's options applied."""
    quality = options.get("quality", "balanced")
    height = options.get("size")
    scale = ["-vf", f"scale=-2:'min({height},ih)'"] if height else []

    if fmt in LOSSY_AUDIO:
        kbps = AUDIO_KBPS[quality] if "quality" in options else None
        codec = {"mp3": "libmp3lame", "m4a": "aac", "aac": "aac", "ogg": "libvorbis", "opus": "libopus"}[fmt]
        if kbps is None:  # the original defaults
            default = {"mp3": ["-q:a", "2"], "ogg": ["-q:a", "5"], "opus": ["-b:a", "128k"]}
            return ["-vn", "-c:a", codec, *default.get(fmt, ["-b:a", "192k"])]
        return ["-vn", "-c:a", codec, "-b:a", f"{min(kbps, 256) if fmt == 'opus' else kbps}k"]
    if fmt == "wav":
        return ["-vn", "-c:a", "pcm_s16le", *(["-ar", str(options["rate"])] if "rate" in options else [])]
    if fmt == "flac":
        return ["-vn", "-c:a", "flac"]
    if fmt == "gif":
        gif_height = height or 480
        palette = (f"fps=12,scale=-2:'min({gif_height},ih)':flags=lanczos,"
                   "split[a][b];[a]palettegen[p];[b][p]paletteuse")
        return ["-an", "-filter_complex", palette, "-loop", "0"]
    if fmt == "mov" and options.get("proxy"):
        # DNxHR LB: light, edit-friendly proxy that DaVinci Resolve and Premiere play smoothly.
        return [*scale, "-c:v", "dnxhd", "-profile:v", "dnxhr_lb", "-pix_fmt", "yuv422p",
                "-c:a", "pcm_s16le", "-ar", "48000"]
    if fmt == "webm":
        return [*scale, "-c:v", "libvpx-vp9", "-crf", str(WEBM_CRF[quality]), "-b:v", "0",
                "-row-mt", "1", "-c:a", "libopus"]
    if fmt == "avi":
        q = {"high": 2, "balanced": 3, "small": 5}[quality]
        return [*scale, "-c:v", "mpeg4", "-q:v", str(q), "-c:a", "libmp3lame", "-q:a", "3"]
    # mp4 / mov / mkv: H.264, the format every phone, browser and editor plays
    audio_kbps = {"high": 256, "balanced": 160, "small": 128}[quality]
    args = [*scale, "-c:v", "libx264", "-crf", str(VIDEO_CRF[quality]), "-preset", "medium",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", f"{audio_kbps}k"]
    return args + (["-movflags", "+faststart"] if fmt == "mp4" else [])


# ---------- presets ----------

@dataclass(frozen=True)
class Preset:
    id: str
    label: str
    kinds: tuple[str, ...]  # which kinds of file it's for
    format: str
    options: dict = field(default_factory=dict)

    def applies_to(self, kind: str) -> bool:
        return kind in self.kinds


PRESETS = (
    Preset("web", "For the web", ("image",), "webp", {"quality": "balanced", "size": 1920}),
    Preset("chat", "Small for chats", ("image",), "jpg", {"quality": "small", "size": 1280}),
    Preset("youtube", "YouTube 1080p", ("video",), "mp4", {"quality": "high", "size": 1080}),
    Preset("share", "Small MP4 to share", ("video",), "mp4", {"quality": "small", "size": 720}),
    Preset("proxy", "Editing proxy", ("video",), "mov", {"proxy": True, "size": 1080}),
    Preset("edit_audio", "Audio for editing", ("video", "audio"), "wav", {"rate": 48000}),
    Preset("podcast", "Voice MP3", ("audio",), "mp3", {"quality": "small"}),
    Preset("sharp_pages", "Sharp page images", ("pdf",), "png", {"dpi": 300}),
)


def presets_for(kind: str) -> list[Preset]:
    return [preset for preset in PRESETS if preset.applies_to(kind)]


def find_preset(preset_id: str) -> Preset | None:
    return next((p for p in PRESETS if p.id == preset_id), None)

<div align="center">

# Uni-Converter

**Convert images, video, audio, Office documents and PDFs on your own computer.**
No uploads, no accounts, no sketchy converter websites.

![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![Offline](https://img.shields.io/badge/works-100%25%20offline-2ea44f)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

[**Download**](../../releases/latest) · [Features](#features) · [Presets](#presets) · [Supported formats](#supported-formats) · [Command line](#command-line) · [Build from source](#build-from-source)

<!-- Screenshot: save one as docs/screenshot.png, then remove these comment markers.
![Uni-Converter](docs/screenshot.png)
-->

</div>

---

## Why

Online converters make you upload your files to someone else's server, cap file sizes, add
watermarks and show ads. Uni-Converter is one small Windows app that does the same job using
trusted open-source engines running locally. Nothing leaves your machine.

## Features

**Converting**
- **Drag & drop** files or whole folders; they're grouped by type (Images, Videos, PDFs…)
- **Each file gets its own format.** Click a file or a group to choose; mixed batches convert in one go
- **Presets** for everyday jobs: *YouTube 1080p*, *Small MP4 to share*, *Editing proxy*, *For the web*… ([list](#presets))
- **Quality and size options**: JPG/WEBP quality, maximum image size, video resolution and quality,
  MP3 bitrate, sharp 300 dpi PDF pages, 48 kHz audio for editing
- **Shrink files in place**: an MP4 can become a smaller MP4, a photo a smaller photo
- **Images to one PDF**: combine scans or photos into a single PDF
- **iPhone HEIC** photos to JPG or PNG

**While it works**
- **Several files at once**, in helper processes, so the window never freezes
- **Real progress for video and audio**: percent done and time left on each file
- **Before → after sizes** on every finished file ("9.0 MB → 2.6 MB, 71% smaller")
- **Cancel any time**; finished files are kept
- **A Windows notification** and a blinking taskbar button when a long batch finishes in the background

**Around Windows**
- **Right-click menu in File Explorer**: *Uni-Converter ▸ Convert to JPG / MP4 / PDF…* (turn it on in ⚙ Settings)
- **One window**: files sent from Explorer join the window that's already open
- **Thumbnails** of photos, PDF pages and video frames in the list
- **Engine check**: if FFmpeg or LibreOffice is missing, its group says so and offers to install it

**Safe by default**
- Originals are never modified, and existing files are never overwritten (`photo.jpg` → `photo (1).jpg`)
- Rename any output before converting (double-click it or press F2)
- Light & dark mode, adjustable text size, sharp on high-DPI screens, and it remembers your choices

## Installation

1. Download **`UniConverter.exe`** from the [latest release](../../releases/latest). No installer is needed.
2. *(Optional)* Install the engines for the formats you need. The app offers to do this for you:

   | For | Install |
   |---|---|
   | Video & audio | `winget install Gyan.FFmpeg` |
   | Word, Excel, PowerPoint | `winget install TheDocumentFoundation.LibreOffice` |

   Images and PDFs work without either of them.

3. Double-click `UniConverter.exe`, add files, pick a format or a preset, then click **Convert**.

> **Windows SmartScreen** may warn you the first time because the app isn't code-signed.
> Click **More info → Run anyway**, or [build it yourself](#build-from-source).

### Right-click menu

Open **⚙ Settings** in the app and turn on **Show in File Explorer's right-click menu**
(or run `UniConverter.exe --install-menu`). Then right-click any supported file:
**Uni-Converter ▸ Open in Uni-Converter / Convert to …**. On Windows 11 it's under
**Show more options**. It's stored for your user only, no admin rights needed, and turning it off
removes it completely.

## Presets

| Preset | For | Makes |
|---|---|---|
| For the web | images | WEBP, up to 1920 px, balanced quality |
| Small for chats | images | JPG, up to 1280 px, small |
| YouTube 1080p | video | MP4 (H.264), 1080p, high quality |
| Small MP4 to share | video | MP4, 720p, small |
| Editing proxy | video | MOV, DNxHR LB, 1080p: smooth editing in DaVinci Resolve or Premiere |
| Audio for editing | video, audio | WAV, 48 kHz |
| Voice MP3 | audio | MP3, 128 kbps |
| Sharp page images | PDF | PNG, 300 dpi |

## Supported formats

| Kind | From | To |
|---|---|---|
| Images | png, jpg, webp, bmp, gif, tiff, ico, heic | png, jpg, webp, bmp, gif, tiff, ico, pdf |
| Video | mp4, mov, mkv, avi, webm, m4v, wmv, flv | mp4, mkv, mov, webm, avi, **gif**, mp3, wav, flac, m4a, ogg |
| Audio | mp3, wav, flac, aac, m4a, ogg, opus, wma | mp3, wav, flac, m4a, aac, ogg, opus |
| Documents | docx, doc, odt, rtf | pdf, docx, odt, rtf, txt |
| Spreadsheets | xlsx, xls, ods, csv | pdf, xlsx, ods, csv |
| Presentations | pptx, ppt, odp | pdf, pptx, odp |
| PDF | pdf | docx, txt, png / jpg (one image per page) |

`jpeg`, `tif` and `heif` are accepted as aliases. Run `uniconverter --formats` for the full list.

## Command line

```powershell
uniconverter photo.heic --to jpg
uniconverter IMG_2041.heic --to jpg --name "beach day"
uniconverter *.png --to webp --size 1920 -o converted
uniconverter vacation.mp4 --to mp4 --quality small --size 720
uniconverter *.mp4 --preset proxy
uniconverter report.docx --to pdf
uniconverter scan1.jpg scan2.jpg --to pdf --merge
uniconverter --presets
```

| Option | What it does |
|---|---|
| `-t`, `--to FORMAT` | Target format, e.g. `jpg`, `mp3`, `pdf` |
| `--preset NAME` | A ready-made setting (see `--presets`) |
| `-q`, `--quality high\|balanced\|small` | Images (JPG/WEBP), video and MP3-style audio |
| `-s`, `--size PX` | Images: longest side. Video: height (2160, 1080, 720, 480) |
| `--dpi 150\|300` | PDF pages to images |
| `-o`, `--output FOLDER` | Where to save (default: next to each original) |
| `-n`, `--name NAME` | Name for the output (one file, or with `--merge`) |
| `--merge` | Combine all images into one PDF (with `--to pdf`) |
| `--notify` | Show a Windows notification when done |
| `--install-menu` / `--uninstall-menu` | Add or remove the File Explorer right-click menu |
| `--formats` / `--presets` | List what's supported |
| `--gui` | Open the window |

If you run it without `--to`, the window opens with the given files already added.
From source, use `python -m uniconverter` in place of `uniconverter`.

## Build from source

Requires **Python 3.10+** on Windows.

```powershell
git clone https://github.com/<your-username>/Uni-Converter.git
cd Uni-Converter
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt

python -m uniconverter        # run the app
python -m pytest              # run the tests (FFmpeg/LibreOffice tests skip if not installed)
.\build_exe.ps1               # build dist\UniConverter.exe
```

### Releases

GitHub Actions runs the tests and builds the `.exe` on every push. Pushing a version tag
publishes a release with the `.exe` attached:

```powershell
git tag v1.0.0
git push origin v1.0.0
```

## How it works

Uni-Converter doesn't reimplement file formats. It's a thin, careful layer over proven engines:

| Engine | Used for |
|---|---|
| [Pillow](https://python-pillow.org/) + [pillow-heif](https://github.com/bigcat88/pillow_heif) | Images, HEIC |
| [FFmpeg](https://ffmpeg.org/) | Video & audio |
| [LibreOffice](https://www.libreoffice.org/) (headless) | Word, Excel, PowerPoint |
| [PyMuPDF](https://pymupdf.readthedocs.io/) + [pdf2docx](https://github.com/ArtifexSoftware/pdf2docx) | PDF to images, text, Word |
| [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) + [tkinterdnd2](https://github.com/Eliav2/tkinterdnd2) | Window, light & dark mode, drag & drop |

```
uniconverter/
├── formats.py     format table: what converts to what
├── options.py     quality / size options and the presets
├── core.py        convert(): picks the right engine for each file
├── images.py      Pillow
├── media.py       FFmpeg
├── documents.py   LibreOffice
├── pdfs.py        PyMuPDF / pdf2docx
├── paths.py       never-overwrite file naming
├── tools.py       finding and running FFmpeg / LibreOffice, live FFmpeg progress
├── cli.py         command line (argparse)
├── gui.py         the window (CustomTkinter); converts in helper processes
├── wording.py     the window's sentences, sizes and times
├── thumbs.py      list thumbnails
├── instance.py    one window for every launch
├── shellmenu.py   File Explorer right-click menu
└── notify.py      Windows notifications
```

## Privacy

Uni-Converter makes **no internet requests**. Your files are read and written only on your own disk.
The only network use is a local-only connection (127.0.0.1) so a second launch can hand its files
to the window that's already open.

## Contributing

Issues and pull requests are welcome. Please run `python -m pytest` before opening a PR.

## License

[MIT](LICENSE)

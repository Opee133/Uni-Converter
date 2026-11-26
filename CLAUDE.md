# Uni-Converter: offline file converter (learning project)

## What this is
A personal tool that converts files (images, video, audio, Office documents, PDFs) entirely on my own
computer, so I never have to upload files to sketchy online converter websites again.
I'll publish it on GitHub and package it as a Windows app I can use every day.

## How to work with me
I'm a BSCS student. Build features directly: write the code, run the tests, and explain the
important parts briefly so I can still learn from it.

- Keep the existing structure and conventions (below); follow the design decisions.
- Run `python -m pytest` after changes and fix anything that breaks.
- Ask me before adding any new library or tool to the project.
- Keep explanations practical and short.

## My setup
- Windows, PowerShell, VS Code
- Python 3.12 in a virtual environment: `.venv` (activate with `.venv\Scripts\activate`)
- Project folder: `C:\Users\YDAN\Desktop\Codes\Uni-Converter`
- Git + GitHub (repo: `Uni-Converter`)
- Engines installed or planned: Pillow, FFmpeg, LibreOffice; pandoc is optional

## How the tool works (design decisions)
- Don't reimplement file formats. Call trusted open-source engines and build the app around them:
  - Images (png, jpg, webp, bmp, gif, tiff, ico, heic): **Pillow** (+ pillow-heif for iPhone HEIC)
  - Video/audio (mp4, mov, mkv, mp3, wav, ...): **FFmpeg** via `subprocess`
  - Word/Excel/PowerPoint (docx, xlsx, pptx, ...): **LibreOffice** headless (`soffice --convert-to`) via `subprocess`
  - PDF: **PyMuPDF** (PDF to images/text), **pdf2docx** (PDF to Word)
- Everything runs offline. Nothing is ever uploaded.
- Never modify the original file.
- Never overwrite an existing file: `photo.jpg` exists, so save as `photo (1).jpg`, then `photo (2).jpg`, and so on.
- Error messages should be friendly and say what to do (e.g. "FFmpeg isn't installed: run winget install Gyan.FFmpeg").

## Roadmap (one step at a time, commit after each)
0. Setup: project folder, venv, Git, GitHub repo
1. **Images**: `convert.py` turns one image into another format with Pillow
   - Challenges: handle transparent PNG to JPG (convert to RGB), never overwrite (`photo (1).jpg`),
     print usage instead of crashing when arguments are missing
2. Real command line: `argparse` (`convert.py photo.png --to jpg -o outfolder`), multiple files at once
3. Video & audio: call FFmpeg with `subprocess`, handle errors, video to mp3 (extract audio), video to gif
4. Documents: call LibreOffice headless for docx/pptx/xlsx to pdf and back
5. PDFs: PDF to images (one per page), PDF to text, PDF to Word; images combined into one PDF
6. Clean structure: turn it into a package (`uniconverter/`) with a format table saying which format converts to which
7. GUI: a CustomTkinter window (files grouped by type, Output panel, convert in helper processes, log box)
8. Tests: pytest for each converter
9. Ship it: `pyproject.toml`, PyInstaller build to `UniConverter.exe`, GitHub Actions to build releases,
   Windows right-click "Send to" shortcut

## Current progress
**Feature-complete for v1.0.0 (2026-11-27).** Steps 1–9 plus the v1 extras:
CustomTkinter window (files grouped by type, per-file formats, Output panel), presets and
quality/size options (`options.py`), live FFmpeg progress, parallel helper processes,
thumbnails, before/after sizes, engine check with winget install, Windows notifications,
File Explorer right-click menu (`shellmenu.py`) and one-window handoff (`instance.py`).
`convert.py` is my own first Step 1 script; the real CLI is `python -m uniconverter`.
Still to do by hand: delete `uniconverter/theme.py` and `tests/test_theme.py` (old sv-ttk look),
add `docs/screenshot.png`, push to GitHub, tag `v1.0.0`.

## Conventions
- Use `pathlib.Path` for file paths, not string manipulation
- Keep functions small, with one job each
- Commit messages: `Step N: what I did` (e.g. `Step 1: image converter`)
- Don't commit `.venv/`, `__pycache__/`, test output files, or `.claude/settings.local.json`

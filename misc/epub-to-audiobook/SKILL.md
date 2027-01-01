---
name: epub-to-audiobook
description: Convert an epub on this Mac into a compressed, chaptered .m4b audiobook by narrating it with the Kokoro TTS model on the captain's WSL machine (ssh alias "wsl", RTX 2060 GPU), and optionally into a read-along EPUB 3 (word-synced Media Overlays with the audio embedded). Use when the captain asks to turn an epub/ebook into an audiobook, m4b, mp3, or read-along / media-overlay / synced epub, or to check on / fetch a running audiobook conversion.
---

# epub to audiobook (Kokoro on WSL)

Pipeline: Mac epub -> scp to WSL -> audiblez (Kokoro-82M, CUDA) in a detached tmux job -> ffmpeg AAC mono compression keeping chapters and cover -> scp the .m4b back to the Mac.

Optional last leg (on the Mac, no WSL needed): original epub + that .m4b -> local Whisper (mlx-whisper) word timestamps -> match to the epub's words -> EPUB 3 with Media Overlays (`scripts/overlay/`).

Driver: `~/.claude/skills/epub-to-audiobook/scripts/epub2m4b.sh` (it pushes `remote.sh` to `~/audiobooks/bin/` on WSL each run).

## Steps

1. **Find the epub** on the Mac (commonly `~/Downloads/EPUBs/`, or the Calibre Library). Match by title; if several match, pick the `.epub` and ask only if genuinely ambiguous.
2. **Setup (first time, or if start fails with a missing venv):** `epub2m4b.sh setup`. It installs uv and a Python 3.12 venv with audiblez under `~/audiobooks/.venv` on WSL (no sudo) and prints whether CUDA is visible. It needs `ffmpeg` on WSL (already installed); if a sudo apt install is ever needed, ask the captain to run it - never type a sudo password.
3. **Start:** `epub2m4b.sh start "<epub path>" [--voice bm_george] [--kbps 64] [--speed 1.0] [--name <slug>]`.
   - Defaults: British male `bm_george`, 64 kbps mono AAC (~25 MB per audio hour), normal speed. Use the captain's stated voice/quality if given.
   - Voices: US `af_heart af_bella af_sky am_michael am_adam...`, UK `bf_emma bf_isabella bm_george bm_lewis bm_daniel`. `--kbps 32` halves the size with slightly less crisp speech.
   - The job runs in tmux session `ab-<slug>` on WSL, so it survives the SSH disconnect. Only one job per slug.
4. **Status:** `epub2m4b.sh status` (all jobs) or `epub2m4b.sh status <slug>` (state + log tail with audiblez's progress/ETA). Report progress in plain words, not raw log lines.
5. **Fetch when done:** `epub2m4b.sh fetch <slug> [dest]` copies `<slug>.m4b` to `~/Downloads` by default.

6. **Read-along EPUB (only if asked):** `epub2m4b.sh overlay "<original epub>" "<book.m4b>" [out.epub]` (default out: next to the m4b, `<name>.overlay.epub`). First time only: `epub2m4b.sh setup-mac` (needs `uv`; builds `.venv` here with mlx-whisper). It needs the *same* epub that was narrated. Transcription ran at ~40x realtime on an M-series Mac (about 12 min for a 10-hour book), plus ~30 s to build; it is resumable (rerun the same command). Open the result in the RSVP Reader app (`~/RSVP Library`) or any Media Overlays reader (Thorium, Apple Books).
   - `start` warns early if the epub can't be wrapped for an overlay (`scripts/overlay/make_overlay.py --check <epub>`), so a bad epub is found before hours of narration.
   - It aborts with "less than half the book's words matched" if the m4b is not this epub's narration.
   - The m4b's audio is embedded as-is (64 kbps AAC), stored uncompressed in the zip so players can stream it by byte range. Output is roughly the m4b's size.
   - Validated with epubcheck 5.4. Source epubs with their own defects (broken NCX, bad anchors, XHTML 1.1 doctypes left in un-narrated pages) keep those defects.

## Notes

- WSL must be running and reachable (`ssh wsl` = your WSL host, set in `~/.ssh/config`). If SSH fails, tell the captain the Windows machine/WSL/SSH server needs to be up; don't retry in a loop.
- GPU pin: the WSL NVIDIA driver (555.97, CUDA 12.5) is too old for PyPI's default torch, so setup pins `torch==2.6.0+cu124`. If the captain updates the Windows NVIDIA driver, the pin can stay.
- WSL's system Python is "externally managed" (plain `pip install` is refused); everything lives in the venv, so never pip-install system-wide.
- A full novel on the GPU should take well under an hour; CPU-only would take hours. If setup reports `cuda: False`, say so before starting.
- Work lives in `~/audiobooks/{in,out}/<slug>/` on WSL, in the Linux filesystem (not `/mnt/c`, which is slow). Raw WAVs and the uncompressed m4b are deleted after compression succeeds; `job.log` stays for debugging.
- The captain wants long jobs visible: after starting, give the tmux attach command (`ssh -t wsl tmux attach -t ab-<slug>`) so they can watch.

"""Transcribe an m4b chapter by chapter into <out_dir>/NNN.json (word timestamps, absolute seconds). Resumable.
Usage (needs mlx-whisper; see epub2m4b.sh setup-mac): transcribe.py book.m4b out_dir"""
import json, subprocess, sys, tempfile
from pathlib import Path

import mlx_whisper

MODEL = "mlx-community/whisper-small-mlx"
src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
chapters = json.loads(subprocess.check_output(
    ["ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(src)]))["chapters"]
if not chapters:  # a chapterless file is transcribed as one piece
    dur = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(src)]))
    chapters = [{"start_time": 0, "end_time": dur}]
for n, ch in enumerate(chapters):
    dest = out / f"{n:03d}.json"
    if dest.exists():
        continue
    start, end = float(ch["start_time"]), float(ch["end_time"])
    with tempfile.TemporaryDirectory() as d:
        wav = Path(d) / "c.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(end - start), "-i", str(src),
                        "-vn", "-ac", "1", "-ar", "16000", str(wav)], check=True)
        r = mlx_whisper.transcribe(str(wav), path_or_hf_repo=MODEL, word_timestamps=True,
                                   condition_on_previous_text=False, language="en")
    words = [(w["word"].strip(), round(start + w["start"], 3), round(start + w["end"], 3))
             for s in r["segments"] for w in s["words"]]
    dest.write_text(json.dumps(words))  # written last so a crash never leaves a partial chapter
    print(f"chapter {n}/{len(chapters) - 1}: {len(words)} words", flush=True)

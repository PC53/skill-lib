#!/usr/bin/env bash
# Runs on the WSL machine. Installed to ~/audiobooks/bin/remote.sh by epub2m4b.sh.
#   remote.sh setup                       one-time: uv + Python 3.12 venv with audiblez (CUDA torch)
#   remote.sh start <slug> <voice> <kbps> <speed>   start conversion of ~/audiobooks/in/<slug>.epub in tmux
#   remote.sh run   <slug> <voice> <kbps> <speed>   (internal) the job body tmux runs
#   remote.sh status [slug]               list jobs, or show one job's state and log tail
set -euo pipefail

ROOT="$HOME/audiobooks"
VENV="$ROOT/.venv"
export PATH="$HOME/.local/bin:/usr/lib/wsl/lib:$PATH"

cmd="${1:-}"; shift || true

case "$cmd" in
  setup)
    mkdir -p "$ROOT/in" "$ROOT/out" "$ROOT/bin"
    command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
    [ -x "$VENV/bin/audiblez" ] || {
      uv venv --python 3.12 "$VENV"
      VIRTUAL_ENV="$VENV" uv pip install audiblez pip
    }
    # The WSL NVIDIA driver (555.x) supports CUDA 12.5 at most; PyPI's default torch is built for
    # a newer CUDA and silently falls back to CPU. Pin the cu124 build.
    "$VENV/bin/python" -c 'import sys, torch; sys.exit(0 if torch.version.cuda == "12.4" else 1)' 2>/dev/null ||
      VIRTUAL_ENV="$VENV" uv pip install "torch==2.6.0+cu124" --index-url https://download.pytorch.org/whl/cu124 \
        --extra-index-url https://pypi.org/simple --index-strategy unsafe-best-match
    # spaCy fetches this with pip at first run; install it up front.
    "$VENV/bin/python" -c 'import en_core_web_sm' 2>/dev/null || "$VENV/bin/python" -m spacy download en_core_web_sm
    "$VENV/bin/python" -c 'import torch; print("cuda:", torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else "")'
    command -v ffmpeg >/dev/null || echo "WARN: ffmpeg missing - run: sudo apt install -y ffmpeg"
    echo SETUP_OK
    ;;

  start)
    slug="$1"; voice="$2"; kbps="$3"; speed="$4"
    [ -f "$ROOT/in/$slug.epub" ] || { echo "no $ROOT/in/$slug.epub" >&2; exit 1; }
    tmux has-session -t "ab-$slug" 2>/dev/null && { echo "job ab-$slug already running" >&2; exit 1; }
    rm -rf "$ROOT/out/$slug"; mkdir -p "$ROOT/out/$slug"
    tmux new-session -d -s "ab-$slug" "bash $ROOT/bin/remote.sh run '$slug' '$voice' '$kbps' '$speed' 2>&1 | tee $ROOT/out/$slug/job.log"
    echo "STARTED ab-$slug"
    ;;

  run)
    slug="$1"; voice="$2"; kbps="$3"; speed="$4"
    out="$ROOT/out/$slug"
    cd "$ROOT/in"
    echo "== narrating $slug (voice=$voice speed=$speed, GPU)"
    "$VENV/bin/audiblez" "$slug.epub" -c -v "$voice" -s "$speed" -o "$out"
    raw="$out/$slug.m4b"
    [ -f "$raw" ] || raw="$(ls -t "$out"/*.m4b | head -1)"
    echo "== compressing $raw to AAC ${kbps}k mono"
    ffmpeg -nostdin -v error -stats -y -i "$raw" -map 0:a:0 -map 0:v? -map_chapters 0 -map_metadata 0 \
      -c:a aac -b:a "${kbps}k" -ac 1 -c:v copy -disposition:v attached_pic "$out/final.m4b"
    rm -f "$raw" "$out"/*.wav
    mv "$out/final.m4b" "$out/$slug.m4b"
    ls -la "$out/$slug.m4b"
    touch "$out/DONE"
    echo "== DONE"
    ;;

  status)
    if [ -z "${1:-}" ]; then
      for d in "$ROOT"/out/*/; do
        [ -d "$d" ] || continue; s="$(basename "$d")"
        if [ -f "$d/DONE" ]; then st=done
        elif tmux has-session -t "ab-$s" 2>/dev/null; then st=running
        else st=stopped; fi
        echo "$s: $st"
      done
    else
      d="$ROOT/out/$1"
      if [ -f "$d/DONE" ]; then echo "state: done"; ls -la "$d/$1.m4b"
      elif tmux has-session -t "ab-$1" 2>/dev/null; then echo "state: running"
      else echo "state: stopped (not running, no DONE marker - check log)"; fi
      tail -c 2000 "$d/job.log" 2>/dev/null | tr '\r' '\n' | grep -v '^\s*$' | tail -6
    fi
    ;;

  *) echo "usage: remote.sh setup|start|run|status" >&2; exit 2 ;;
esac

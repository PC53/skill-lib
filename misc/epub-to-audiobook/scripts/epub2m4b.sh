#!/usr/bin/env bash
# Mac-side driver: send an epub to the WSL box, narrate it with Kokoro on the GPU,
# compress to a chaptered AAC .m4b, and bring it back.
#   epub2m4b.sh setup
#   epub2m4b.sh start <file.epub> [--voice bm_george] [--kbps 64] [--speed 1.0] [--name slug]
#   epub2m4b.sh status [slug]
#   epub2m4b.sh fetch <slug> [dest_dir]        default dest: ~/Downloads
#   epub2m4b.sh setup-mac                      one-time: local Whisper env for `overlay`
#   epub2m4b.sh overlay <book.epub> <book.m4b> [out.epub]   read-along EPUB 3 (word-synced Media Overlays)
# Env: EPUB_HOST (ssh alias, default "wsl")
set -euo pipefail

HOST="${EPUB_HOST:-wsl}"
HERE="$(cd "$(dirname "$0")" && pwd)"
VENV="$HERE/../.venv"   # local (Mac) Python env with mlx-whisper, used by `overlay`
PY="$VENV/bin/python"
SSH=(ssh -o BatchMode=yes -o ConnectTimeout=10 "$HOST")

push_remote() {
  "${SSH[@]}" 'mkdir -p ~/audiobooks/bin ~/audiobooks/in ~/audiobooks/out'
  scp -q "$HERE/remote.sh" "$HOST:audiobooks/bin/remote.sh"
}

slugify() {
  basename "$1" .epub | sed -E 's/\[[^]]*\]//g; s/\([^)]*\)//g; s/\{[^}]*\}//g; s/ - libgen.*//I' \
    | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/-/g; s/^-+|-+$//g' | cut -c1-40 | sed -E 's/-+$//'
}

cmd="${1:-}"; shift || true
case "$cmd" in
  setup)
    push_remote
    "${SSH[@]}" 'bash ~/audiobooks/bin/remote.sh setup'
    ;;

  start)
    epub="${1:?epub path required}"; shift
    voice=bm_george; kbps=64; speed=1.0; name=""
    while [ $# -gt 0 ]; do
      case "$1" in
        --voice) voice="$2"; shift 2 ;;
        --kbps)  kbps="$2";  shift 2 ;;
        --speed) speed="$2"; shift 2 ;;
        --name)  name="$2";  shift 2 ;;
        *) echo "unknown option $1" >&2; exit 2 ;;
      esac
    done
    [ -f "$epub" ] || { echo "not found: $epub" >&2; exit 1; }
    slug="${name:-$(slugify "$epub")}"
    [ -n "$slug" ] || { echo "could not derive a name; pass --name" >&2; exit 1; }
    if [ -x "$PY" ] && ! "$PY" "$HERE/overlay/make_overlay.py" --check "$epub" >/dev/null 2>&1; then
      echo "WARN: this EPUB can't be turned into a read-along file later (run: $PY $HERE/overlay/make_overlay.py --check '$epub')" >&2
    fi
    push_remote
    scp -q "$epub" "$HOST:audiobooks/in/$slug.epub"
    "${SSH[@]}" "bash ~/audiobooks/bin/remote.sh start '$slug' '$voice' '$kbps' '$speed'"
    echo "slug: $slug"
    ;;

  status)
    "${SSH[@]}" "bash ~/audiobooks/bin/remote.sh status ${1:+'$1'}"
    ;;

  fetch)
    slug="${1:?slug required}"; dest="${2:-$HOME/Downloads}"
    "${SSH[@]}" "test -f ~/audiobooks/out/$slug/DONE" || { echo "$slug is not done yet" >&2; exit 1; }
    scp -q "$HOST:audiobooks/out/$slug/$slug.m4b" "$dest/"
    ls -la "$dest/$slug.m4b"
    ;;

  setup-mac)
    command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/" >&2; exit 1; }
    [ -x "$PY" ] || uv venv --python 3.11 "$VENV"   # mlx-whisper has no wheels for the newest Pythons
    VIRTUAL_ENV="$VENV" uv pip install mlx-whisper
    echo SETUP_MAC_OK
    ;;

  overlay)
    # Needs the ORIGINAL epub and the m4b made from it. Transcribes the narration locally (Whisper) to get word
    # times, matches them to the epub's words, and writes an EPUB 3 with Media Overlays that embeds the audio.
    epub="${1:?epub path required}"; m4b="${2:?m4b path required}"; out="${3:-${m4b%.m4b}.overlay.epub}"
    [ -x "$PY" ] || { echo "run: epub2m4b.sh setup-mac" >&2; exit 1; }
    [ -f "$epub" ] && [ -f "$m4b" ] || { echo "epub or m4b not found" >&2; exit 1; }
    "$PY" "$HERE/overlay/make_overlay.py" --check "$epub"
    work="${out%.epub}.work"; mkdir -p "$work"   # kept on failure: rerun the same command to resume transcribing
    "$PY" "$HERE/overlay/transcribe.py" "$m4b" "$work/asr"
    ffmpeg -nostdin -v error -y -i "$m4b" -vn -map 0:a:0 -c copy "$work/narration.m4a"
    "$PY" "$HERE/overlay/make_overlay.py" "$epub" "$work/asr" "$work/narration.m4a" "$out"
    rm -rf "$work"
    ls -la "$out"
    ;;

  *) sed -n '2,11p' "$0"; exit 2 ;;
esac

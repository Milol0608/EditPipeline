#!/usr/bin/env bash
# Sets up EditPipeline on macOS or Linux. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v uv >/dev/null; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi
if ! command -v ffmpeg >/dev/null; then
  if command -v brew >/dev/null; then brew install ffmpeg
  elif command -v apt-get >/dev/null; then sudo apt-get update && sudo apt-get install -y ffmpeg
  else echo "Install FFmpeg by hand, then run this again."; exit 1; fi
fi
uv sync --all-extras
uv run vp doctor

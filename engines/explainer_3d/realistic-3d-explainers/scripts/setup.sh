#!/usr/bin/env bash
# Realistic 3D Explainers - one-time setup on macOS / Linux. Safe to run again.
#   bash ~/.claude/skills/realistic-3d-explainers/scripts/setup.sh
set -e
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
echo "Realistic 3D Explainers setup ($SKILL)"
for t in node npm ffmpeg ffprobe python3; do command -v $t >/dev/null || { echo "MISSING: $t (macOS: brew install node ffmpeg python)"; exit 1; }; done
B=""; for p in "$R3D_BROWSER" "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge" /usr/bin/google-chrome /usr/bin/chromium /usr/bin/chromium-browser; do [ -n "$p" ] && [ -e "$p" ] && B="$p" && break; done
[ -n "$B" ] && echo "browser: $B" || { echo "no Chrome/Edge/Chromium found (set R3D_BROWSER)"; exit 1; }
( cd "$SKILL/engine" && [ -f node_modules/three/build/three.module.js ] || npm install --no-audit --no-fund )
echo "engine packages: ok"
python3 -m pip install --upgrade --quiet edge-tts numpy sherpa-onnx || python3 -m pip install --user --quiet edge-tts numpy sherpa-onnx
python3 -c "import edge_tts, numpy, sherpa_onnx; print('python packages: ok')"
M="$HOME/models"; N="sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"; mkdir -p "$M"
if [ ! -f "$M/$N/encoder.int8.onnx" ]; then
  echo "Downloading the word-timing model (~460 MB)..."
  curl -L -o "$M/$N.tar.bz2" "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$N.tar.bz2"
  tar -xjf "$M/$N.tar.bz2" -C "$M" && rm "$M/$N.tar.bz2"
fi
[ -f "$M/$N/encoder.int8.onnx" ] && echo "word-timing model: ok" || echo "word-timing model missing: voiceovers will be timed by estimate"
echo "Setup done."

#!/usr/bin/env bash
set -euo pipefail

echo "=== MesinVideo VPS Installer (Ubuntu 22.04/24.04) ==="
sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip ffmpeg nodejs npm chromium-browser

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$APP_DIR"

python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt

echo "=== Installing 3D Explainer Node dependencies ==="
cd "$APP_DIR/engines/explainer_3d/realistic-3d-explainers/engine"
npm install --no-audit --no-fund

cd "$APP_DIR"
if [ ! -f .env ]; then
  cp .env.example .env
  echo ">>> PENTING: Edit file $APP_DIR/.env dan isi GEMINI_API_KEY serta APP_PASSWORD Anda!"
fi

echo "=== Selesai! ==="
echo "Untuk menjalankan manual: .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8085"

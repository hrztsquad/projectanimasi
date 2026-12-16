# MesinVideo Studio (`uinsuku.cloud/mesinvideo`)

Aplikasi web pribadi untuk **reduplikasi video dengan AI** sampai menghasilkan file **`.mp4` jadi**, menggabungkan:
- **`claude-video` + `rea-video`** (unduh & bedah video referensi *shot-by-shot* via **Gemini API**)
- **`cinematic-skills`** (arahan kamera & *pacing*)
- **`videohoror_fjrx_kit`** (renderer **2.5D Story / Horor** dengan CPU `libx264` fallback)
- **`realistic-3d-explainers` + `threejs-skills`** (renderer **3D Explainer** berbasis Three.js + FFmpeg + Edge-TTS)
- **Background Job Queue (SQLite + Worker Thread)** agar browser tidak pernah *timeout* saat rendering berjalan.

## Instalasi di VPS Ubuntu (8 GB RAM, 4 Core)

1. Clone atau salin proyek ini ke `/opt/mesinvideo`.
2. Jalankan installer:
   ```bash
   chmod +x deploy/install_vps.sh
   ./deploy/install_vps.sh
   ```
3. Edit `/opt/mesinvideo/.env` dan isi:
   - `GEMINI_API_KEY=...`
   - `APP_PASSWORD=...` (password akses pribadi Anda)
   - `SESSION_SECRET=...` (string acak panjang)
4. Pasang konfigurasi Nginx dari `deploy/nginx-mesinvideo.conf` ke blok `server` domain `uinsuku.cloud`, lalu `sudo nginx -t && sudo systemctl reload nginx`.
5. Aktifkan service systemd:
   ```bash
   sudo cp deploy/mesinvideo.service /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now mesinvideo
   ```
6. Buka `https://uinsuku.cloud/mesinvideo/` di browser!

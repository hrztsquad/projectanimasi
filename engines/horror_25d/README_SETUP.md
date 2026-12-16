# FJRX Niskala — Horror 2.5D Animation Plug & Play Kit

Paket ini berisi seluruh aturan gaya, template renderer 2.5D, mixer audio/SFX horor, contoh timeline, dan aset referensi agar Anda bisa langsung membuat video animasi horor 2.5D dengan gaya yang sama di Antigravity.

---

## 1. Isi Paket

- `videohororfjrx.md` — Style Bible & aturan lengkap visual, audio, pacing, dan QA.
- `requirements.txt` — daftar library Python yang dibutuhkan.
- `template/render_video_25d.py` — engine renderer animasi 2.5D (5-plane parallax, 2× anti-aliasing, karakter, mobil POV/kabin, hantu ink-wash, watermark anti-crop, render GPU `h264_nvenc`).
- `template/audio_mix.py` — generator ambience malam + detak jantung 3 fase + `suara_ketukan_cepat` + kuntilanak sayup-sayup + `eerie_horror_braam` + mixing VO & SFX (`loudnorm` + `alimiter`).
- `template/timeline.py` — contoh struktur `TOTAL_DURATION`, `SUBTITLES`, dan `SCENES`.
- `template/assets/` — 5 SFX horor (`sfx_0.mp3`–`sfx_4.mp3`) dan 2 contoh ilustrasi hantu ink-wash (`ghost_valak_closeup.jpg`, `ghost_side_full.jpg`).

---

## 2. Install Requirements (Windows)

### A. Python 3.10+ & Library Python
1. Pastikan **Python 3.10 atau lebih baru** terpasang (`python --version`).
2. Buka PowerShell di folder hasil ekstrak ZIP ini, lalu jalankan:
   ```powershell
   pip install -r requirements.txt
   ```
   *(Catatan: `openai-whisper` dipakai untuk menyelaraskan timestamp VO baru secara otomatis. Saat pertama kali dijalankan, Whisper akan mengunduh model `small` ~460 MB — butuh koneksi internet sekali saja.)*

### B. FFmpeg (Wajib untuk Audio Mix & Render Video)
Install via `winget` di PowerShell:
```powershell
winget install Gyan.FFmpeg
```
Tutup & buka ulang PowerShell, lalu cek:
```powershell
ffmpeg -version
ffprobe -version
```

### C. Cek GPU Lokal (Encoder Video)
- **NVIDIA (GTX/RTX):** Default di `template/render_video_25d.py` sudah memakai `h264_nvenc` (GPU dedicated).
- **AMD Radeon:** Ganti `h264_nvenc` menjadi `h264_amf`.
- **Intel Arc / iGPU:** Ganti `h264_nvenc` menjadi `h264_qsv`.
- **Tanpa GPU (CPU fallback):** Ganti `h264_nvenc -preset p5 -rc vbr -cq 19 -b:v 0` menjadi `libx264 -preset medium -crf 19`.

---

## 3. Cara Pakai (Plug & Play di Antigravity)

1. Ekstrak seluruh isi ZIP ini ke folder proyek Anda.
2. Masukkan file **VO cerita baru** Anda (misal `vo.mp3`) dan **teks skrip cerita** Anda ke folder kerja Antigravity.
3. Berikan prompt ini ke Antigravity:
   > *"Pelajari `videohororfjrx.md` serta template di folder `template/` (`render_video_25d.py`, `audio_mix.py`, `timeline.py`, dan `assets/`). Buatkan animasi horor 2.5D baru berdasarkan skrip & file `vo.mp3` yang saya berikan dengan gaya visual, audio/SFX, dan aturan QA yang sama. Ganti watermark `FJRX Niskala` menjadi `<Nama Brand Anda>` (opsional). Tampilkan preview stills dulu untuk saya setujui sebelum render penuh di GPU lokal."*

---

## 4. Perintah Uji Cepat (Opsional)

Untuk menguji bahwa Python & FFmpeg sudah siap sebelum mulai proyek baru:
```powershell
python template\render_video_25d.py --preview
```
Jika berhasil, folder `template\stills_25d_v2\` akan berisi contoh preview stills resolusi penuh dan contact sheet.

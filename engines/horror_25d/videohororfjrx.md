# VIDEO HOROR 2.5D — Panduan Produksi Lengkap (`FJRX Niskala`)

Dokumen ini merangkum seluruh aturan visual, anatomi karakter, komposisi horor, desain audio/SFX, sinkronisasi VO, pipeline render GPU lokal, dan kontrol kualitas (QA) yang telah teruji dalam produksi animasi horor 2.5D **`FJRX Niskala`**.

---

## 1. Identitas & Filosofi Visual ("Dark 2.5D Shadow-Lit Diorama")

Perpaduan **teater kelir horor Indonesia** (siluet atmosferik gelap, kabut, sorot cahaya hangat/dingin) dengan **kedalaman 2.5D chiaroscuro** (*Limbo / Inside / Little Nightmares*).

- **Aturan Emas Menjaga Suasana Mencekam (Anti-Kartun Cerah):**
  1. **Wajah Manusia Tersembunyi dalam Bayangan:** Tubuh & kepala manusia memiliki proporsi anatomis realistis, tetapi wajah **tidak diterangi penuh** — hanya diberi *rim light* tipis di tepi dahi, hidung, pipi, bahu, dan lipatan baju agar tetap misterius.
  2. **Kontras Tunggal (Entitas Hantu Putih):** Hantu utama menggunakan warna **putih pucat mayat** dengan gaya ilustrasi *ink-wash* / karikatur gelap agar kontras ekstrem terhadap latar gelap 2.5D.
  3. **Atmosfer Gelap Konsisten:** Vignette radial berat (`corner/center ≈ 0.216`) + gradasi gelap lantai bawah (`y > 80%`) sebagai zona baca subtitle + *film grain* halus (`σ ≈ 3.8`) + *volumetric god rays* miring (`~27°`) + 28 partikel debu melayang.

### 4 Mode Palet Pencahayaan Emosional

| Mode | Fungsi Cerita | Warna Inti (`core`) | Tengah (`mid`) | Tepi (`edge`) | Rim Light |
|---|---|---|---|---|---|
| **A — Warm Kelir Amber** | Narasi hangat, rumah, percakapan desa | `#E8B868` | `#7C5428` | `#0C0703` | `#F5C676` |
| **B — Deep Pitch Night** | Jalan sepi, hutan bambu, suspens gelap | `#443422` | `#19130D` | `#040302` | `#B9A88E` |
| **C — Desaturated Cold Ash** | Ketakutan dingin, sadar bahaya, *staredown* | `#9A968E` | `#484642` | `#0A0A0A` | `#CDD4DA` |
| **D — Warm House / Lamp Climax** | Lampu minyak/teras, pertemuan mendesak | `#F8CA76` | `#945E26` | `#0E0803` | `#FFD482` |

---

## 2. Arsitektur 5-Plane 2.5D Parallax & Kamera

Setiap adegan disusun dalam **5 bidang kedalaman (Z-planes)**:

| Layer | Kedalaman | Kecepatan Parallax | Blur / DoF | Isi Visual |
|---|---|---|---|---|
| **L0 — Sky / Backlit Kelir** | `Z = ∞` | `0.05×` | Halus | Gradien radial Kelir, bulan pucat, kabut langit |
| **L1 — Far Environment** | `Z = 4.0` | `0.20×` | Gaussian `4.5 px` | Siluet pepohonan jauh, rumpun bambu pudar, kabut atmosfer |
| **L2 — Mid-Far Stage & Ground** | `Z = 2.0` | `0.55×` | Gaussian `1.8 px` | Lantai/jalan/kolam berperspektif 2.5D menuju titik hilang, bangunan/pacilingan |
| **L3 — Hero Plane** | `Z = 1.0` | `1.00×` | **Tajam (`0 px`)** | Aktor 2.5D + *cast shadow* di lantai, mobil tua + sorot lampu volumetrik, entitas hantu |
| **L4 — Foreground Bokeh** | `Z = 0.45` | `1.45×` | **Bokeh (`7–10 px`)** | Batang bambu/semak gelap di tepi kiri-kanan lensa (dimatikan pada adegan indoor/POV/close-up) |

### Gerakan Kamera Standar
- `pan_right` / `pan_left`: Zoom `1.06×` + geser horizontal lembut `±48 px` dengan parallax bokeh berlawanan arah.
- `push_in` / `slow_zoom`: Dorong masuk perlahan `1.00× → 1.05–1.07×`.
- `car_bump`: Getaran suspensi jalan berbatu (`sin(11t)` + `sin(23t)`).
- `tilt_up`: Kamera mendongak pelan (`zoom 1.08×`, geser vertikal) sebelum *reveal* hantu.
- `horror_zoom`: Zoom cepat + *micro-shake* awal + denyut tipis seirama detak jantung pada *staredown close-up*.
- `shake_push` / `shake_pan`: Guncangan panik saat tokoh berlari ketakutan.

---

## 3. Aturan Karakter, Kendaraan & Adegan Kunci

### A. Anti-Aliasing 2× Supersampling (Bebas Gerigi)
- Seluruh karakter, tangan POV, mobil, kursi, dan bingkai kabin **wajib dirender pada kanvas masker `2×` supersampling**, lalu diperkecil dengan `cv2.resize(..., interpolation=cv2.INTER_AREA)` + `GaussianBlur(0.45 px)` sebelum diberi *form shading* dan *rim light*.
- Hasilnya: garis siluet halus tanpa gerigi (*zero jaggies*).

### B. Proporsi Anatomi & Kendaraan
- **Manusia:** Tinggi dewasa `7.2–7.5 kepala`, anak usia 8 tahun `~0.68×` skala dewasa (`5.5 kepala`), lengkap dengan detail siluet khas (kerah baju, ransel anak, caping & cangkul warga, sanggul/konde kakak).
- **Mobil vs Manusia:** Skala mobil `~1.55×` baseline sehingga tinggi atap mobil sedikit di bawah orang dewasa berdiri dan lebih tinggi dari anak 8 tahun (proporsional, tidak terlihat lebih kecil dari tokoh).

### C. Variasi Adegan Kendaraan & Kabin
1. **POV Jalanan Sepi dari Dalam Mobil (`car_pov_road`):** Selingi shot samping mobil dengan POV kaca depan (pilar A, spion dalam, dasbor + speedometer 1998 berpendar redup, setir & tangan pengemudi, sorot lampu mobil menerangi jalan berbatu gelap).
2. **Adegan Sakit Perut di Kabin (`car_stomach_pain` / `drive_pain`):**
   - Dibagi 2 beat: interior kabin (`58%` durasi) → POV kaca depan mencari tempat berhenti (`42%` durasi).
   - **Wajib duduk menyetir (bukan berdiri):** Gunakan pose khusus `drive_pain` (pinggul & lutut posisi duduk, satu tangan meraih ke depan memegang setir miring, tangan satunya membengkok menekan perut yang mulas dengan pendar sakit merah-amber lembut).
   - **Akurasi kabin mobil 1998:** Jok & sandaran kepala berada **di belakang punggung** tokoh (bukan di depan), penumpang belakang duduk proporsional, dibingkai atap *headliner*, pilar A/B/C, spion dalam, panel pintu setinggi pinggang, dasbor + *binnacle* speedometer sisi samping, kolom & setir miring sejajar tangan pengemudi, serta pohon gelap bergerak cepat di luar jendela.

### D. Efek Menghilang Misterius
- Saat tokoh berjalan menjauh masuk ke semak gelap, terapkan **fade-out opasitas bertahap** (`max(0.0, 1.0 - (p - 0.28) / 0.64) ** 1.4`) sambil skala mengecil dan tertutup lapisan semak *foreground* ber-blur, diiringi *shadow-whoosh* + SFX misterius.

### E. Aturan Entitas Hantu & Klimaks Horor
1. **1st-Person POV Sebelum Reveal:** Rambut hitam jatuh mendadak di depan wajah (`drop_frac`) → tangan POV masuk dari kanan-bawah menarik-narik rambut → kamera mendongak pelan ke atas.
2. **Close-Up Reveal Hantu (`ghost_white_reveal`):** Wajah pucat menyeramkan bergaya *Valak-inspired* dengan rambut tergerai terbalik dan **latar hutan bambu gelap berkabut** (bukan ruangan polos).
3. **Full-Body Menggantung Samping (`ghost_upside_down_full`):**
   - Korban tetap jongkok menengadah ke atas; hantu menggantung tegak lurus dari dahan bambu atas dengan **seluruh tubuh menghadap ke arah korban** (profil samping penuh: hanya satu kaki samping terlihat menempel di bambu, badan & lengan menggantung proporsional, wajah terbalik berhadapan sangat dekat dengan korban).
4. **Staredown Close-Up (`ghost_staredown_closeup`):**
   - **Dilarang mencampur gaya setengah karikatur + setengah poligon 2D polos.** Seluruh tubuh atas/kain compang-camping, leher lurus, dan wajah harus **100% ilustrasi karikatur ink-wash utuh**.
   - **Orientasi mayat menggantung lepas:** Leher lurus menggantung dari tepi atas frame (tidak membungkuk), wajah diputar **counter-clockwise (`+75°`)** hingga mata hantu menatap lurus ke bawah-kiri bertemu langsung dengan mata korban yang mendongak di kiri-bawah.
   - **Rambut:** Seluruh untaian rambut hitam bergaya ink-wash jatuh lurus ke bawah (tidak ada yang mengarah ke atas atau menutupi mata).

---

## 4. Tipografi, Subtitle & Branding Anti-Crop

- **Judul Atas:** `Georgia 18 pt`, *letter-spacing* lebar, emas pudar di bagian atas tengah.
- **Subtitle:** `Calibri Bold 27 pt` (fallback `Arial Bold`), warna **putih bersih** untuk narasi dan **emas hangat `#E2B466`** + label nama pembicara (`Georgia 14 pt`) untuk dialog, dengan *outline/shadow* gelap agar selalu kontras.
- **Branding Watermark (`FJRX Niskala`):**
  - Format: ikon kecil + **`FJRX`** (bold) + *`Niskala`* (Georgia Italic).
  - **Penempatan Anti-Crop (Inner-Safe):** Tidak ditempel di sudut ekstrem yang mudah dipotong, melainkan berpindah halus per scene di 3 titik aman dalam: Kiri-Atas Dalam (`x ≈ 7%, y ≈ 10%`), Kanan-Atas Dalam (`x ≈ 81%, y ≈ 10%`), dan Kiri-Tengah/Kanan-Bawah aman di atas subtitle.
  - Opasitas `36%–42%` (`alpha 95–108`) dengan *drop shadow* tipis; tetap tampil bersih di layar penutup **`Tamat`**.

---

## 5. Desain Audio, SFX & Mastering (`audio_mix.py`)

### Lapisan Audio Wajib
1. **Voice Over (VO):** High-pass filter `75 Hz`, stereo, gain `1.08×`, di-pad tepat sepanjang `TOTAL_DURATION` (durasi VO + `~6.2s` kartu `Tamat`).
2. **Dark Night Ambience Bed (`sfx_bed.wav`, `44.1 kHz`):**
   - Sub-bass drone (`52 Hz + 77.7 Hz + 104.2 Hz`) dengan amplop intensitas naik di adegan malam & klimaks.
   - Angin malam & gesekan bambu (bandpass `220–950 Hz` dengan modulasi hembusan).
   - Jangkrik malam tropis (`4.18 kHz`, dimatikan pada adegan dalam rumah & `Tamat`).
   - Deru mesin mobil tua 1998 (`< 140 Hz` + `64 Hz`) pada adegan berkendara.
3. **Cue SFX Wajib & Aturan Sinkronisasi Frame:**
   - **Menghilang ke semak:** *Shadow-whoosh* (`140–520 Hz` + sub `48 Hz`) + `sfx_0.mp3`.
   - **Tokoh berlari panik ke mobil:** SFX impact (`sfx_1.mp3`) dan **`suara_ketukan_cepat`** (noise bandpass `180–1400 Hz`, burst `0.08s`, interval `0.24s`, gain `0.12`) **harus mulai tepat pada frame pertama adegan lari** dan diperpanjang penuh sampai tokoh tiba di mobil, ditemani suara kuntilanak sayup-sayup samar.
   - **Rambut muncul mendadak:** Impact `sfx_1.mp3` + low sub-thud **harus menghantam tepat di frame pertama rambut muncul** (bukan menunggu kalimat selesai), langsung disambung detak jantung fase 1 (`interval 0.95s → 0.78s`).
   - **Menarik-narik rambut → Reveal:** `suara_ketukan_cepat` aktif menerus hingga akhir pelarian + detak jantung fase 2 makin cepat (`0.62s → 0.27s`) + riser (`sfx_0.mp3`) → *Main Jumpscare Sting* (`sfx_2.mp3`) + sub-swell `42 Hz` tepat saat *reveal*.
   - **Staredown Close-Up:** **`add_eerie_horror_braam`** (sub-bass + klaster *low brass* disonan minor-2nd `46.2 Hz` dengan *pitch-bend* turun `-4%`, saturasi lembut, *metallic breath*, dan reverb 3-tap) + layer `sfx_2.mp3` + detak jantung cepat (`0.32s`) + `suara_ketukan_cepat`.
   - **Melarikan diri & Ending:** Suara kuntilanak sayup-sayup berekor gema hutan (`450–3200 Hz`, tremolo `5.6 Hz`, 3-tap echo) + `sfx_4.mp3`, ditutup dengung gamelan/gong rendah (`110/165.5/221.3 Hz`) pada kartu `Tamat`.

### Standar Mastering & Anti-Clipping
- Campur seluruh track dengan `amix=inputs=N:duration=first:dropout_transition=2:normalize=0`.
- Normalisasi + proteksi puncak wajib:
  `loudnorm=I=-14.0:LRA=6.0:TP=-2.0,alimiter=limit=0.81:attack=2:release=50:level=disabled`
  *(parameter `level=disabled` wajib agar limiter tidak menaikkan gain otomatis)*.
- Target verifikasi `ebur128`: Integrated **`-14` s.d. `-15.5 LUFS`**, LRA **`4–6 LU`**, True Peak **`<= -1.2 dBFS`**.

---

## 6. Sinkronisasi VO Baru & Pipeline Render GPU Lokal

### A. Aturan Ganti VO Tanpa Mengubah Visual
1. Transkripsikan VO baru dengan **Whisper (`word_timestamps=True`)** untuk mendapatkan waktu kata per kata hingga presisi `0.1 detik`.
2. Perbarui `TOTAL_DURATION`, seluruh `SUBTITLES`, dan batas `SCENES` di `timeline.py` — karena `render_frame_25d(t)` membaca durasi & progres scene (`lt`, `p`) secara dinamis dari `timeline.py`, seluruh animasi otomatis menyesuaikan tanpa mengubah desain scene.
3. Pindahkan seluruh timestamp cue di `audio_mix.py` mengikuti batas scene baru (pastikan SFX aksi fisik seperti lari & rambut jatuh mengunci pada `scene_start`, bukan tengah kalimat), lalu jalankan ulang `audio_mix.py`.

### B. Render GPU Lokal Non-Onboard (`NVIDIA RTX 3050`)
- **Format Output:** `1280×720` (atau `1920×1080`), `30 fps`, `yuv420p`, `AAC 192 kbps / 44.1 kHz`, `-movflags +faststart`.
- **Encoder Wajib:** `h264_nvenc -preset p5 -rc vbr -cq 19 -b:v 0 -pix_fmt yuv420p` (GPU dedicated lokal, bukan CPU `libx264` dan bukan iGPU onboard).
- **Percepatan Render Paralel (`--segment`):**
  - Pecah durasi total menjadi 4 segmen batas frame integer (`kelipatan 0.5 detik` di `30 fps`) dan jalankan paralel via `render_video_25d.py --segment START END seg_i.mp4`.
  - Gabungkan tanpa re-encode video (*lossless concat*):
    `ffmpeg -y -f concat -safe 0 -i seg_list.txt -i mixed_audio.m4a -map 0:v:0 -map 1:a:0 -c:v copy -c:a copy -movflags +faststart -shortest output.mp4`
- **Perbaikan Parsial (Fast Splice & Remux):**
  - Jika hanya memperbaiki audio/SFX: cukup jalankan `audio_mix.py` lalu remux `-c:v copy -c:a copy` (< 15 detik).
  - Jika hanya memperbaiki sebagian scene: render `--segment` pada rentang scene tersebut saja lalu sambung frame-akurat dengan `trim=start_frame:end_frame` + `concat`.

---

## 7. Checklist Approval & Verifikasi QA Wajib

1. **Preview Stills Sebelum Render Penuh:** Jalankan `render_video_25d.py --preview` dan periksa gambar still adegan penting (POV mobil, kabin duduk, fade semak, reveal bambu, full-body samping, staredown close-up) sebelum render penuh.
2. **Verifikasi Metadata (`ffprobe`):** Pastikan resolusi, `30/1 fps`, `nb_frames == TOTAL_DURATION * 30`, serta durasi stream video dan audio identik (`selisih <= 0.1s`).
3. **Verifikasi Audio (`ebur128` + RMS):** Pastikan True Peak `<= -1.2 dBFS`, loudness sekitar `-14` s.d. `-15.5 LUFS`, dan lonjakan RMS SFX jatuh tepat pada frame aksi.
4. **Ekstraksi QA Frame dari MP4 Final:** Ambil minimal 4–6 frame langsung dari MP4 hasil akhir (awal, adegan revisi, reveal hantu, staredown, `Tamat`) untuk memastikan tidak ada regresi visual, subtitle terpotong, atau pergeseran watermark, lalu bersihkan seluruh file segmen sementara.

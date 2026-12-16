from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Optional

import httpx

from app.config import BASE_DIR, settings

CLAUDE_VIDEO_DIR = BASE_DIR / "engines" / "claude_video"
if str(CLAUDE_VIDEO_DIR) not in sys.path:
    sys.path.insert(0, str(CLAUDE_VIDEO_DIR))

import download as cv_download  # type: ignore  # noqa: E402
import gemini as cv_gemini  # type: ignore  # noqa: E402


ANALYSIS_PROMPT = """Anda adalah sutradara film dan analis video profesional (menggabungkan metode rea-video shot-by-shot breakdown dan cinematic-skills).
Tonton video ini secara menyeluruh dan kembalikan HANYA JSON valid (tanpa markdown fence) dengan struktur:
{
  "title_guess": "judul singkat video referensi",
  "language": "bahasa utama video",
  "duration_estimate_sec": 60,
  "hook_strategy": "penjelasan 1-2 kalimat bagaimana 3-5 detik pertama menarik perhatian",
  "pacing": "slow | medium | fast",
  "visual_style": "deskripsi gaya visual, pencahayaan, dan tone warna",
  "audio_mood": "deskripsi musik/SFX/gaya narasi",
  "shots": [
    {
      "time_range": "00:00 - 00:05",
      "camera_move": "push_in | pan_right | pan_left | slow_zoom | static | handheld",
      "lighting": "dark_night | warm_amber | cold_ash | bright_clean",
      "visual_summary": "apa yang terlihat di layar",
      "spoken_summary": "inti ucapan/narasi di bagian ini"
    }
  ],
  "remake_blueprint": "ringkasan struktur cerita agar bisa direduplikasi dengan topik baru"
}"""


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if m:
            return json.loads(m.group(0))
        return {"raw_analysis": text, "shots": [], "remake_blueprint": text}


def probe_media_info(source_url: Optional[str], source_file: Optional[str]) -> dict[str, Any]:
    """Get exact duration and title using yt-dlp (URL) or ffprobe (local file)."""
    if source_url:
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "yt_dlp", "--dump-single-json", "--no-playlist", "--skip-download", source_url],
                capture_output=True,
                text=True,
                timeout=35,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                meta = json.loads(proc.stdout)
                return {
                    "title": meta.get("title") or "Video Referensi",
                    "duration_sec": int(meta.get("duration") or 60),
                    "description": (meta.get("description") or "")[:600],
                    "probe_ok": True,
                }
        except Exception:
            pass
        # Fallback: ask Gemini directly for YouTube URL duration/title if yt-dlp couldn't fetch metadata
        if cv_gemini.is_youtube(source_url) and settings.gemini_api_key:
            try:
                res = cv_gemini.ask(
                    {"uri": source_url},
                    'Kembalikan HANYA JSON valid: {"title": "judul video", "duration_sec": 120, "description": "ringkasan 1 kalimat"}',
                    model=settings.watch_gemini_model,
                    key=settings.gemini_api_key,
                    timeout=45,
                )
                gmeta = _extract_json(res["text"])
                if int(gmeta.get("duration_sec") or 0) > 0:
                    return {
                        "title": gmeta.get("title") or "Video YouTube",
                        "duration_sec": int(gmeta["duration_sec"]),
                        "description": str(gmeta.get("description") or "")[:600],
                        "probe_ok": True,
                    }
            except Exception:
                pass
    if source_file and Path(source_file).exists():
        try:
            proc = subprocess.run(
                [
                    "ffprobe", "-v", "error",
                    "-show_entries", "format=duration",
                    "-of", "default=noprint_wrappers=1:nokey=1",
                    source_file,
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return {
                    "title": Path(source_file).stem,
                    "duration_sec": int(float(proc.stdout.strip())),
                    "description": "",
                    "probe_ok": True,
                }
        except Exception:
            pass
    return {"title": "Video Referensi (Metadata tidak terbaca)", "duration_sec": 60, "description": "", "probe_ok": False}


def format_duration_id(seconds: int) -> str:
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    parts = []
    if h:
        parts.append(f"{h} jam")
    if m:
        parts.append(f"{m} menit")
    if s or not parts:
        parts.append(f"{s} detik")
    return " ".join(parts)


def estimate_render_times(duration_sec: int) -> dict[str, str]:
    """Estimate render durations on 4-core CPU VPS."""
    d = max(15, min(3600, duration_sec))
    return {
        "ai_storyboard": format_duration_id(max(15, int(d * 0.25))),
        "25d_story": format_duration_id(max(20, int(d * 0.35))),
        "3d_draft": format_duration_id(max(30, int(d * 0.65))),
        "3d_final": format_duration_id(max(60, int(d * 3.5))),
    }


def pre_analyze_video(
    *,
    source_url: Optional[str],
    source_file: Optional[str],
    topic_prompt: str,
    styles: list[dict[str, Any]],
) -> dict[str, Any]:
    """Quickly inspect video duration, recommend best Style + Engine, and estimate render time."""
    info = probe_media_info(source_url, source_file)
    dur = min(3600, max(15, int(info["duration_sec"])))
    episodes = max(1, math.ceil(dur / 180)) if dur > 180 else 1
    estimates = estimate_render_times(dur)

    style_summary = [
        {"id": s["id"], "name": s["name"], "render_mode": s["render_mode"], "description": s["description"]}
        for s in styles
    ]

    recommended_style_id = styles[0]["id"] if styles else "ai_storyboard_cepat"
    reason = "Dipilih untuk kecepatan render tinggi dengan visual berganti tiap adegan."
    detected_theme = info["title"]

    if settings.gemini_api_key:
        prompt = f"""Analisis metadata video ini dan rekomendasikan 1 style paling cocok dari daftar.
Judul video: {info['title']}
Durasi: {dur} detik ({format_duration_id(dur)})
Deskripsi singkat: {info['description']}
Catatan pengguna: {topic_prompt}

Daftar Style tersedia:
{json.dumps(style_summary, ensure_ascii=False)}

Kembalikan HANYA JSON valid:
{{
  "recommended_style_id": "id_style_dari_daftar",
  "detected_theme": "ringkasan 1 kalimat tema/gaya video ini",
  "reason": "alasan 1-2 kalimat mengapa style ini paling cocok"
}}"""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.watch_gemini_model}:generateContent"
        try:
            with httpx.Client(timeout=30.0) as client:
                r = client.post(
                    url,
                    headers={"x-goog-api-key": settings.gemini_api_key},
                    json={"contents": [{"parts": [{"text": prompt}]}]},
                )
                if r.status_code == 200:
                    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    parsed = _extract_json(txt)
                    cand = parsed.get("recommended_style_id")
                    if any(s["id"] == cand for s in styles):
                        recommended_style_id = cand
                    reason = parsed.get("reason") or reason
                    detected_theme = parsed.get("detected_theme") or detected_theme
        except Exception:
            pass

    return {
        "title": info["title"],
        "duration_sec": dur,
        "duration_label": format_duration_id(dur),
        "episodes_count": episodes,
        "episode_note": (
            f"Video > 3 menit otomatis dibagi menjadi {episodes} episode (maks 3 menit/episode) dengan kalimat penyambung antar episode."
            if episodes > 1
            else "Durasi <= 3 menit, diproses sebagai 1 episode utuh."
        ),
        "estimates": estimates,
        "recommended_style_id": recommended_style_id,
        "detected_theme": detected_theme,
        "reason": reason,
    }


def analyze_reference_video(
    *,
    source_url: Optional[str],
    source_file: Optional[str],
    topic_prompt: str,
    log_fn=None,
) -> dict[str, Any]:
    """Analyze a reference video using claude-video's Gemini engine."""
    info = probe_media_info(source_url, source_file)
    exact_dur = min(3600, max(15, int(info["duration_sec"])))

    if not source_url and not source_file:
        if log_fn:
            log_fn("Tidak ada video referensi; membuat blueprint langsung dari topik.")
        return {
            "title_guess": topic_prompt[:60],
            "language": "id",
            "duration_estimate_sec": 60,
            "hook_strategy": "Mulai dengan pertanyaan atau pernyataan tajam di 3 detik pertama.",
            "pacing": "medium",
            "visual_style": "Sinematik kontras tinggi",
            "audio_mood": "Atmosferik dengan narasi jelas",
            "shots": [],
            "remake_blueprint": f"Buat video orisinal tentang: {topic_prompt}",
        }

    key = settings.gemini_api_key
    if not key:
        raise RuntimeError("GEMINI_API_KEY belum diatur di file .env")

    uploaded = None
    work_dir = None
    try:
        if source_url and cv_gemini.is_youtube(source_url):
            if log_fn:
                log_fn(f"Mengirim URL YouTube (durasi asli {format_duration_id(exact_dur)}) ke Gemini ({settings.watch_gemini_model})...")
            video_ref = {"uri": source_url}
        else:
            work_dir = Path(tempfile.mkdtemp(prefix="mv-dl-"))
            if source_url:
                if log_fn:
                    log_fn("Mengunduh video referensi menggunakan yt-dlp...")
                media = cv_download.download(source_url, work_dir / "download")
                local_path = Path(media["video_path"])
            else:
                local_path = Path(source_file)  # type: ignore[arg-type]
                if not local_path.exists():
                    raise RuntimeError(f"File video tidak ditemukan: {local_path}")

            if log_fn:
                log_fn("Mengunggah video ke Gemini Files API...")
            uploaded = cv_gemini.upload_file(local_path, key)
            video_ref = {"uri": uploaded["uri"], "mime_type": uploaded["mime_type"]}

        if log_fn:
            log_fn("Membedah struktur shot, hook, dan narasi video dengan Gemini...")
        models = [settings.watch_gemini_model, "gemini-3.7-flash", "gemini-3.5-flash-lite"]
        waits = [4, 8, 15]
        res = None
        last_exc: Exception | None = None
        for attempt in range(4):
            mdl = models[min(attempt, len(models) - 1)]
            try:
                res = cv_gemini.ask(
                    video_ref,
                    f"{ANALYSIS_PROMPT}\n\nKonteks reduplikasi pengguna: {topic_prompt}",
                    model=mdl,
                    key=key,
                    timeout=600,
                )
                break
            except (Exception, SystemExit) as exc:
                last_exc = exc
                if attempt < 3:
                    if log_fn:
                        log_fn(f"Gemini ({mdl}) sibuk ({exc}), mencoba ulang dalam {waits[attempt]}s...")
                    time.sleep(waits[attempt])
                    continue
                raise RuntimeError(f"Analisis Gemini gagal setelah 4x percobaan: {last_exc}")
        parsed = _extract_json(res["text"])
        parsed["duration_estimate_sec"] = exact_dur
        return parsed
    finally:
        if uploaded:
            try:
                cv_gemini.delete_file(uploaded["name"], key)
            except Exception:
                pass
        if work_dir:
            shutil.rmtree(work_dir, ignore_errors=True)

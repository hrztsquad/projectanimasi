from __future__ import annotations

import json
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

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


def analyze_reference_video(
    *,
    source_url: Optional[str],
    source_file: Optional[str],
    topic_prompt: str,
    log_fn=None,
) -> dict[str, Any]:
    """Analyze a reference video using claude-video's Gemini engine."""
    if not source_url and not source_file:
        if log_fn:
            log_fn("Tidak ada video referensi; membuat blueprint langsung dari topik.")
        return {
            "title_guess": topic_prompt[:60],
            "language": "id",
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
                log_fn(f"Mengirim URL YouTube langsung ke Gemini ({settings.watch_gemini_model})...")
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
        res = cv_gemini.ask(
            video_ref,
            f"{ANALYSIS_PROMPT}\n\nKonteks reduplikasi pengguna: {topic_prompt}",
            model=settings.watch_gemini_model,
            key=key,
            timeout=600,
        )
        return _extract_json(res["text"])
    finally:
        if uploaded:
            try:
                cv_gemini.delete_file(uploaded["name"], key)
            except Exception:
                pass
        if work_dir:
            shutil.rmtree(work_dir, ignore_errors=True)

from __future__ import annotations

import asyncio
import json
import re
import subprocess
from pathlib import Path
from typing import Any

import edge_tts
import httpx

from app.config import settings

# Scene IDs supported natively by horror_25d/template/render_video_25d.py
HORROR_25D_SCENES = [
    "banjar_road_1998",
    "aji_fajar_intro",
    "wedding_house_bandung",
    "school_pickup_car",
    "car_driving_dark",
    "car_pov_road",
    "car_stomach_pain",
    "pacilingan_explain",
    "meet_warga_sawah",
    "hidden_path_bushes",
    "aji_tells_fajar",
    "aji_walks_into_dark",
    "waiting_in_car_night",
    "aji_runs_back_pale",
    "car_leaves_banjar",
    "sister_house_talk",
    "pacilingan_squat_hair",
    "look_up_valak_climax",
    "run_away_night",
    "ending_reflection",
]


def _call_gemini_text(prompt: str) -> str:
    key = settings.gemini_api_key
    if not key:
        raise RuntimeError("GEMINI_API_KEY belum diatur di file .env")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.watch_gemini_model}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.7},
    }
    with httpx.Client(timeout=180.0) as client:
        resp = client.post(url, headers={"x-goog-api-key": key}, json=payload)
        resp.raise_for_status()
        data = resp.json()
    parts = data["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts)


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
    return json.loads(m.group(0) if m else cleaned)


def generate_25d_plan(
    *,
    analysis: dict[str, Any],
    topic_prompt: str,
    target_seconds: int,
) -> dict[str, Any]:
    """Generate narration lines + scene directions for the 2.5D story renderer."""
    approx_words = max(30, int(target_seconds * 2.3))
    prompt = f"""Anda adalah penulis skrip & sutradara animasi 2.5D (menggunakan teknik cinematic-skills).
Berdasarkan hasil bedah video referensi ini:
{json.dumps(analysis, ensure_ascii=False)[:3500]}

Buatlah skrip REDUPLIKASI BARU dengan instruksi pengguna:
"{topic_prompt}"

Target durasi: sekitar {target_seconds} detik (sekitar {approx_words} kata total, kalimat pendek & dramatis untuk subtitle maksimal 2 baris).
Pilih `scene_id` HANYA dari daftar berikut yang paling sesuai suasana:
{json.dumps(HORROR_25D_SCENES)}

Pilihan `lighting`: "A" (hangat/desa), "B" (malam gelap/tegang), "C" (dingin/mencekam), "D" (klimaks).
Pilihan `camera`: "pan_right", "pan_left", "push_in", "slow_zoom", "car_bump".

Kembalikan HANYA JSON valid:
{{
  "title": "JUDUL SINGKAT",
  "segments": [
    {{
      "text": "Kalimat narasi singkat\\nmaksimal dua baris.",
      "scene_id": "banjar_road_1998",
      "lighting": "B",
      "camera": "push_in"
    }}
  ]
}}"""
    raw = _call_gemini_text(prompt)
    plan = _extract_json(raw)
    if not plan.get("segments"):
        raise RuntimeError("Gemini tidak menghasilkan segmen skrip yang valid.")
    return plan


def generate_3d_explainer_plan(
    *,
    analysis: dict[str, Any],
    topic_prompt: str,
    target_seconds: int,
) -> dict[str, Any]:
    """Generate script lines + a self-contained Three.js shot.html for realistic-3d-explainers."""
    approx_words = max(25, int(target_seconds * 2.5))
    prompt = f"""Anda adalah penulis skrip & 3D Technical Artist (Three.js + realistic-3d-explainers + cinematic-skills).
Berdasarkan hasil bedah video referensi:
{json.dumps(analysis, ensure_ascii=False)[:3000]}

Buatlah skrip explainer BARU untuk topik:
"{topic_prompt}"

Target durasi: {target_seconds} detik (~{approx_words} kata, 1 kalimat pendek per baris).
Kembalikan HANYA JSON valid:
{{
  "title": "Judul Singkat",
  "lines": [
    "Baris narasi 1 yang singkat dan kuat.",
    "Baris narasi 2 menjelaskan mekanismenya."
  ],
  "accent_color": "#38bdf8",
  "bg_color": "#0b1120",
  "theme_objects": "penjelasan singkat objek 3D yang relevan"
}}"""
    raw = _call_gemini_text(prompt)
    plan = _extract_json(raw)
    if not plan.get("lines"):
        raise RuntimeError("Gemini tidak menghasilkan baris skrip 3D explainer.")
    return plan


async def _tts_async(text: str, voice: str, out_mp3: Path) -> list[dict[str, Any]]:
    communicate = edge_tts.Communicate(text, voice, rate="+0%", boundary="WordBoundary")
    audio_bytes = bytearray()
    words: list[dict[str, Any]] = []
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio_bytes.extend(chunk["data"])
        elif chunk["type"] == "WordBoundary":
            t0 = chunk["offset"] / 1e7
            dur = chunk["duration"] / 1e7
            words.append({"w": chunk["text"], "t0": round(t0, 3), "t1": round(t0 + dur, 3)})
    out_mp3.write_bytes(bytes(audio_bytes))
    return words


def synthesize_voiceover(text: str, voice: str, out_mp3: Path) -> tuple[float, list[dict[str, Any]]]:
    """Generate MP3 voiceover with Edge TTS and return (duration_sec, word_timings)."""
    raw_mp3 = out_mp3.with_suffix(".raw.mp3")
    words = asyncio.run(_tts_async(text, voice, raw_mp3))
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(raw_mp3),
            "-ac", "1", "-ar", "44100",
            "-c:a", "libmp3lame", "-b:a", "192k",
            str(out_mp3),
        ],
        check=True,
    )
    raw_mp3.unlink(missing_ok=True)
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(out_mp3),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    duration = float(probe.stdout.strip())
    return duration, words

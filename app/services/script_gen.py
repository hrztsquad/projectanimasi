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
        "generationConfig": {"temperature": 0.75},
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


def resolve_target_seconds(target_seconds: int, analysis: dict[str, Any]) -> int:
    if target_seconds <= 0:
        est = int(analysis.get("duration_estimate_sec") or 60)
        return max(20, min(900, est))
    return max(15, min(900, target_seconds))


def generate_25d_plan(
    *,
    analysis: dict[str, Any],
    topic_prompt: str,
    target_seconds: int,
    style: dict[str, Any],
    camera_style: str = "auto",
) -> dict[str, Any]:
    """Generate narration lines + scene directions using active Style & cinematic-skills."""
    secs = resolve_target_seconds(target_seconds, analysis)
    approx_words = max(30, int(secs * 2.3))
    cam_hint = (
        f"Utamakan gerakan kamera '{camera_style}'."
        if camera_style != "auto"
        else "Variasikan gerakan kamera: pan_right, pan_left, push_in, slow_zoom, car_bump."
    )
    light_default = style.get("lighting_default", "B")

    prompt = f"""Anda adalah penulis skrip & sutradara animasi 2.5D (cinematic-skills + style '{style['name']}').
Aturan Style Khusus:
{style['system_prompt']}

Berdasarkan hasil bedah video referensi ini:
{json.dumps(analysis, ensure_ascii=False)[:4000]}

Buatlah skrip REDUPLIKASI BARU sesuai instruksi pengguna:
"{topic_prompt}"

Target durasi: sekitar {secs} detik (sekitar {approx_words} kata total, kalimat pendek & dramatis untuk subtitle maksimal 2 baris).
{cam_hint}
Default lighting style ini: "{light_default}" (A=hangat, B=malam gelap, C=dingin mencekam, D=klimaks).
Pilih `scene_id` HANYA dari daftar berikut:
{json.dumps(HORROR_25D_SCENES)}

Kembalikan HANYA JSON valid:
{{
  "title": "JUDUL SINGKAT",
  "segments": [
    {{
      "text": "Kalimat narasi singkat\\nmaksimal dua baris.",
      "scene_id": "banjar_road_1998",
      "lighting": "{light_default}",
      "camera": "{style.get('camera_default', 'push_in')}"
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
    style: dict[str, Any],
) -> dict[str, Any]:
    """Generate script lines + custom Three.js scene code tailored to the reference video."""
    secs = resolve_target_seconds(target_seconds, analysis)
    approx_words = max(25, int(secs * 2.4))
    prompt = f"""Anda adalah penulis skrip & 3D Technical Artist (Three.js r170 + realistic-3d-explainers).
Aturan Style:
{style['system_prompt']}

Hasil bedah video referensi:
{json.dumps(analysis, ensure_ascii=False)[:3500]}

Buatlah skrip explainer BARU + kode Three.js 3D yang menggambarkan karakter/objek dari video referensi sesuai instruksi:
"{topic_prompt}"

Target durasi: {secs} detik (~{approx_words} kata, 1 kalimat pendek per baris).
Untuk `threejs_setup_code`, tulis kode JavaScript body yang menerima variabel `(THREE, heroGroup)` dan menambahkan Mesh/Group 3D (gunakan geometri standar Three.js seperti BoxGeometry, SphereGeometry, CylinderGeometry, ConeGeometry, TorusGeometry, MeshStandardMaterial) ke `heroGroup`, serta mengembalikan fungsi `return (t, p) => {{ ... }};` untuk animasi tiap frame (t=detik, p=0..1). JANGAN gunakan import atau fetch eksternal.

Kembalikan HANYA JSON valid:
{{
  "title": "Judul Singkat",
  "lines": [
    "Baris narasi 1 yang singkat dan kuat.",
    "Baris narasi 2 menjelaskan mekanismenya."
  ],
  "accent_color": "{style.get('accent_color', '#38bdf8')}",
  "bg_color": "{style.get('bg_color', '#0b1120')}",
  "threejs_setup_code": "const body = new THREE.Mesh(new THREE.BoxGeometry(1.5, 2, 1), new THREE.MeshStandardMaterial({{color: 0x38bdf8, roughness: 0.3}})); heroGroup.add(body); return (t, p) => {{ heroGroup.rotation.y = t * 0.6; }};"
}}"""
    raw = _call_gemini_text(prompt)
    plan = _extract_json(raw)
    if not plan.get("lines"):
        raise RuntimeError("Gemini tidak menghasilkan baris skrip 3D explainer.")
    return plan


async def _tts_async(text: str, voice: str, rate: str, out_mp3: Path) -> list[dict[str, Any]]:
    communicate = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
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


def synthesize_voiceover(
    text: str, voice: str, out_mp3: Path, rate: str = "+0%"
) -> tuple[float, list[dict[str, Any]]]:
    """Generate MP3 voiceover with Edge TTS and return (duration_sec, word_timings)."""
    raw_mp3 = out_mp3.with_suffix(".raw.mp3")
    words = asyncio.run(_tts_async(text, voice, rate, raw_mp3))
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

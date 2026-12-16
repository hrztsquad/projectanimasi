from __future__ import annotations

import asyncio
import base64
import json
import math
import re
import subprocess
import tempfile
import time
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
    models = [settings.watch_gemini_model, "gemini-3.7-flash", "gemini-3.5-flash-lite"]
    waits = [3, 7, 15]
    last_err: Exception | None = None
    for attempt in range(4):
        model = models[min(attempt, len(models) - 1)]
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.75},
        }
        try:
            with httpx.Client(timeout=180.0) as client:
                resp = client.post(url, headers={"x-goog-api-key": key}, json=payload)
                if resp.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                    time.sleep(waits[attempt])
                    continue
                resp.raise_for_status()
                data = resp.json()
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts)
        except Exception as exc:
            last_err = exc
            if attempt < 3:
                time.sleep(waits[attempt])
                continue
            raise
    raise RuntimeError(f"Gemini API gagal setelah retry: {last_err}")


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
    return json.loads(m.group(0) if m else cleaned)


def resolve_target_seconds(target_seconds: int, analysis: dict[str, Any]) -> int:
    if target_seconds <= 0:
        est = int(analysis.get("duration_estimate_sec") or 60)
        return max(20, min(3600, est))
    return max(15, min(3600, target_seconds))


def compute_episode_durations(total_secs: int) -> list[int]:
    """Split videos > 3 minutes (180s) into balanced <= 3-minute episodes (max 60 min)."""
    total_secs = max(15, min(3600, total_secs))
    if total_secs <= 180:
        return [total_secs]
    n_eps = math.ceil(total_secs / 180)
    base = total_secs // n_eps
    rem = total_secs % n_eps
    return [base + (1 if i < rem else 0) for i in range(n_eps)]


def _generate_chunked_narration_lines(
    *,
    analysis: dict[str, Any],
    topic_prompt: str,
    episode_idx: int,
    total_episodes: int,
    episode_seconds: int,
    style: dict[str, Any],
    prev_ending: str = "",
) -> list[str]:
    """Generate full-length narration by chunking into ~150s chapters so AI never over-summarizes."""
    n_chunks = max(1, math.ceil(episode_seconds / 150))
    chunk_secs = max(20, episode_seconds // n_chunks)
    all_lines: list[str] = []

    for c_idx in range(n_chunks):
        words_needed = max(35, int(chunk_secs * 2.35))
        is_ep_start = c_idx == 0
        is_ep_end = c_idx == n_chunks - 1

        bridge_rule = ""
        if is_ep_start and episode_idx > 1 and prev_ending:
            bridge_rule += f"AWALI bagian ini dengan menyambung mulus dari akhir episode sebelumnya: \"{prev_ending}\". "
        if is_ep_end and episode_idx < total_episodes:
            bridge_rule += (
                f"AKHIRI bagian ini (Episode {episode_idx}/{total_episodes}) dengan kalimat penutup/jembatan "
                f"yang menggantung penuh rasa penasaran agar menyambung ke Episode {episode_idx + 1}, JANGAN terpotong tiba-tiba."
            )
        elif is_ep_end and episode_idx == total_episodes:
            bridge_rule += "AKHIRI cerita secara tuntas dan berkesan."

        tail_ctx = " ".join(all_lines[-3:]) if all_lines else ""
        prompt = f"""Anda adalah penulis skrip video profesional (Style: {style['name']}).
Aturan Style: {style['system_prompt']}
Ringkasan Video Referensi: {json.dumps(analysis, ensure_ascii=False)[:2200]}
Topik/Instruksi: "{topic_prompt}"

Anda sedang menulis **Episode {episode_idx} dari {total_episodes}**, **Bagian {c_idx + 1} dari {n_chunks}**.
{bridge_rule}
{f'Kalimat sebelumnya (lanjutkan alurnya, jangan ulangi): "{tail_ctx}"' if tail_ctx else ''}

WAJIB tulis sekitar **{words_needed} kata** (jangan diringkas lebih pendek!) dalam bentuk kalimat-kalimat pendek narasi (1 kalimat per baris, enak dibacakan Voice Over).
Kembalikan HANYA JSON valid:
{{
  "lines": [
    "Kalimat narasi 1...",
    "Kalimat narasi 2..."
  ]
}}"""
        raw = _call_gemini_text(prompt)
        parsed = _extract_json(raw)
        lines = [str(x).strip() for x in parsed.get("lines", []) if str(x).strip()]
        if not lines:
            lines = [f"Bagian {c_idx + 1} melanjutkan kisah tentang {topic_prompt}."]
        all_lines.extend(lines)

    return all_lines


def generate_25d_plan(
    *,
    analysis: dict[str, Any],
    topic_prompt: str,
    target_seconds: int,
    style: dict[str, Any],
    camera_style: str = "auto",
) -> dict[str, Any]:
    total_secs = resolve_target_seconds(target_seconds, analysis)
    ep_durations = compute_episode_durations(total_secs)
    total_eps = len(ep_durations)
    cam = style.get("camera_default", "push_in") if camera_style == "auto" else camera_style
    light = style.get("lighting_default", "B")

    episodes = []
    prev_ending = ""
    for ep_i, ep_sec in enumerate(ep_durations, start=1):
        lines = _generate_chunked_narration_lines(
            analysis=analysis,
            topic_prompt=topic_prompt,
            episode_idx=ep_i,
            total_episodes=total_eps,
            episode_seconds=ep_sec,
            style=style,
            prev_ending=prev_ending,
        )
        prev_ending = lines[-1] if lines else ""
        segments = []
        for idx, ln in enumerate(lines):
            scene_id = HORROR_25D_SCENES[idx % len(HORROR_25D_SCENES)]
            segments.append({
                "text": ln,
                "scene_id": scene_id,
                "lighting": light,
                "camera": cam,
            })
        episodes.append({
            "episode": ep_i,
            "title": f"{analysis.get('title_guess', 'Cerita')} — Part {ep_i}" if total_eps > 1 else analysis.get("title_guess", "MesinVideo"),
            "target_sec": ep_sec,
            "lines": lines,
            "segments": segments,
        })

    return {
        "title": analysis.get("title_guess", "MesinVideo"),
        "total_seconds": total_secs,
        "episodes": episodes,
    }


def generate_3d_explainer_plan(
    *,
    analysis: dict[str, Any],
    topic_prompt: str,
    target_seconds: int,
    style: dict[str, Any],
) -> dict[str, Any]:
    total_secs = resolve_target_seconds(target_seconds, analysis)
    ep_durations = compute_episode_durations(total_secs)
    total_eps = len(ep_durations)

    # Generate custom Three.js scene code once for the theme/style
    scene_prompt = f"""Anda adalah 3D Technical Artist (Three.js r170).
Style: {style['name']} — {style['system_prompt']}
Topik: "{topic_prompt}"
Video referensi: {json.dumps(analysis, ensure_ascii=False)[:1800]}

Tulis kode JavaScript body untuk fungsi `(THREE, heroGroup)` yang membangun objek/karakter 3D kaya detail sesuai gaya di atas menggunakan geometri standar Three.js (BoxGeometry, SphereGeometry, CylinderGeometry, ConeGeometry, TorusGeometry, MeshStandardMaterial), dan mengembalikan `return (t, p) => {{ ... }};`.
Kembalikan HANYA JSON valid:
{{
  "title": "Judul Singkat",
  "accent_color": "{style.get('accent_color', '#38bdf8')}",
  "bg_color": "{style.get('bg_color', '#0b1120')}",
  "threejs_setup_code": "..."
}}"""
    scene_raw = _call_gemini_text(scene_prompt)
    scene_meta = _extract_json(scene_raw)

    episodes = []
    prev_ending = ""
    for ep_i, ep_sec in enumerate(ep_durations, start=1):
        lines = _generate_chunked_narration_lines(
            analysis=analysis,
            topic_prompt=topic_prompt,
            episode_idx=ep_i,
            total_episodes=total_eps,
            episode_seconds=ep_sec,
            style=style,
            prev_ending=prev_ending,
        )
        prev_ending = lines[-1] if lines else ""
        episodes.append({
            "episode": ep_i,
            "title": f"{scene_meta.get('title', '3D Video')} — Part {ep_i}" if total_eps > 1 else scene_meta.get("title", "3D Video"),
            "target_sec": ep_sec,
            "lines": lines,
        })

    return {
        "title": scene_meta.get("title", "3D Video"),
        "accent_color": scene_meta.get("accent_color", style.get("accent_color", "#38bdf8")),
        "bg_color": scene_meta.get("bg_color", style.get("bg_color", "#0b1120")),
        "threejs_setup_code": scene_meta.get("threejs_setup_code", ""),
        "total_seconds": total_secs,
        "episodes": episodes,
    }


def _chunk_text_for_tts(text: str, max_words: int = 180) -> list[str]:
    words = text.split()
    chunks = []
    for i in range(0, len(words), max_words):
        chunks.append(" ".join(words[i : i + max_words]))
    return chunks or [text]


def _probe_duration(audio_path: Path) -> float:
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(probe.stdout.strip())


def _gemini_tts_chunk(text: str, voice_name: str, out_mp3: Path) -> None:
    key = settings.gemini_api_key
    if not key:
        raise RuntimeError("GEMINI_API_KEY kosong")
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-tts:generateContent"
    payload = {
        "contents": [{"parts": [{"text": f"Bacakan narasi berikut dengan intonasi alami, jelas, dan ekspresif:\n{text}"}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice_name}
                }
            },
        },
    }
    with httpx.Client(timeout=120.0) as client:
        r = client.post(url, headers={"x-goog-api-key": key}, json=payload)
        r.raise_for_status()
        data = r.json()
    b64 = data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
    pcm_bytes = base64.b64decode(b64)
    pcm_file = out_mp3.with_suffix(".pcm")
    pcm_file.write_bytes(pcm_bytes)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "s16le", "-ar", "24000", "-ac", "1",
            "-i", str(pcm_file),
            "-ac", "1", "-ar", "44100",
            "-c:a", "libmp3lame", "-b:a", "192k",
            str(out_mp3),
        ],
        check=True,
    )
    pcm_file.unlink(missing_ok=True)


async def _edge_tts_async(text: str, voice: str, rate: str, out_mp3: Path) -> list[dict[str, Any]]:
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


def _proportional_words(text: str, total_duration: float) -> list[dict[str, Any]]:
    toks = text.split()
    if not toks:
        return []
    step = total_duration / len(toks)
    return [
        {"w": w, "t0": round(i * step, 3), "t1": round((i + 1) * step, 3)}
        for i, w in enumerate(toks)
    ]


def synthesize_voiceover(
    text: str, voice: str, out_mp3: Path, rate: str = "+0%", log_fn=None
) -> tuple[float, list[dict[str, Any]]]:
    """Generate MP3 voiceover via Google AI Studio Gemini TTS (preferred) or Edge-TTS fallback."""
    if voice.startswith("gemini:"):
        g_voice = voice.split(":", 1)[1] or "Kore"
        chunks = _chunk_text_for_tts(text, max_words=180)
        try:
            with tempfile.TemporaryDirectory(prefix="mv-gtts-") as td:
                tdir = Path(td)
                part_files = []
                for i, ch in enumerate(chunks):
                    part = tdir / f"part_{i:03d}.mp3"
                    _gemini_tts_chunk(ch, g_voice, part)
                    part_files.append(part)

                if len(part_files) == 1:
                    out_mp3.write_bytes(part_files[0].read_bytes())
                else:
                    lst = tdir / "concat.txt"
                    lst.write_text("\n".join(f"file '{p}'" for p in part_files), encoding="utf-8")
                    subprocess.run(
                        ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(out_mp3)],
                        check=True,
                    )
            dur = _probe_duration(out_mp3)
            return dur, _proportional_words(text, dur)
        except Exception as exc:
            if log_fn:
                log_fn(f"Gemini TTS gagal ({exc}), beralih otomatis ke Edge-TTS cadangan...")
            voice = "id-ID-ArdiNeural"

    raw_mp3 = out_mp3.with_suffix(".raw.mp3")
    words = asyncio.run(_edge_tts_async(text, voice, rate, raw_mp3))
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
    dur = _probe_duration(out_mp3)
    return dur, (words or _proportional_words(text, dur))

from __future__ import annotations

import json
import threading

from app.config import settings
from app.database import append_log, claim_next_queued_job, get_style, update_job
from app.services.analyzer import analyze_reference_video
from app.services.renderer_25d import render_25d_video
from app.services.renderer_3d import render_3d_explainer_video
from app.services.script_gen import (
    generate_25d_plan,
    generate_3d_explainer_plan,
    synthesize_voiceover,
)

_STOP_EVENT = threading.Event()
_WORKER_THREAD: threading.Thread | None = None


def _process_job(job: dict) -> None:
    job_id = job["id"]
    job_dir = settings.jobs_path / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    def log(msg: str) -> None:
        append_log(job_id, msg)

    try:
        style = get_style(job.get("style_id") or "horor_kelir_25d") or {
            "id": "default",
            "name": "Default",
            "system_prompt": "",
            "camera_default": "push_in",
            "lighting_default": "B",
            "accent_color": "#38bdf8",
            "bg_color": "#0b1120",
        }

        update_job(
            job_id,
            status="analyzing",
            progress=15,
            stage_label="Menganalisis video referensi (Gemini)...",
        )
        analysis = analyze_reference_video(
            source_url=job.get("source_url"),
            source_file=job.get("source_file"),
            topic_prompt=job["topic_prompt"],
            log_fn=log,
        )
        update_job(
            job_id,
            analysis_json=json.dumps(analysis, ensure_ascii=False),
            progress=35,
            stage_label=f"Menyusun skrip ({style['name']})...",
            status="scripting",
        )

        mode = job["render_mode"]
        if mode == "breakdown_only":
            plan = generate_25d_plan(
                analysis=analysis,
                topic_prompt=job["topic_prompt"],
                target_seconds=job["target_seconds"],
                style=style,
                camera_style=job.get("camera_style", "auto"),
            )
            script_preview = "\n\n".join(
                f"[{s['scene_id']} | {s['camera']}] {s['text']}"
                for s in plan["segments"]
            )
            log("Mode Bedah Shot-by-Shot selesai tanpa render MP4.")
            update_job(
                job_id,
                script_text=script_preview,
                status="done",
                progress=100,
                stage_label="Analisis shot-by-shot & skrip selesai!",
            )
            return

        if mode == "3d_explainer":
            plan = generate_3d_explainer_plan(
                analysis=analysis,
                topic_prompt=job["topic_prompt"],
                target_seconds=job["target_seconds"],
                style=style,
            )
            full_text = " ".join(plan["lines"])
            script_preview = "\n".join(plan["lines"])
        else:
            plan = generate_25d_plan(
                analysis=analysis,
                topic_prompt=job["topic_prompt"],
                target_seconds=job["target_seconds"],
                style=style,
                camera_style=job.get("camera_style", "auto"),
            )
            full_text = " ".join(
                s["text"].replace("\n", " ") for s in plan["segments"]
            )
            script_preview = "\n\n".join(
                f"[{s['scene_id']} | {s['camera']}] {s['text']}"
                for s in plan["segments"]
            )

        update_job(
            job_id,
            script_text=script_preview,
            progress=50,
            stage_label="Membuat suara narasi (Edge-TTS)...",
        )
        voice_rate = job.get("voice_rate", "+0%")
        log(f"Menghasilkan voiceover ({job['voice_name']}, speed {voice_rate})...")
        voice_mp3 = job_dir / "voiceover.mp3"
        duration_sec, words = synthesize_voiceover(
            full_text, job["voice_name"], voice_mp3, rate=voice_rate
        )
        log(f"Voiceover selesai ({duration_sec:.1f} detik, {len(words)} kata).")

        update_job(
            job_id,
            status="rendering",
            progress=65,
            stage_label=f"Merender video MP4 ({style['name']})...",
        )
        wm = job.get("watermark_text", "uinsuku.cloud")
        if mode == "3d_explainer":
            out_mp4 = render_3d_explainer_video(
                job_dir=job_dir,
                plan=plan,
                voice_mp3=voice_mp3,
                words=words,
                duration_sec=duration_sec,
                aspect_ratio=job["aspect_ratio"],
                watermark_text=wm,
                log_fn=log,
            )
        else:
            out_mp4 = render_25d_video(
                job_dir=job_dir,
                plan=plan,
                voice_mp3=voice_mp3,
                duration_sec=duration_sec,
                aspect_ratio=job["aspect_ratio"],
                watermark_text=wm,
                log_fn=log,
            )

        log(f"Selesai! Video tersimpan di {out_mp4.name}")
        update_job(
            job_id,
            status="done",
            progress=100,
            stage_label="Video siap ditonton & diunduh!",
            output_mp4=str(out_mp4),
        )
    except Exception as exc:
        log(f"ERROR: {exc}")
        update_job(
            job_id,
            status="failed",
            stage_label="Gagal memproses video",
            error_message=str(exc),
        )


def _worker_loop() -> None:
    while not _STOP_EVENT.is_set():
        job = claim_next_queued_job()
        if job:
            _process_job(job)
        else:
            _STOP_EVENT.wait(1.5)


def start_worker() -> None:
    global _WORKER_THREAD
    if _WORKER_THREAD and _WORKER_THREAD.is_alive():
        return
    _STOP_EVENT.clear()
    _WORKER_THREAD = threading.Thread(
        target=_worker_loop, name="mesinvideo-worker", daemon=True
    )
    _WORKER_THREAD.start()


def stop_worker() -> None:
    _STOP_EVENT.set()

from __future__ import annotations

import json
import re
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


def _format_editable_script(plan: dict) -> str:
    episodes = plan.get("episodes") or []
    if len(episodes) <= 1:
        lines = episodes[0].get("lines", []) if episodes else plan.get("lines", [])
        return "\n".join(lines)
    blocks = []
    for ep in episodes:
        blocks.append(f"[=== EPISODE {ep['episode']} / {len(episodes)} ===]")
        blocks.extend(ep.get("lines", []))
        blocks.append("")
    return "\n".join(blocks).strip()


def _parse_edited_episodes(plan: dict, edited_text: str, style: dict) -> list[dict]:
    episodes = plan.get("episodes") or [{"episode": 1, "title": plan.get("title", "Video"), "lines": []}]
    if len(episodes) == 1:
        lines = [ln.strip() for ln in edited_text.splitlines() if ln.strip() and not ln.strip().startswith("[=== EPISODE")]
        if not lines:
            raise RuntimeError("Skrip tidak boleh kosong.")
        ep = dict(episodes[0])
        ep["lines"] = lines
        return [ep]

    # Split by [=== EPISODE X ... ===] markers
    parts = re.split(r"(?m)^\[===\s*EPISODE\s+\d+.*?===\]\s*$", edited_text)
    chunks = [p.strip() for p in parts if p.strip()]
    result = []
    for idx, ep in enumerate(episodes):
        ep_copy = dict(ep)
        if idx < len(chunks):
            ep_lines = [ln.strip() for ln in chunks[idx].splitlines() if ln.strip()]
            if ep_lines:
                ep_copy["lines"] = ep_lines
        result.append(ep_copy)
    return result


def _run_tts_and_render(job: dict, plan: dict, style: dict, log) -> None:
    job_id = job["id"]
    job_dir = settings.jobs_path / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    mode = job["render_mode"]
    is_draft = (job.get("render_quality") or "draft") == "draft"

    episodes = _parse_edited_episodes(plan, job["script_text"], style)
    total_eps = len(episodes)
    outputs = []
    wm = job.get("watermark_text", "uinsuku.cloud")
    voice_rate = job.get("voice_rate", "+0%")

    for ep_idx, ep in enumerate(episodes, start=1):
        ep_lines = ep.get("lines", [])
        full_text = " ".join(ep_lines)
        base_pct = 50 + int(((ep_idx - 1) / total_eps) * 45)
        update_job(
            job_id,
            progress=base_pct,
            stage_label=f"Episode {ep_idx}/{total_eps}: Membuat Voiceover...",
        )
        log(f"[Episode {ep_idx}/{total_eps}] Menghasilkan voiceover ({job['voice_name']})...")
        voice_mp3 = job_dir / f"voiceover_ep{ep_idx:02d}.mp3"
        duration_sec, words = synthesize_voiceover(
            full_text, job["voice_name"], voice_mp3, rate=voice_rate, log_fn=log
        )
        log(f"[Episode {ep_idx}/{total_eps}] Voiceover selesai ({duration_sec:.1f} detik, {len(words)} kata).")

        render_pct = base_pct + int(20 / total_eps)
        q_label = "Draft Ringan" if is_draft else "Final Full HD"
        update_job(
            job_id,
            status="rendering",
            progress=min(95, render_pct),
            stage_label=f"Episode {ep_idx}/{total_eps}: Render {q_label}...",
        )
        out_name = f"episode_{ep_idx:02d}.mp4" if total_eps > 1 else "final_output.mp4"

        if mode == "3d_explainer":
            ep_plan = {
                "title": ep.get("title", plan.get("title", "3D Video")),
                "accent_color": plan.get("accent_color", style.get("accent_color", "#38bdf8")),
                "bg_color": plan.get("bg_color", style.get("bg_color", "#0b1120")),
                "threejs_setup_code": plan.get("threejs_setup_code", ""),
                "lines": ep_lines,
            }
            out_mp4 = render_3d_explainer_video(
                job_dir=job_dir,
                plan=ep_plan,
                voice_mp3=voice_mp3,
                words=words,
                duration_sec=duration_sec,
                aspect_ratio=job["aspect_ratio"],
                watermark_text=wm,
                is_draft=is_draft,
                out_filename=out_name,
                log_fn=log,
            )
        else:
            from app.services.script_gen import HORROR_25D_SCENES
            cam = style.get("camera_default", "push_in") if job.get("camera_style", "auto") == "auto" else job.get("camera_style")
            light = style.get("lighting_default", "B")
            segs = [
                {
                    "text": ln,
                    "scene_id": HORROR_25D_SCENES[i % len(HORROR_25D_SCENES)],
                    "lighting": light,
                    "camera": cam,
                }
                for i, ln in enumerate(ep_lines)
            ]
            ep_plan = {"title": ep.get("title", plan.get("title", "Video")), "segments": segs}
            out_mp4 = render_25d_video(
                job_dir=job_dir,
                plan=ep_plan,
                voice_mp3=voice_mp3,
                duration_sec=duration_sec,
                aspect_ratio=job["aspect_ratio"],
                watermark_text=wm,
                is_draft=is_draft,
                out_filename=out_name,
                log_fn=log,
            )

        outputs.append({
            "episode": ep_idx,
            "title": ep.get("title", f"Episode {ep_idx}"),
            "file": str(out_mp4),
            "duration_sec": round(duration_sec, 1),
            "quality": job.get("render_quality", "draft"),
        })
        # Save partial outputs immediately so Ep 1 can be watched while Ep 2 renders
        update_job(
            job_id,
            outputs_json=json.dumps(outputs, ensure_ascii=False),
            output_mp4=str(outputs[0]["file"]),
        )
        log(f"[Episode {ep_idx}/{total_eps}] Selesai -> {out_mp4.name}")

    update_job(
        job_id,
        status="done",
        progress=100,
        stage_label=f"Selesai ({total_eps} episode, mode {job.get('render_quality', 'draft').upper()})!",
        outputs_json=json.dumps(outputs, ensure_ascii=False),
        output_mp4=str(outputs[0]["file"]),
    )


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

        if job["status"] == "rendering" and job.get("plan_json"):
            log(f"Melanjutkan proses VO & Render ({job.get('render_quality', 'draft')})...")
            plan = json.loads(job["plan_json"])
            _run_tts_and_render(job, plan, style, log)
            return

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
        if mode == "3d_explainer":
            plan = generate_3d_explainer_plan(
                analysis=analysis,
                topic_prompt=job["topic_prompt"],
                target_seconds=job["target_seconds"],
                style=style,
            )
        else:
            plan = generate_25d_plan(
                analysis=analysis,
                topic_prompt=job["topic_prompt"],
                target_seconds=job["target_seconds"],
                style=style,
                camera_style=job.get("camera_style", "auto"),
            )

        editable_script = _format_editable_script(plan)
        plan_json_str = json.dumps(plan, ensure_ascii=False)
        update_job(
            job_id,
            plan_json=plan_json_str,
            script_text=editable_script,
        )
        job["script_text"] = editable_script
        job["plan_json"] = plan_json_str

        if mode == "breakdown_only":
            log("Mode Bedah Shot-by-Shot selesai tanpa render MP4.")
            update_job(
                job_id,
                status="done",
                progress=100,
                stage_label="Analisis shot-by-shot & skrip selesai!",
            )
            return

        n_eps = len(plan.get("episodes", []))
        if job.get("pause_for_review", 1):
            log(f"Skrip selesai ({n_eps} episode). Menunggu Anda crosscheck/edit sebelum VO & Render.")
            update_job(
                job_id,
                status="awaiting_review",
                progress=45,
                stage_label=f"Menunggu Crosscheck Skrip ({n_eps} episode)",
            )
            return

        _run_tts_and_render(job, plan, style, log)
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

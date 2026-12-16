from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.config import BASE_DIR

HORROR_TEMPLATE_DIR = BASE_DIR / "engines" / "horror_25d" / "template"


def _has_nvenc() -> bool:
    try:
        res = subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return "h264_nvenc" in res.stdout
    except Exception:
        return False


def _build_timeline_py(
    *,
    title: str,
    watermark_text: str,
    total_duration: float,
    segments: list[dict[str, Any]],
) -> str:
    n = len(segments)
    seg_dur = total_duration / max(1, n)

    sub_lines = []
    scene_lines = []
    wm_positions = ["top_left", "top_right", "mid_left", "top_right"]

    for idx, seg in enumerate(segments):
        t0 = round(idx * seg_dur, 2)
        t1 = round((idx + 1) * seg_dur, 2) if idx < n - 1 else round(total_duration, 2)
        text = str(seg.get("text", "")).replace('"', '\\"').replace("\n", "\\n")
        scene_id = str(seg.get("scene_id", "banjar_road_1998"))
        lighting = str(seg.get("lighting", "B"))
        camera = str(seg.get("camera", "push_in"))
        wm = wm_positions[idx % len(wm_positions)]
        sub_lines.append(f'    ({t0}, {t1}, None, "{text}"),')
        scene_lines.append(
            f'    ({t0}, {t1}, "{scene_id}", "{lighting}", "{camera}", "{wm}"),'
        )

    safe_title = title.replace('"', '\\"')
    safe_wm = watermark_text.replace('"', '\\"')
    return (
        f'TITLE_TEXT = "{safe_title}"\n'
        f'WATERMARK_TEXT = "{safe_wm}"\n'
        f"TOTAL_DURATION = {round(total_duration + 1.5, 2)}\n\n"
        "SUBTITLES = [\n" + "\n".join(sub_lines) + "\n]\n\n"
        "SCENES = [\n" + "\n".join(scene_lines) + "\n]\n"
    )


def _mix_audio(voice_mp3: Path, assets_dir: Path, out_m4a: Path) -> None:
    amb = assets_dir / "sfx_0.mp3"
    if amb.exists():
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(voice_mp3),
                "-stream_loop", "-1", "-i", str(amb),
                "-filter_complex",
                "[1:a]volume=0.14[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-16:TP=-1.5:LRA=11[out]",
                "-map", "[out]",
                "-c:a", "aac", "-b:a", "192k",
                str(out_m4a),
            ],
            check=True,
        )
    else:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(voice_mp3),
                "-c:a", "aac", "-b:a", "192k",
                str(out_m4a),
            ],
            check=True,
        )


def render_25d_video(
    *,
    job_dir: Path,
    plan: dict[str, Any],
    voice_mp3: Path,
    duration_sec: float,
    aspect_ratio: str,
    watermark_text: str = "uinsuku.cloud",
    is_draft: bool = False,
    out_filename: str = "final_output.mp4",
    log_fn=None,
) -> Path:
    work = job_dir / f"render_25d_{Path(out_filename).stem}"
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(HORROR_TEMPLATE_DIR, work)

    if log_fn:
        log_fn("Menyusun timeline.py & mencampur audio/SFX...")

    timeline_code = _build_timeline_py(
        title=plan.get("title", "MESINVIDEO"),
        watermark_text=watermark_text,
        total_duration=duration_sec,
        segments=plan["segments"],
    )
    (work / "timeline.py").write_text(timeline_code, encoding="utf-8")

    mixed_m4a = work / "mixed_audio.m4a"
    _mix_audio(voice_mp3, work / "assets", mixed_m4a)

    render_script = work / "render_video_25d.py"
    code = render_script.read_text(encoding="utf-8")
    code = code.replace("pacilingan_25d_fjrx.mp4", "output_25d.mp4")

    if not _has_nvenc():
        if log_fn:
            log_fn("Menggunakan CPU encoder libx264...")
        preset = "ultrafast" if is_draft else "medium"
        crf = "26" if is_draft else "20"
        code = code.replace(
            '"-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0",',
            f'"-c:v", "libx264", "-preset", "{preset}", "-crf", "{crf}",',
        )

    render_script.write_text(code, encoding="utf-8")

    if log_fn:
        lbl = "Draft Ringan" if is_draft else "Final Full Quality"
        log_fn(f"Merender frame animasi 2.5D [{lbl}] menjadi MP4...")

    proc = subprocess.run(
        ["python3", str(render_script)],
        cwd=str(work),
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONUNBUFFERED": "1"},
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Render 2.5D gagal:\n{proc.stderr[-1500:]}\n{proc.stdout[-800:]}")

    raw_mp4 = work / "output_25d.mp4"
    final_mp4 = job_dir / out_filename

    if aspect_ratio == "9:16":
        if log_fn:
            log_fn("Mengonversi rasio layar ke 9:16 (Vertikal Shorts/Reels)...")
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(raw_mp4),
                "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
                "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                "-c:a", "copy",
                str(final_mp4),
            ],
            check=True,
        )
    else:
        shutil.copy2(raw_mp4, final_mp4)

    return final_mp4

from __future__ import annotations

import io
import shutil
import zipfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.auth import (
    COOKIE_NAME,
    MAX_AGE_SECONDS,
    create_session_token,
    is_authenticated,
    require_auth,
    verify_password,
)
from app.config import BASE_DIR, settings
from app.database import (
    create_job,
    create_style,
    delete_style,
    get_job,
    get_style,
    init_db,
    list_jobs,
    list_styles,
    update_job,
)
from app.services.analyzer import pre_analyze_video
from app.worker import start_worker, stop_worker


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    start_worker()
    yield
    stop_worker()


app = FastAPI(
    title="MesinVideo — uinsuku.cloud",
    root_path=settings.root_path,
    lifespan=lifespan,
)

STATIC_DIR = BASE_DIR / "app" / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class LoginPayload(BaseModel):
    password: str


class StylePayload(BaseModel):
    name: str
    render_mode: str = "25d_story"
    description: str = ""
    system_prompt: str
    camera_default: str = "push_in"
    lighting_default: str = "B"
    accent_color: str = "#38bdf8"
    bg_color: str = "#0b1120"


@app.get("/api/health")
def health():
    return {"status": "ok", "gemini_configured": bool(settings.gemini_api_key)}


@app.get("/api/me")
def me(request: Request):
    return {"authenticated": is_authenticated(request)}


@app.post("/api/login")
def login(payload: LoginPayload, response: Response):
    if not verify_password(payload.password):
        raise HTTPException(status_code=401, detail="Password salah.")
    token = create_session_token()
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        max_age=MAX_AGE_SECONDS,
    )
    return {"ok": True}


@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


# --- Style Manager Endpoints ---

@app.get("/api/styles", dependencies=[Depends(require_auth)])
def api_list_styles():
    return {"styles": list_styles()}


@app.post("/api/styles", dependencies=[Depends(require_auth)])
def api_create_style(payload: StylePayload):
    if payload.render_mode not in ("25d_story", "3d_explainer", "breakdown_only"):
        raise HTTPException(status_code=400, detail="render_mode tidak valid.")
    st = create_style(
        name=payload.name.strip(),
        render_mode=payload.render_mode,
        description=payload.description.strip(),
        system_prompt=payload.system_prompt.strip(),
        camera_default=payload.camera_default,
        lighting_default=payload.lighting_default,
        accent_color=payload.accent_color,
        bg_color=payload.bg_color,
    )
    return {"style": st}


@app.post("/api/styles/upload", dependencies=[Depends(require_auth)])
async def api_upload_style(
    name: str = Form(...),
    render_mode: str = Form("25d_story"),
    skill_file: UploadFile = File(...),
):
    raw = await skill_file.read()
    content = ""
    fname = (skill_file.filename or "").lower()
    if fname.endswith((".zip", ".skill")):
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                md_files = [n for n in z.namelist() if n.lower().endswith(".md")]
                if not md_files:
                    raise HTTPException(status_code=400, detail="File .skill/.zip tidak berisi file .md.")
                # Prefer SKILL.md if present
                target = next((n for n in md_files if n.endswith("SKILL.md")), md_files[0])
                content = z.read(target).decode("utf-8", errors="replace")[:8000]
        except zipfile.BadZipFile:
            raise HTTPException(status_code=400, detail="File archive tidak valid.")
    else:
        content = raw.decode("utf-8", errors="replace")[:8000]

    st = create_style(
        name=name.strip(),
        render_mode=render_mode,
        description=f"Diimpor dari {skill_file.filename}",
        system_prompt=content,
    )
    return {"style": st}


@app.delete("/api/styles/{style_id}", dependencies=[Depends(require_auth)])
def api_delete_style(style_id: str):
    if not delete_style(style_id):
        raise HTTPException(status_code=400, detail="Style bawaan tidak bisa dihapus atau ID tidak ditemukan.")
    return {"ok": True}


# --- Jobs Endpoints ---

@app.get("/api/jobs", dependencies=[Depends(require_auth)])
def api_list_jobs():
    return {"jobs": list_jobs(limit=30)}


@app.get("/api/jobs/{job_id}", dependencies=[Depends(require_auth)])
def api_get_job(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    return job


@app.post("/api/pre-analyze", dependencies=[Depends(require_auth)])
async def api_pre_analyze(
    source_url: Optional[str] = Form(None),
    topic_prompt: str = Form(""),
    video_file: Optional[UploadFile] = File(None),
):
    saved_file: Optional[str] = None
    if video_file and video_file.filename:
        uploads_dir = settings.data_path / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        dest = uploads_dir / f"probe_{Path(video_file.filename).name}"
        with dest.open("wb") as f:
            shutil.copyfileobj(video_file.file, f)
        saved_file = str(dest)

    clean_url = source_url.strip() if source_url and source_url.strip() else None
    result = pre_analyze_video(
        source_url=clean_url,
        source_file=saved_file,
        topic_prompt=topic_prompt.strip(),
        styles=list_styles(),
    )
    return result


class ResumePayload(BaseModel):
    script_text: str
    render_quality: str = "draft"


@app.post("/api/jobs", dependencies=[Depends(require_auth)])
async def api_create_job(
    topic_prompt: str = Form(...),
    source_url: Optional[str] = Form(None),
    style_id: str = Form("horor_kelir_25d"),
    render_mode: Optional[str] = Form(None),
    voice_name: str = Form("gemini:Kore"),
    voice_rate: str = Form("+0%"),
    aspect_ratio: str = Form("16:9"),
    target_seconds: int = Form(0),
    watermark_text: str = Form("uinsuku.cloud"),
    camera_style: str = Form("auto"),
    pause_for_review: bool = Form(True),
    render_quality: str = Form("draft"),
    video_file: Optional[UploadFile] = File(None),
):
    style = get_style(style_id)
    effective_mode = render_mode or (style["render_mode"] if style else "25d_story")
    if effective_mode not in ("25d_story", "3d_explainer", "breakdown_only"):
        raise HTTPException(status_code=400, detail="render_mode tidak valid.")
    if aspect_ratio not in ("16:9", "9:16"):
        raise HTTPException(status_code=400, detail="aspect_ratio harus 16:9 atau 9:16.")
    if render_quality not in ("draft", "final"):
        render_quality = "draft"

    saved_file_path: Optional[str] = None
    if video_file and video_file.filename:
        uploads_dir = settings.data_path / "uploads"
        uploads_dir.mkdir(parents=True, exist_ok=True)
        safe_name = Path(video_file.filename).name
        dest = uploads_dir / f"{id(video_file)}_{safe_name}"
        with dest.open("wb") as f:
            shutil.copyfileobj(video_file.file, f)
        saved_file_path = str(dest)

    clean_url = source_url.strip() if source_url and source_url.strip() else None
    clamped_secs = 0 if target_seconds <= 0 else max(15, min(3600, target_seconds))

    job = create_job(
        source_url=clean_url,
        source_file=saved_file_path,
        topic_prompt=topic_prompt.strip(),
        render_mode=effective_mode,
        voice_name=voice_name,
        aspect_ratio=aspect_ratio,
        target_seconds=clamped_secs,
        style_id=style_id,
        watermark_text=watermark_text.strip(),
        voice_rate=voice_rate,
        camera_style=camera_style,
        pause_for_review=pause_for_review,
        render_quality=render_quality,
    )
    return JSONResponse(status_code=202, content={"job": job})


@app.post("/api/jobs/{job_id}/resume", dependencies=[Depends(require_auth)])
def api_resume_job(job_id: str, payload: ResumePayload):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    if not job.get("plan_json"):
        raise HTTPException(status_code=400, detail="Plan belum tersedia untuk job ini.")
    if not payload.script_text.strip():
        raise HTTPException(status_code=400, detail="Skrip tidak boleh kosong.")
    q = payload.render_quality if payload.render_quality in ("draft", "final") else "draft"

    update_job(
        job_id,
        script_text=payload.script_text.strip(),
        render_quality=q,
        status="render_queued",
        progress=48,
        stage_label=f"Masuk antrean Voiceover & Render ({q.upper()})...",
        error_message=None,
    )
    return {"job": get_job(job_id)}


@app.post("/api/jobs/{job_id}/retry", dependencies=[Depends(require_auth)])
def api_retry_job(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    update_job(
        job_id,
        status="queued",
        progress=0,
        stage_label="Mengulangi proses dari antrean...",
        error_message=None,
        logs=(job.get("logs") or "") + "\n--- MENGULANGI PROSES ---\n",
    )
    return {"job": get_job(job_id)}


@app.get("/api/jobs/{job_id}/video", dependencies=[Depends(require_auth)])
def api_download_video(job_id: str, ep: int = 1):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job tidak ditemukan.")
    target_path = job.get("output_mp4")
    outputs = job.get("outputs") or []
    if outputs:
        match = next((o for o in outputs if o.get("episode") == ep), outputs[0])
        target_path = match.get("file")
    if not target_path:
        raise HTTPException(status_code=404, detail="Video belum tersedia.")
    mp4 = Path(target_path)
    if not mp4.exists():
        raise HTTPException(status_code=404, detail="File MP4 tidak ditemukan di server.")
    return FileResponse(
        path=str(mp4),
        media_type="video/mp4",
        filename=f"mesinvideo_{job_id}_ep{ep}.mp4",
    )


@app.get("/", response_class=HTMLResponse)
def index():
    html_path = STATIC_DIR / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))

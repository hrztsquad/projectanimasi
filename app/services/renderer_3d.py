from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import httpx

from app.config import BASE_DIR, settings

EXPLAINER_DIR = BASE_DIR / "engines" / "explainer_3d" / "realistic-3d-explainers"


def _ensure_render_mjs_sandbox_flag(render_mjs: Path) -> None:
    txt = render_mjs.read_text(encoding="utf-8")
    if "--no-sandbox" not in txt:
        txt = txt.replace(
            "'--ignore-gpu-blocklist',",
            "'--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage', '--ignore-gpu-blocklist',",
        )
        render_mjs.write_text(txt, encoding="utf-8")


def _find_browser() -> str:
    for p in (
        os.environ.get("R3D_BROWSER", ""),
        "/usr/bin/chromium-browser",
        "/usr/bin/chromium",
        "/usr/bin/google-chrome",
    ):
        if p and Path(p).exists():
            return p
    return ""


def _build_shot_html(
    *,
    title: str,
    watermark_text: str,
    accent_color: str,
    bg_color: str,
    width: int,
    height: int,
    duration_sec: float,
    threejs_setup_code: str,
    fps: int = 24,
) -> str:
    """Create a self-contained Three.js shot.html implementing render.mjs's __info/__frame/__ready contract."""
    safe_title = json.dumps(title)
    safe_wm = json.dumps(watermark_text)
    safe_setup = threejs_setup_code or ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
  html, body {{ margin: 0; padding: 0; overflow: hidden; background: {bg_color}; }}
  #out {{ display: block; width: {width}px; height: {height}px; }}
  #gl {{ position: absolute; left: -30000px; top: 0; }}
</style>
<script type="importmap">
{{ "imports": {{
  "three": "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js"
}} }}
</script>
</head>
<body>
<canvas id="out" width="{width}" height="{height}"></canvas>
<canvas id="gl" width="{width}" height="{height}"></canvas>
<script type="module">
import * as THREE from 'three';

const W = {width}, H = {height}, FPS = {fps};
const DURATION = {round(duration_sec + 1.0, 3)};
const FRAMES = Math.max(12, Math.round(DURATION * FPS));
const TITLE = {safe_title};
const WATERMARK = {safe_wm};

// Load words.json for synced captions
let LINES = [], SEQ = [];
try {{
  const r = await fetch('build/words.json');
  if (r.ok) {{
    const d = await r.json();
    LINES = (d.lines || []).map(l => l.split(/\\s+/));
    let wi = 0;
    LINES.forEach((ln, li) => ln.forEach((_, k) => {{
      const s = (d.words || [])[wi++];
      if (s) SEQ.push({{ li, k, t0: s.t0, t1: s.t1 }});
    }}));
  }}
}} catch (e) {{}}

const glCanvas = document.getElementById('gl');
const outCanvas = document.getElementById('out');
outCanvas.width = W; outCanvas.height = H;
const octx = outCanvas.getContext('2d');

const renderer = new THREE.WebGLRenderer({{ canvas: glCanvas, antialias: true, preserveDrawingBuffer: true }});
renderer.setSize(W, H, false);
renderer.setPixelRatio(1);
renderer.shadowMap.enabled = true;

const scene = new THREE.Scene();
scene.background = new THREE.Color('{bg_color}');
scene.fog = new THREE.FogExp2('{bg_color}', 0.04);

const camera = new THREE.PerspectiveCamera(45, W / H, 0.1, 100);
camera.position.set(0, 2.5, 9.5);

scene.add(new THREE.AmbientLight(0xffffff, 0.75));
const keyLight = new THREE.DirectionalLight('{accent_color}', 2.2);
keyLight.position.set(5, 8, 6);
keyLight.castShadow = true;
scene.add(keyLight);

const rimLight = new THREE.PointLight(0xffffff, 1.4, 30);
rimLight.position.set(-5, 4, -4);
scene.add(rimLight);

const grid = new THREE.GridHelper(32, 32, '{accent_color}', 0x1e293b);
grid.position.y = -2.2;
scene.add(grid);

const heroGroup = new THREE.Group();
scene.add(heroGroup);

let customAnimate = null;
try {{
  const builder = new Function('THREE', 'scene', 'camera', 'heroGroup', 'keyLight', 'rimLight', {json.dumps(safe_setup)});
  const fn = builder(THREE, scene, camera, heroGroup, keyLight, rimLight);
  if (typeof fn === 'function') customAnimate = fn;
}} catch (err) {{
  console.warn('Custom Three.js fallback activated:', err.message);
}}

if (!customAnimate || heroGroup.children.length === 0) {{
  heroGroup.clear();
  const core = new THREE.Mesh(
    new THREE.IcosahedronGeometry(1.4, 1),
    new THREE.MeshStandardMaterial({{ color: '{accent_color}', metalness: 0.55, roughness: 0.25 }})
  );
  heroGroup.add(core);
  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(2.4, 0.08, 16, 72),
    new THREE.MeshStandardMaterial({{ color: 0xe2e8f0, metalness: 0.7, roughness: 0.2 }})
  );
  ring.rotation.x = Math.PI / 3;
  heroGroup.add(ring);
  customAnimate = (t, p) => {{
    core.rotation.y = t * 0.7;
    ring.rotation.z = t * 0.9;
  }};
}}

function drawCaptions(t) {{
  // Top header badge + watermark
  octx.fillStyle = 'rgba(255,255,255,0.85)';
  octx.font = '700 ' + Math.round(W * 0.018) + 'px system-ui, sans-serif';
  octx.textAlign = 'left';
  octx.fillText(TITLE.toUpperCase(), W * 0.04, H * 0.06);
  if (WATERMARK) {{
    octx.textAlign = 'right';
    octx.fillStyle = 'rgba(255,255,255,0.45)';
    octx.fillText(WATERMARK, W * 0.96, H * 0.06);
  }}

  if (!SEQ.length) return;
  let cur = null;
  for (const s of SEQ) if (s.t0 - 0.1 <= t) cur = s;
  if (!cur) return;
  const words = LINES[cur.li] || [];
  const lineText = words.join(' ');
  const fontSize = Math.round(Math.min(W, H) * 0.042);
  octx.font = '700 ' + fontSize + 'px system-ui, sans-serif';
  octx.textAlign = 'center';
  octx.lineWidth = Math.max(4, fontSize * 0.14);
  octx.strokeStyle = 'rgba(0,0,0,0.85)';
  const y = H * 0.87;
  octx.strokeText(lineText, W / 2, y, W * 0.88);
  octx.fillStyle = '#ffffff';
  octx.fillText(lineText, W / 2, y, W * 0.88);
}}

function renderAt(t) {{
  const p = Math.min(1, Math.max(0, t / Math.max(0.01, DURATION)));
  try {{ customAnimate(t, p); }} catch (e) {{}}
  const angle = (p - 0.5) * 0.65;
  const dist = 9.5 - p * 2.0;
  camera.position.set(Math.sin(angle) * dist, 2.3 - p * 0.5, Math.cos(angle) * dist);
  camera.lookAt(0, 0, 0);
  renderer.render(scene, camera);
  octx.clearRect(0, 0, W, H);
  octx.drawImage(glCanvas, 0, 0, W, H);
  drawCaptions(t);
}}

window.__info = {{
  fps: FPS, frames: FRAMES, width: W, height: H, duration: DURATION, voiceOffset: 0, sfx: [], music: null
}};
window.__frame = (i, type = 'image/jpeg', q = 0.92) => {{
  renderAt(i / FPS);
  return outCanvas.toDataURL(type, q);
}};
renderAt(0);
window.__ready = true;
</script>
</body>
</html>
"""


def render_3d_explainer_video(
    *,
    job_dir: Path,
    plan: dict[str, Any],
    voice_mp3: Path,
    words: list[dict[str, Any]],
    duration_sec: float,
    aspect_ratio: str,
    watermark_text: str = "uinsuku.cloud",
    is_draft: bool = False,
    out_filename: str = "final_output.mp4",
    log_fn=None,
    register_proc=None,
) -> Path:
    proj = job_dir / f"render_3d_{Path(out_filename).stem}"
    build = proj / "build"
    if proj.exists():
        shutil.rmtree(proj)
    build.mkdir(parents=True, exist_ok=True)

    engine_dir = EXPLAINER_DIR / "engine"
    node_modules = engine_dir / "node_modules"
    if not node_modules.exists():
        raise RuntimeError(
            f"Node dependencies untuk 3D Explainer belum terpasang di {engine_dir}"
        )

    shutil.copy2(voice_mp3, build / "voice.mp3")

    lines = plan.get("lines", [])
    (proj / "script.txt").write_text("\n".join(lines), encoding="utf-8")

    words_payload = {
        "duration": round(duration_sec, 3),
        "lines": lines,
        "words": words,
    }
    (build / "words.json").write_text(
        json.dumps(words_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    w, h = (1080, 1920) if aspect_ratio == "9:16" else (1280, 720)
    fps = 12 if is_draft else 24
    shot_html = _build_shot_html(
        title=plan.get("title", "3D Explainer"),
        watermark_text=watermark_text,
        accent_color=plan.get("accent_color", "#38bdf8"),
        bg_color=plan.get("bg_color", "#0b1120"),
        width=w,
        height=h,
        duration_sec=duration_sec,
        threejs_setup_code=plan.get("threejs_setup_code", ""),
        fps=fps,
    )
    (proj / "shot.html").write_text(shot_html, encoding="utf-8")

    render_mjs = engine_dir / "render.mjs"
    if not render_mjs.exists():
        raise RuntimeError(f"Tidak ditemukan {render_mjs}")
    _ensure_render_mjs_sandbox_flag(render_mjs)

    env = {**os.environ}
    browser = _find_browser()
    if browser:
        env["R3D_BROWSER"] = browser

    # Pilar ke-5: Auto-QA Still Check sebelum render penuh
    if log_fn:
        log_fn("Auto-QA (Web App Testing): Mengambil still frame 1.5s untuk verifikasi visual 3D...")
    still_proc = subprocess.run(
        ["node", str(render_mjs), str(proj), "--stills", "1.5"],
        cwd=str(engine_dir),
        capture_output=True,
        text=True,
        env=env,
    )
    still_jpg = build / "still_1.50.jpg"
    if still_proc.returncode == 0 and still_jpg.exists() and settings.gemini_api_key:
        try:
            b64 = base64.b64encode(still_jpg.read_bytes()).decode("ascii")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.watch_gemini_model}:generateContent"
            qa_payload = {
                "contents": [{
                    "parts": [
                        {"inline_data": {"mime_type": "image/jpeg", "data": b64}},
                        {"text": "Periksa frame preview 3D ini singkat (1 kalimat bahasa Indonesia): apakah objek 3D, pencahayaan, dan teks judul terlihat jelas dan layak dirender penuh?"},
                    ]
                }]
            }
            with httpx.Client(timeout=30.0) as client:
                qr = client.post(url, headers={"x-goog-api-key": settings.gemini_api_key}, json=qa_payload)
                if qr.status_code == 200:
                    qa_text = qr.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                    if log_fn:
                        log_fn(f"Auto-QA Gemini Vision: {qa_text}")
        except Exception as qa_exc:
            if log_fn:
                log_fn(f"Auto-QA dilewati ({qa_exc}), lanjut render...")

    scale_args = ["--scale", "0.5"] if is_draft else ["--scale", "1"]
    target_video_name = "video_draft.mp4" if is_draft else "video.mp4"
    if log_fn:
        mode_lbl = "Draft Ringan (0.5x, 12fps)" if is_draft else "Final Full Quality (1x, 24fps)"
        log_fn(f"Merender animasi 3D Three.js [{mode_lbl}] via headless Chromium + FFmpeg...")

    proc = subprocess.Popen(
        ["node", str(render_mjs), str(proj), *scale_args, "--out", target_video_name],
        cwd=str(engine_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    if register_proc:
        register_proc(proc)
    stdout, stderr = proc.communicate()
    video_only = build / target_video_name
    if proc.returncode != 0 or not video_only.exists():
        raise RuntimeError(f"Render 3D gagal:\n{stderr[-1500:]}\n{stdout[-800:]}")

    if log_fn:
        log_fn("Menggabungkan audio narasi dengan video 3D...")

    out_mp4 = job_dir / out_filename
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(video_only),
            "-i", str(build / "voice.mp3"),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k",
            "-shortest",
            str(out_mp4),
        ],
        check=True,
    )
    return out_mp4

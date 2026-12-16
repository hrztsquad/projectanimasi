from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.config import BASE_DIR

EXPLAINER_DIR = BASE_DIR / "engines" / "explainer_3d" / "realistic-3d-explainers"


def _build_shot_html(
    *,
    title: str,
    accent_color: str,
    bg_color: str,
    width: int,
    height: int,
    duration_sec: float,
) -> str:
    """Create a self-contained Three.js shot.html compatible with engine/render.mjs."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<style>
  html, body {{ margin: 0; padding: 0; overflow: hidden; background: {bg_color}; }}
  canvas {{ display: block; width: {width}px; height: {height}px; }}
  #hud {{
    position: fixed; top: 32px; left: 36px; right: 36px;
    font-family: system-ui, -apple-system, sans-serif;
    color: #f8fafc; pointer-events: none;
  }}
  #hud .badge {{
    display: inline-block; font-size: 14px; font-weight: 700;
    letter-spacing: 1.5px; text-transform: uppercase;
    color: {accent_color}; margin-bottom: 6px;
  }}
  #hud h1 {{
    margin: 0; font-size: 28px; font-weight: 800; line-height: 1.2;
    text-shadow: 0 2px 12px rgba(0,0,0,0.65);
  }}
</style>
</head>
<body>
<div id="hud">
  <div class="badge">UINSUKU.CLOUD // MESINVIDEO 3D</div>
  <h1>{title}</h1>
</div>
<script type="module">
import * as THREE from './node_modules/three/build/three.module.js';

const W = {width}, H = {height}, DURATION = {round(duration_sec, 3)};
const renderer = new THREE.WebGLRenderer({{ antialias: true, preserveDrawingBuffer: true }});
renderer.setSize(W, H);
renderer.setPixelRatio(1);
renderer.shadowMap.enabled = true;
document.body.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color('{bg_color}');
scene.fog = new THREE.FogExp2('{bg_color}', 0.045);

const camera = new THREE.PerspectiveCamera(45, W / H, 0.1, 100);
camera.position.set(0, 2.8, 9.5);

const ambient = new THREE.AmbientLight(0xffffff, 0.65);
scene.add(ambient);

const keyLight = new THREE.DirectionalLight('{accent_color}', 2.2);
keyLight.position.set(5, 8, 6);
keyLight.castShadow = true;
scene.add(keyLight);

const rimLight = new THREE.PointLight(0xffffff, 1.5, 30);
rimLight.position.set(-5, 4, -4);
scene.add(rimLight);

// Grid floor
const grid = new THREE.GridHelper(30, 30, '{accent_color}', 0x1e293b);
grid.position.y = -2.2;
scene.add(grid);

// Central kinetic 3D assembly
const group = new THREE.Group();
scene.add(group);

const coreGeo = new THREE.IcosahedronGeometry(1.45, 1);
const coreMat = new THREE.MeshStandardMaterial({{
  color: '{accent_color}', metalness: 0.55, roughness: 0.25, wireframe: false
}});
const core = new THREE.Mesh(coreGeo, coreMat);
group.add(core);

const ringGeo = new THREE.TorusGeometry(2.4, 0.08, 16, 80);
const ringMat = new THREE.MeshStandardMaterial({{
  color: 0xe2e8f0, metalness: 0.7, roughness: 0.2
}});
const ring1 = new THREE.Mesh(ringGeo, ringMat);
ring1.rotation.x = Math.PI / 3;
group.add(ring1);

const ring2 = new THREE.Mesh(ringGeo, ringMat);
ring2.rotation.y = Math.PI / 3;
group.add(ring2);

// Orbiting nodes
const nodes = [];
const nodeGeo = new THREE.SphereGeometry(0.22, 24, 24);
const nodeMat = new THREE.MeshStandardMaterial({{ color: 0xffffff, emissive: '{accent_color}', emissiveIntensity: 0.5 }});
for (let i = 0; i < 6; i++) {{
  const m = new THREE.Mesh(nodeGeo, nodeMat);
  group.add(m);
  nodes.push(m);
}}

window.__SCENE = {{
  duration: DURATION,
  renderAt(t) {{
    const p = Math.min(1, Math.max(0, t / Math.max(0.01, DURATION)));
    core.rotation.y = t * 0.65;
    core.rotation.x = Math.sin(t * 0.5) * 0.3;
    ring1.rotation.z = t * 0.8;
    ring2.rotation.x = -t * 0.6;
    nodes.forEach((n, idx) => {{
      const a = t * 0.9 + (idx * Math.PI * 2) / nodes.length;
      n.position.set(Math.cos(a) * 3.1, Math.sin(a * 1.5) * 0.9, Math.sin(a) * 3.1);
    }});
    // Cinematic dolly-in & gentle orbit
    const angle = (p - 0.5) * 0.6;
    const dist = 9.5 - p * 2.2;
    camera.position.set(Math.sin(angle) * dist, 2.4 - p * 0.6, Math.cos(angle) * dist);
    camera.lookAt(0, 0, 0);
    renderer.render(scene, camera);
  }}
}};
window.__SCENE.renderAt(0);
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
    log_fn=None,
) -> Path:
    proj = job_dir / "render_3d"
    build = proj / "build"
    if proj.exists():
        shutil.rmtree(proj)
    build.mkdir(parents=True, exist_ok=True)

    engine_dir = EXPLAINER_DIR / "engine"
    node_modules = engine_dir / "node_modules"
    if not node_modules.exists():
        raise RuntimeError(
            "Node dependencies untuk 3D Explainer belum terpasang. "
            f"Jalankan: cd {engine_dir} && npm install"
        )

    # Symlink node_modules into proj so shot.html resolves ./node_modules/three
    (proj / "node_modules").symlink_to(node_modules)

    shutil.copy2(voice_mp3, build / "voice.mp3")

    lines = plan.get("lines", [])
    (proj / "script.txt").write_text("\n".join(lines), encoding="utf-8")

    # Build words.json expected by engine/render.mjs
    words_payload = {
        "duration": round(duration_sec, 3),
        "lines": lines,
        "words": words,
    }
    (build / "words.json").write_text(json.dumps(words_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    w, h = (1080, 1920) if aspect_ratio == "9:16" else (1280, 720)
    shot_html = _build_shot_html(
        title=plan.get("title", "3D Explainer"),
        accent_color=plan.get("accent_color", "#38bdf8"),
        bg_color=plan.get("bg_color", "#0b1120"),
        width=w,
        height=h,
        duration_sec=duration_sec,
    )
    (proj / "shot.html").write_text(shot_html, encoding="utf-8")

    out_mp4 = job_dir / "final_output.mp4"
    render_mjs = engine_dir / "render.mjs"
    if not render_mjs.exists():
        raise RuntimeError(f"Tidak ditemukan {render_mjs}")

    if log_fn:
        log_fn("Merender animasi 3D Three.js via headless browser + FFmpeg...")

    proc = subprocess.run(
        ["node", str(render_mjs), str(proj), "--out", str(out_mp4)],
        cwd=str(engine_dir),
        capture_output=True,
        text=True,
        env={**os.environ},
    )
    if proc.returncode != 0 or not out_mp4.exists():
        raise RuntimeError(f"Render 3D gagal:\n{proc.stderr[-1500:]}\n{proc.stdout[-800:]}")

    return out_mp4

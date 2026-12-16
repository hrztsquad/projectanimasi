from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from app.config import BASE_DIR, settings
from app.services.renderer_3d import EXPLAINER_DIR, _build_shot_html, _ensure_render_mjs_sandbox_flag, _find_browser
from app.services.renderer_storyboard import _draw_scene_card, _hex_to_rgb, fetch_ai_image

STYLE_3D_PRESETS: dict[str, str] = {
    "viral_stickman_3d": """
const matBody = new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.35 });
const matHead = new THREE.MeshStandardMaterial({ color: 0xfacc15, roughness: 0.3 });
const head = new THREE.Mesh(new THREE.SphereGeometry(0.55, 24, 24), matHead); head.position.y = 1.65;
const torso = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.16, 1.4, 16), matBody); torso.position.y = 0.55;
const armL = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 1.1, 12), matBody); armL.position.set(-0.6, 0.8, 0); armL.rotation.z = 0.6;
const armR = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 1.1, 12), matBody); armR.position.set(0.6, 0.9, 0); armR.rotation.z = -0.8;
const legL = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 1.2, 12), matBody); legL.position.set(-0.3, -0.65, 0); legL.rotation.z = -0.15;
const legR = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.11, 1.2, 12), matBody); legR.position.set(0.3, -0.65, 0); legR.rotation.z = 0.15;
heroGroup.add(head, torso, armL, armR, legL, legR);
return (t) => { heroGroup.rotation.y = t * 0.6; };
""",
    "viral_roblox_story": """
const head = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.5, 0.8, 20), new THREE.MeshStandardMaterial({ color: 0xfacc15 })); head.position.y = 1.5;
const torso = new THREE.Mesh(new THREE.BoxGeometry(1.3, 1.4, 0.7), new THREE.MeshStandardMaterial({ color: 0x3b82f6 })); torso.position.y = 0.35;
const armL = new THREE.Mesh(new THREE.BoxGeometry(0.45, 1.3, 0.5), new THREE.MeshStandardMaterial({ color: 0xfacc15 })); armL.position.set(-0.95, 0.35, 0);
const armR = new THREE.Mesh(new THREE.BoxGeometry(0.45, 1.3, 0.5), new THREE.MeshStandardMaterial({ color: 0xfacc15 })); armR.position.set(0.95, 0.45, 0.2); armR.rotation.x = -0.5;
const legL = new THREE.Mesh(new THREE.BoxGeometry(0.58, 1.2, 0.6), new THREE.MeshStandardMaterial({ color: 0x22c55e })); legL.position.set(-0.35, -0.95, 0);
const legR = new THREE.Mesh(new THREE.BoxGeometry(0.58, 1.2, 0.6), new THREE.MeshStandardMaterial({ color: 0x22c55e })); legR.position.set(0.35, -0.95, 0);
heroGroup.add(head, torso, armL, armR, legL, legR);
return (t) => { heroGroup.rotation.y = Math.sin(t) * 0.5; };
""",
    "viral_vox_netflix": """
const board = new THREE.Mesh(new THREE.BoxGeometry(6.5, 0.18, 4.0), new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.6 })); board.position.y = -1.2;
heroGroup.add(board);
const heights = [1.0, 1.8, 2.7, 1.5, 3.2];
heights.forEach((h, i) => {
  const bar = new THREE.Mesh(new THREE.BoxGeometry(0.65, h, 0.65), new THREE.MeshStandardMaterial({ color: i === 4 ? 0xef4444 : 0x94a3b8, roughness: 0.3 }));
  bar.position.set(-2.2 + i * 1.1, -1.1 + h / 2, 0);
  heroGroup.add(bar);
});
return (t) => { heroGroup.rotation.y = -0.25 + Math.sin(t * 0.5) * 0.2; };
""",
    "viral_pixel_3d": """
const colors = [0x22d3ee, 0x38bdf8, 0xfacc15, 0xf472b6, 0x34d399];
for (let x = -2; x <= 2; x++) {
  for (let y = 0; y <= 2; y++) {
    if ((x + y) % 2 === 0) {
      const c = new THREE.Mesh(new THREE.BoxGeometry(0.75, 0.75, 0.75), new THREE.MeshStandardMaterial({ color: colors[Math.abs(x + y) % colors.length] }));
      c.position.set(x * 0.85, y * 0.85 - 0.5, ((x * y) % 2) * 0.5);
      heroGroup.add(c);
    }
  }
}
return (t) => { heroGroup.rotation.y = t * 0.5; };
""",
    "viral_zack_explainer": """
const mat = new THREE.MeshStandardMaterial({ color: 0xf97316, metalness: 0.65, roughness: 0.25 });
const mat2 = new THREE.MeshStandardMaterial({ color: 0xe2e8f0, metalness: 0.8, roughness: 0.2 });
const gear1 = new THREE.Mesh(new THREE.TorusGeometry(1.5, 0.22, 12, 24), mat);
const gear2 = new THREE.Mesh(new THREE.TorusGeometry(0.9, 0.18, 12, 20), mat2); gear2.position.set(1.6, 0.6, 0.4); gear2.rotation.y = 0.6;
const core = new THREE.Mesh(new THREE.CylinderGeometry(0.4, 0.4, 2.2, 24), mat2); core.rotation.z = Math.PI / 2;
heroGroup.add(gear1, gear2, core);
return (t) => { gear1.rotation.z = t; gear2.rotation.z = -t * 1.4; };
""",
    "viral_fern_doc": """
scene.fog = new THREE.FogExp2(0x06080f, 0.08);
const matPillar = new THREE.MeshStandardMaterial({ color: 0x1e1b4b, roughness: 0.8 });
for (let i = -2; i <= 2; i++) {
  const p = new THREE.Mesh(new THREE.BoxGeometry(0.7, 3.8, 0.7), matPillar);
  p.position.set(i * 1.6, 0, -Math.abs(i) * 0.8);
  heroGroup.add(p);
}
const orb = new THREE.Mesh(new THREE.SphereGeometry(0.45, 24, 24), new THREE.MeshStandardMaterial({ color: 0xa855f7, emissive: 0xa855f7, emissiveIntensity: 0.8 }));
orb.position.set(0, 0.4, 1.2);
heroGroup.add(orb);
return (t) => { orb.position.y = 0.4 + Math.sin(t * 2) * 0.25; };
""",
}


def get_or_build_style_preview(style: dict[str, Any]) -> Path:
    cache_dir = settings.data_path / "style_previews"
    cache_dir.mkdir(parents=True, exist_ok=True)
    out_jpg = cache_dir / f"{style['id']}.jpg"
    if out_jpg.exists() and out_jpg.stat().st_size > 2000:
        return out_jpg

    mode = style.get("render_mode", "ai_storyboard")

    # 1. Real 2.5D Preview from horror_25d engine
    if mode == "25d_story":
        try:
            t_sec = "22.0" if style.get("lighting_default") == "A" else "370.0"
            tpl_dir = BASE_DIR / "engines" / "horror_25d" / "template"
            py_code = (
                f"import sys; sys.path.insert(0, {repr(str(tpl_dir))}); "
                "from PIL import Image; import render_video_25d as r; "
                f"arr = r.render_frame_25d({t_sec}); "
                f"Image.fromarray(arr).resize((854, 480)).save({repr(str(out_jpg))}, quality=88)"
            )
            proc = subprocess.run([sys.executable, "-c", py_code], cwd=str(tpl_dir), capture_output=True, timeout=25)
            if proc.returncode == 0 and out_jpg.exists():
                return out_jpg
        except Exception:
            pass

    # 2. Real 3D Three.js Preview via render.mjs --stills 1.5
    if mode == "3d_explainer":
        try:
            engine_dir = EXPLAINER_DIR / "engine"
            render_mjs = engine_dir / "render.mjs"
            if (engine_dir / "node_modules").exists() and render_mjs.exists():
                _ensure_render_mjs_sandbox_flag(render_mjs)
                proj = cache_dir / f"_tmp_{style['id']}"
                (proj / "build").mkdir(parents=True, exist_ok=True)
                (proj / "build" / "words.json").write_text('{"duration":3,"lines":["Contoh Preview Gaya 3D"],"words":[]}', encoding="utf-8")
                setup_code = STYLE_3D_PRESETS.get(style["id"], "")
                shot_html = _build_shot_html(
                    title=style["name"],
                    watermark_text="uinsuku.cloud",
                    accent_color=style.get("accent_color", "#38bdf8"),
                    bg_color=style.get("bg_color", "#0b1120"),
                    width=854,
                    height=480,
                    duration_sec=3.0,
                    threejs_setup_code=setup_code,
                    fps=12,
                )
                (proj / "shot.html").write_text(shot_html, encoding="utf-8")
                import os
                env = {**os.environ}
                br = _find_browser()
                if br:
                    env["R3D_BROWSER"] = br
                proc = subprocess.run(
                    ["node", str(render_mjs), str(proj), "--stills", "1.5"],
                    cwd=str(engine_dir),
                    capture_output=True,
                    timeout=35,
                    env=env,
                )
                still = proj / "build" / "still_1.50.jpg"
                if proc.returncode == 0 and still.exists():
                    shutil.copy2(still, out_jpg)
                    shutil.rmtree(proj, ignore_errors=True)
                    return out_jpg
                shutil.rmtree(proj, ignore_errors=True)
        except Exception:
            pass

    # 3. AI Illustration Preview (Pollinations.ai) with Pillow fallback
    ai_bg = fetch_ai_image(f"{style['name']}, {style.get('description', '')}", 854, 480, seed=abs(hash(style["id"])) % 9999)
    img = _draw_scene_card(
        idx=0,
        total=1,
        text="Contoh tampilan subtitle & visual adegan untuk style ini.",
        title=style["name"],
        visual_cue=style.get("description", "")[:80],
        accent_rgb=_hex_to_rgb(style.get("accent_color", "#38bdf8")),
        bg_rgb=_hex_to_rgb(style.get("bg_color", "#0b1120"), (11, 17, 32)),
        watermark_text="uinsuku.cloud",
        width=854,
        height=480,
        ai_bg=ai_bg,
    )
    img.save(out_jpg, quality=88)
    return out_jpg

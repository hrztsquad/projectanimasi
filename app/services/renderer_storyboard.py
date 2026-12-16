from __future__ import annotations

import math
import random
import subprocess
import textwrap
from pathlib import Path
from typing import Any, Callable, Optional

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.config import BASE_DIR

HORROR_ASSETS = BASE_DIR / "engines" / "horror_25d" / "template" / "assets"


def _hex_to_rgb(hex_color: str, default: tuple[int, int, int] = (56, 189, 248)) -> tuple[int, int, int]:
    h = (hex_color or "").strip().lstrip("#")
    if len(h) == 6:
        try:
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
        except ValueError:
            pass
    return default


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _draw_scene_card(
    *,
    idx: int,
    total: int,
    text: str,
    title: str,
    visual_cue: str,
    accent_rgb: tuple[int, int, int],
    bg_rgb: tuple[int, int, int],
    watermark_text: str,
    width: int,
    height: int,
) -> Image.Image:
    rng = random.Random(idx * 997 + len(text))
    img = Image.new("RGB", (width, height), bg_rgb)
    draw = ImageDraw.Draw(img, "RGBA")

    # Atmospheric gradient bands
    for y in range(0, height, 6):
        ratio = y / max(1, height)
        r = int(bg_rgb[0] * (1 - ratio * 0.45) + accent_rgb[0] * ratio * 0.22)
        g = int(bg_rgb[1] * (1 - ratio * 0.45) + accent_rgb[1] * ratio * 0.22)
        b = int(bg_rgb[2] * (1 - ratio * 0.45) + accent_rgb[2] * ratio * 0.22)
        draw.rectangle([(0, y), (width, y + 6)], fill=(max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)), 255))

    # Varied procedural scene motifs per segment index
    motif = idx % 5
    if motif == 0:
        # Spotlight / radial glow + horizon pillars
        cx = int(width * rng.uniform(0.3, 0.7))
        cy = int(height * 0.38)
        for rad in range(int(width * 0.42), 20, -28):
            alpha = int(28 * (1 - rad / (width * 0.45)))
            draw.ellipse([(cx - rad, cy - rad), (cx + rad, cy + rad)], fill=(*accent_rgb, max(4, alpha)))
        for p in range(6):
            px = int(width * (0.1 + p * 0.16))
            ph = int(height * rng.uniform(0.28, 0.52))
            draw.rectangle([(px, height - ph), (px + int(width * 0.05), height)], fill=(12, 16, 28, 210))
    elif motif == 1:
        # Vox / Data Infografis bars & grid
        for gx in range(0, width, max(40, width // 16)):
            draw.line([(gx, 0), (gx, height)], fill=(*accent_rgb, 24), width=1)
        for gy in range(0, height, max(40, height // 10)):
            draw.line([(0, gy), (width, gy)], fill=(*accent_rgb, 24), width=1)
        bar_w = int(width * 0.07)
        for b_i in range(5):
            bx = int(width * (0.18 + b_i * 0.15))
            bh = int(height * rng.uniform(0.18, 0.48))
            by = int(height * 0.68) - bh
            draw.rounded_rectangle([(bx, by), (bx + bar_w, int(height * 0.68))], radius=8, fill=(*accent_rgb, 140))
    elif motif == 2:
        # Cinematic diagonal light beams + particles
        for _ in range(4):
            x0 = rng.randint(-100, width)
            draw.polygon([(x0, 0), (x0 + 140, 0), (x0 + 360, height), (x0 + 180, height)], fill=(*accent_rgb, 26))
        for _ in range(32):
            px, py = rng.randint(0, width), rng.randint(0, int(height * 0.75))
            pr = rng.randint(2, 7)
            draw.ellipse([(px - pr, py - pr), (px + pr, py + pr)], fill=(255, 255, 255, rng.randint(40, 140)))
    elif motif == 3:
        # Concentric radar / wave rings
        cx, cy = width // 2, int(height * 0.42)
        for r in range(60, int(min(width, height) * 0.48), 46):
            draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], outline=(*accent_rgb, 95), width=3)
    else:
        # Layered mountain / silhouette waves
        for layer in range(3):
            pts = [(0, height)]
            base_y = int(height * (0.48 + layer * 0.11))
            for x in range(0, width + 40, 40):
                y = base_y + int(math.sin(x * 0.012 + idx + layer) * 35)
                pts.append((x, y))
            pts.append((width, height))
            shade = 16 + layer * 10
            draw.polygon(pts, fill=(shade, shade + 6, shade + 18, 220))

    img = img.filter(ImageFilter.GaussianBlur(radius=0.6))
    draw = ImageDraw.Draw(img, "RGBA")

    f_badge = _load_font(max(16, int(width * 0.016)), bold=True)
    f_cue = _load_font(max(20, int(width * 0.024)), bold=True)
    f_sub = _load_font(max(24, int(min(width, height) * 0.042)), bold=True)

    # Top header bar
    draw.rectangle([(0, 0), (width, int(height * 0.11))], fill=(5, 8, 16, 170))
    draw.text((int(width * 0.04), int(height * 0.032)), f"{title.upper()}  •  ADEGAN {idx + 1}/{total}", font=f_badge, fill=(*accent_rgb, 240))
    if watermark_text:
        bbox = draw.textbbox((0, 0), watermark_text, font=f_badge)
        tw = bbox[2] - bbox[0]
        draw.text((width - tw - int(width * 0.04), int(height * 0.032)), watermark_text, font=f_badge, fill=(255, 255, 255, 140))

    # Visual cue center card
    if visual_cue:
        wrapped_cue = textwrap.fill(visual_cue, width=38 if width > height else 24)
        cb = draw.multiline_textbbox((0, 0), wrapped_cue, font=f_cue, align="center")
        cw, ch = cb[2] - cb[0], cb[3] - cb[1]
        cx, cy = (width - cw) // 2, int(height * 0.36) - ch // 2
        pad = 24
        draw.rounded_rectangle([(cx - pad, cy - pad), (cx + cw + pad, cy + ch + pad)], radius=14, fill=(10, 15, 28, 175), outline=(*accent_rgb, 180), width=2)
        draw.multiline_text((cx, cy), wrapped_cue, font=f_cue, fill=(241, 245, 249, 255), align="center")

    # Bottom subtitle box
    wrapped_sub = textwrap.fill(text, width=44 if width > height else 26)
    sb = draw.multiline_textbbox((0, 0), wrapped_sub, font=f_sub, align="center")
    sw, sh = sb[2] - sb[0], sb[3] - sb[1]
    sx = (width - sw) // 2
    sy = int(height * 0.80) - sh // 2
    draw.rounded_rectangle([(sx - 24, sy - 14), (sx + sw + 24, sy + sh + 16)], radius=12, fill=(0, 0, 0, 195))
    draw.multiline_text((sx, sy), wrapped_sub, font=f_sub, fill=(255, 255, 255, 255), align="center")

    return img


def generate_episode_preview_jpg(
    *,
    lines: list[str],
    title: str,
    accent_color: str,
    bg_color: str,
    watermark_text: str,
    out_jpg: Path,
) -> Path:
    """Create a 2x2 storyboard preview image for user review before full render."""
    accent_rgb = _hex_to_rgb(accent_color)
    bg_rgb = _hex_to_rgb(bg_color, (11, 17, 32))
    sample_indices = [0, max(0, len(lines) // 3), max(0, (2 * len(lines)) // 3), max(0, len(lines) - 1)]
    seen = []
    for i in sample_indices:
        if i not in seen:
            seen.append(i)
    while len(seen) < 4 and len(seen) < len(lines):
        seen.append(len(seen))

    tiles = []
    for idx in seen[:4]:
        ln = lines[idx] if idx < len(lines) else title
        tiles.append(
            _draw_scene_card(
                idx=idx,
                total=max(1, len(lines)),
                text=ln,
                title=title,
                visual_cue=ln[:90],
                accent_rgb=accent_rgb,
                bg_rgb=bg_rgb,
                watermark_text=watermark_text,
                width=640,
                height=360,
            )
        )
    while len(tiles) < 4:
        tiles.append(tiles[-1])

    grid = Image.new("RGB", (1280, 720), bg_rgb)
    grid.paste(tiles[0], (0, 0))
    grid.paste(tiles[1], (640, 0))
    grid.paste(tiles[2], (0, 360))
    grid.paste(tiles[3], (640, 360))
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    grid.save(out_jpg, quality=88)
    return out_jpg


def generate_thumbnail_jpg(
    *,
    title: str,
    episode_label: str,
    accent_color: str,
    bg_color: str,
    out_jpg: Path,
) -> Path:
    """Create a 1280x720 high-contrast YouTube thumbnail."""
    accent_rgb = _hex_to_rgb(accent_color)
    bg_rgb = _hex_to_rgb(bg_color, (11, 17, 32))
    img = _draw_scene_card(
        idx=0,
        total=1,
        text="",
        title=episode_label,
        visual_cue="",
        accent_rgb=accent_rgb,
        bg_rgb=bg_rgb,
        watermark_text="",
        width=1280,
        height=720,
    )
    draw = ImageDraw.Draw(img, "RGBA")
    f_big = _load_font(64, bold=True)
    f_ep = _load_font(28, bold=True)

    draw.rounded_rectangle([(64, 72), (340, 128)], radius=10, fill=(*accent_rgb, 240))
    draw.text((84, 84), episode_label.upper(), font=f_ep, fill=(8, 16, 30, 255))

    wrapped = textwrap.fill(title.upper(), width=20)
    draw.multiline_text((68, 184), wrapped, font=f_big, fill=(0, 0, 0, 220))
    draw.multiline_text((64, 180), wrapped, font=f_big, fill=(255, 255, 255, 255))

    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_jpg, quality=92)
    return out_jpg


def mix_voice_with_bgm(voice_mp3: Path, bgm_style: str, out_m4a: Path) -> None:
    amb = HORROR_ASSETS / "sfx_0.mp3"
    if bgm_style == "none":
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(voice_mp3), "-c:a", "aac", "-b:a", "192k", str(out_m4a)],
            check=True,
        )
        return

    if bgm_style in ("horror", "auto") and amb.exists():
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(voice_mp3),
                "-stream_loop", "-1", "-i", str(amb),
                "-filter_complex",
                "[1:a]volume=0.14[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-16:TP=-1.5:LRA=11[out]",
                "-map", "[out]", "-c:a", "aac", "-b:a", "192k", str(out_m4a),
            ],
            check=True,
        )
        return

    # Procedural ambient pad for documentary / epic / chill
    freq = {"documentary": 110, "epic": 146, "chill": 174}.get(bgm_style, 130)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-i", str(voice_mp3),
            "-f", "lavfi", "-i", f"sine=frequency={freq}:sample_rate=44100",
            "-filter_complex",
            "[1:a]volume=0.05,lowpass=f=400[bg];[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-16:TP=-1.5:LRA=11[out]",
            "-map", "[out]", "-c:a", "aac", "-b:a", "192k", str(out_m4a),
        ],
        check=True,
    )


def render_storyboard_video(
    *,
    job_dir: Path,
    title: str,
    lines: list[str],
    voice_mp3: Path,
    duration_sec: float,
    aspect_ratio: str,
    accent_color: str,
    bg_color: str,
    watermark_text: str,
    bgm_style: str = "auto",
    is_draft: bool = True,
    out_filename: str = "final_output.mp4",
    log_fn=None,
    register_proc: Optional[Callable[[subprocess.Popen], None]] = None,
) -> Path:
    work = job_dir / f"render_sb_{Path(out_filename).stem}"
    work.mkdir(parents=True, exist_ok=True)

    w, h = (1080, 1920) if aspect_ratio == "9:16" else (1280, 720)
    if is_draft:
        w, h = (540, 960) if aspect_ratio == "9:16" else (854, 480)
    fps = 15 if is_draft else 24

    accent_rgb = _hex_to_rgb(accent_color)
    bg_rgb = _hex_to_rgb(bg_color, (9, 13, 22))

    # Group lines into visual scenes (~1 line per scene, or paired if very many)
    n = max(1, len(lines))
    seg_dur = max(1.5, duration_sec / n)
    if log_fn:
        log_fn(f"Menyiapkan {n} adegan visual AI Storyboard ({w}x{h} @ {fps}fps)...")

    concat_lines = []
    for idx, ln in enumerate(lines):
        img = _draw_scene_card(
            idx=idx,
            total=n,
            text=ln,
            title=title,
            visual_cue=ln[:85],
            accent_rgb=accent_rgb,
            bg_rgb=bg_rgb,
            watermark_text=watermark_text,
            width=w,
            height=h,
        )
        png_path = work / f"scene_{idx:04d}.png"
        img.save(png_path)
        concat_lines.append(f"file '{png_path}'\nduration {seg_dur:.3f}")
    concat_lines.append(f"file '{work / f'scene_{n-1:04d}.png'}'")

    concat_file = work / "scenes.txt"
    concat_file.write_text("\n".join(concat_lines), encoding="utf-8")

    mixed_m4a = work / "mixed_audio.m4a"
    mix_voice_with_bgm(voice_mp3, bgm_style, mixed_m4a)

    out_mp4 = job_dir / out_filename
    preset = "ultrafast" if is_draft else "medium"
    crf = "25" if is_draft else "20"

    if log_fn:
        log_fn(f"Merender video AI Storyboard + BGM ({bgm_style}) ke MP4...")

    proc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_file),
            "-i", str(mixed_m4a),
            "-vf", f"fps={fps},format=yuv420p",
            "-c:v", "libx264", "-preset", preset, "-crf", crf,
            "-c:a", "copy", "-shortest",
            str(out_mp4),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if register_proc:
        register_proc(proc)
    _, stderr = proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"Render AI Storyboard gagal (code {proc.returncode}): {stderr[-800:]}")
    return out_mp4

import math
import os
import sys
import time
import subprocess
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from timeline import SUBTITLES, SCENES, TITLE_TEXT, TOTAL_DURATION

W, H = 1280, 720
FPS = 30
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")

# Brand Watermark (FJRX Niskala) — strategic inner-safe anti-crop placement
BRAND_PREFIX = "FJRX"
BRAND_SUFFIX = "Niskala"

# Windows Fonts
FONT_SERIF = r"C:\Windows\Fonts\georgia.ttf"
FONT_SERIF_ITALIC = r"C:\Windows\Fonts\georgiai.ttf"
FONT_SANS = r"C:\Windows\Fonts\calibrib.ttf"
if not os.path.exists(FONT_SANS):
    FONT_SANS = r"C:\Windows\Fonts\arialbd.ttf"
if not os.path.exists(FONT_SERIF_ITALIC):
    FONT_SERIF_ITALIC = FONT_SERIF

F_TITLE = ImageFont.truetype(FONT_SERIF, 18)
F_SPEAKER = ImageFont.truetype(FONT_SERIF, 14)
F_SUB = ImageFont.truetype(FONT_SANS, 27)
F_WM_BOLD = ImageFont.truetype(FONT_SANS, 19)
F_WM_SERIF = ImageFont.truetype(FONT_SERIF_ITALIC, 19)
F_TAMAT = ImageFont.truetype(FONT_SERIF, 54)

# Preserved v1 Kelir Malam lighting palettes + v2 2.5D rim-light & volume colors
PALETTES = {
    "A": {  # Warm Kelir Amber
        "core": np.array([232, 184, 104], dtype=np.float32),
        "mid":  np.array([124, 84, 40], dtype=np.float32),
        "edge": np.array([12, 7, 3], dtype=np.float32),
        "far_sil": (60, 40, 19, 125),
        "mid_sil": (24, 15, 8, 225),
        "fg_sil":  (9, 5, 2, 255),
        "char_lit": np.array([42, 28, 15], dtype=np.float32),
        "char_dark": np.array([9, 5, 2], dtype=np.float32),
        "rim_col": np.array([245, 198, 118], dtype=np.float32),
        "ray_col": (245, 205, 130),
        "ray_alpha": 0.14,
        "mist_col": (210, 170, 110),
        "dust_col": (245, 222, 179),
    },
    "B": {  # Deep Pitch Night
        "core": np.array([68, 52, 34], dtype=np.float32),
        "mid":  np.array([25, 19, 13], dtype=np.float32),
        "edge": np.array([4, 3, 2], dtype=np.float32),
        "far_sil": (20, 15, 11, 135),
        "mid_sil": (11, 8, 5, 235),
        "fg_sil":  (6, 4, 2, 255),
        "char_lit": np.array([30, 24, 18], dtype=np.float32),
        "char_dark": np.array([6, 4, 2], dtype=np.float32),
        "rim_col": np.array([185, 168, 142], dtype=np.float32),
        "ray_col": (155, 135, 105),
        "ray_alpha": 0.08,
        "mist_col": (135, 125, 110),
        "dust_col": (195, 182, 162),
    },
    "C": {  # Desaturated Cold Ash (Dread / Realization)
        "core": np.array([154, 150, 142], dtype=np.float32),
        "mid":  np.array([72, 70, 66], dtype=np.float32),
        "edge": np.array([10, 10, 10], dtype=np.float32),
        "far_sil": (54, 53, 50, 130),
        "mid_sil": (24, 24, 23, 230),
        "fg_sil":  (10, 10, 9, 255),
        "char_lit": np.array([38, 38, 36], dtype=np.float32),
        "char_dark": np.array([9, 9, 9], dtype=np.float32),
        "rim_col": np.array([205, 212, 218], dtype=np.float32),
        "ray_col": (195, 194, 190),
        "ray_alpha": 0.11,
        "mist_col": (175, 178, 182),
        "dust_col": (212, 212, 210),
    },
    "D": {  # Warm House / Lamp Climax
        "core": np.array([248, 202, 118], dtype=np.float32),
        "mid":  np.array([148, 94, 38], dtype=np.float32),
        "edge": np.array([14, 8, 3], dtype=np.float32),
        "far_sil": (74, 48, 20, 125),
        "mid_sil": (24, 14, 7, 230),
        "fg_sil":  (8, 5, 2, 255),
        "char_lit": np.array([50, 32, 16], dtype=np.float32),
        "char_dark": np.array([9, 5, 2], dtype=np.float32),
        "rim_col": np.array([255, 212, 130], dtype=np.float32),
        "ray_col": (255, 215, 140),
        "ray_alpha": 0.16,
        "mist_col": (230, 180, 110),
        "dust_col": (255, 230, 175),
    },
}

# Precomputed grids
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)
NX = (XX - W * 0.5) / (W * 0.5)
NY = (YY - H * 0.44) / (H * 0.56)
RAD_DIST = np.sqrt(NX * NX * 0.85 + NY * NY)

# Preserved heavy radial vignette (~0.216 corner/center ratio) + subtitle dark floor
VIGNETTE = np.clip(1.0 - 0.72 * (RAD_DIST ** 1.75), 0.12, 1.0)
BOT_GRAD = np.clip((YY - H * 0.80) / (H * 0.20), 0.0, 1.0)
VIGNETTE = VIGNETTE * (1.0 - 0.80 * (BOT_GRAD ** 1.35))
VIGNETTE_3 = VIGNETTE[:, :, None]

RNG = np.random.default_rng(1998)
GRAIN = (RNG.normal(0.0, 3.8, (H, W, 1))).astype(np.float32)

# Diagonal volumetric god rays (~27 deg)
SLANT = XX * 0.89 - YY * 0.45
GOD_RAYS = (
    0.45 * np.sin(SLANT * 0.017 + 0.5)
    + 0.35 * np.sin(SLANT * 0.031 + 2.1)
    + 0.20 * np.sin(SLANT * 0.053 + 1.0)
)
GOD_RAYS = (np.clip(GOD_RAYS, 0.0, 1.0) ** 2.2) * np.clip(1.15 - (YY / H) * 0.85, 0.0, 1.0)

# Fine drifting dust motes
NUM_DUST = 28
DUST_X0 = RNG.uniform(60, W - 60, NUM_DUST)
DUST_Y0 = RNG.uniform(40, H * 0.82, NUM_DUST)
DUST_VX = RNG.uniform(3.0, 10.0, NUM_DUST)
DUST_VY = RNG.uniform(-6.0, -1.5, NUM_DUST)
DUST_R  = RNG.uniform(0.9, 1.8, NUM_DUST)
DUST_PH = RNG.uniform(0, 2 * math.pi, NUM_DUST)

# Volumetric mist texture (tileable horizontal bands)
_mist_low = RNG.uniform(0.0, 1.0, (24, 64)).astype(np.float32)
MIST_TEX = cv2.resize(_mist_low, (W, H), interpolation=cv2.INTER_CUBIC)
MIST_TEX = cv2.GaussianBlur(MIST_TEX, (0, 0), 22)
MIST_TEX = np.clip((MIST_TEX - 0.38) * 2.1, 0.0, 1.0)

# Load terrifying custom WHITE upside-down female ghost art
GHOST_VALAK_CLOSEUP = None
GHOST_SIDE_FULL_RGBA = None
GHOST_SIDE_FACE_RGBA = None

_gvc_path = os.path.join(ASSETS_DIR, "ghost_valak_closeup.jpg")
if os.path.exists(_gvc_path):
    GHOST_VALAK_CLOSEUP = Image.open(_gvc_path).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)

_gsf_path = os.path.join(ASSETS_DIR, "ghost_side_full.jpg")
if os.path.exists(_gsf_path):
    _gsf_rgb = Image.open(_gsf_path).convert("RGB").resize((W, H), Image.Resampling.LANCZOS)
    _arr = np.asarray(_gsf_rgb, dtype=np.float32)
    _luma = 0.299 * _arr[:, :, 0] + 0.587 * _arr[:, :, 1] + 0.114 * _arr[:, :, 2]
    _alpha = np.clip((_luma - 10.0) / 36.0, 0.0, 1.0)
    _hx_c, _hx_r = W * 0.245, W * 0.135
    _hy_t, _hy_b = H * 0.20, H * 0.96
    _fx = np.clip(1.0 - (np.abs(XX - _hx_c) / _hx_r) ** 2.6, 0.0, 1.0)
    _fy = np.clip((YY - _hy_t) / (H * 0.08), 0.0, 1.0) * np.clip((_hy_b - YY) / (H * 0.14), 0.0, 1.0)
    _hair_keep = _fx * _fy * 0.94
    _alpha = np.maximum(_alpha, _hair_keep)
    _edge_lr = np.clip(XX / (W * 0.14), 0.0, 1.0) * np.clip((W - 1 - XX) / (W * 0.12), 0.0, 1.0)
    _alpha = _alpha * np.where(YY < H * 0.24, _edge_lr, 1.0)
    _rgba = np.dstack([_arr.astype(np.uint8), (_alpha * 255.0).astype(np.uint8)])
    GHOST_SIDE_FULL_RGBA = Image.fromarray(_rgba)

    # Fix #10 (06:09 staredown): 100% ink-wash illustrated hanging corpse (head + straight neck + tattered white torso)
    # from ghost_side_full.jpg — ZERO plain-2D polygons! Fill external silhouette so zero interior holes appear in dark hair/eyes,
    # mask out old downward hair & lower arms before vertical flip, then rotate +75 deg COUNTER-CLOCKWISE to meet Aji eye-to-eye!
    _crop_box = (int(W * 0.197), int(H * 0.195), int(W * 0.655), int(H * 0.560))
    _rgb_crop = np.asarray(_gsf_rgb.crop(_crop_box), dtype=np.float32)
    _fh, _fw = _rgb_crop.shape[:2]
    _fy_g, _fx_g = np.mgrid[0:_fh, 0:_fw].astype(np.float32)
    _luma_c = 0.299 * _rgb_crop[:, :, 0] + 0.587 * _rgb_crop[:, :, 1] + 0.114 * _rgb_crop[:, :, 2]
    # Keep 100% solid opaque interior (zero holes in black hair/neck/hollow eye!) while cleanly keying pure-black BG
    _fg_bin = (_luma_c > 15.0).astype(np.uint8) * 255
    _k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))
    _fg_closed = cv2.morphologyEx(_fg_bin, cv2.MORPH_CLOSE, _k_close)
    _cnts, _ = cv2.findContours(_fg_closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    _fg_filled = np.zeros_like(_fg_closed)
    cv2.drawContours(_fg_filled, _cnts, -1, 255, thickness=cv2.FILLED)
    _fg_soft = cv2.GaussianBlur(_fg_filled.astype(np.float32) / 255.0, (0, 0), 1.4)
    _alpha_c = np.maximum(np.clip((_luma_c - 10.0) / 34.0, 0.0, 1.0), _fg_soft)
    # Remove stray whisker left of forehead (top-left), old downward hair below chin, and lower arm cuff
    _keep_brow_wisp = 1.0 - np.clip((0.065 * _fw - _fx_g) / 14.0, 0.0, 1.0) * np.clip((0.40 * _fh - _fy_g) / 16.0, 0.0, 1.0)
    _keep_chin_hair = 1.0 - np.clip((0.265 * _fw - _fx_g) / 18.0, 0.0, 1.0) * np.clip((_fy_g - 0.67 * _fh) / 18.0, 0.0, 1.0)
    _keep_lower_arm = 1.0 - np.clip((0.54 * _fw - _fx_g) / 24.0, 0.0, 1.0) * np.clip((_fy_g - 0.75 * _fh) / 20.0, 0.0, 1.0)
    _edge_feath = (
        np.clip(_fx_g / 10.0, 0.0, 1.0)
        * np.clip((_fw - 1 - _fx_g) / 28.0, 0.0, 1.0)
        * np.clip(_fy_g / 14.0, 0.0, 1.0)
        * np.clip((_fh - 1 - _fy_g) / 20.0, 0.0, 1.0)
    )
    _alpha_c = np.clip(_alpha_c * _keep_brow_wisp * _keep_chin_hair * _keep_lower_arm * _edge_feath, 0.0, 1.0)
    _corpse_rgba = Image.fromarray(np.dstack([_rgb_crop.astype(np.uint8), (_alpha_c * 255.0).astype(np.uint8)]))
    _corpse_flipped = _corpse_rgba.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    _sc = 1.54
    _corpse_scaled = _corpse_flipped.resize((int(_fw * _sc), int(_fh * _sc)), Image.Resampling.LANCZOS)
    # Positive angle in PIL is COUNTER-CLOCKWISE: +75 deg swings torso straight UP & face DOWN-LEFT to meet Aji!
    GHOST_SIDE_FACE_RGBA = _corpse_scaled.rotate(75, resample=Image.Resampling.BICUBIC, expand=True)

    # Also prepare a crisp mini inverted LEFT-facing ink-wash head (66x60) for 05:57 full-body shot so both match 1:1!
    _mini_crop = GHOST_SIDE_FULL_RGBA.crop((int(W * 0.165), int(H * 0.205), int(W * 0.305), int(H * 0.395))).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    _ma = np.asarray(_mini_crop, dtype=np.float32)
    _mh, _mw = _ma.shape[:2]
    _my_g, _mx_g = np.mgrid[0:_mh, 0:_mw].astype(np.float32)
    _m_feath = (
        np.clip(_mx_g / 12.0, 0.0, 1.0)
        * np.clip((_mw - 1 - _mx_g) / 14.0, 0.0, 1.0)
        * np.clip(_my_g / 14.0, 0.0, 1.0)
        * np.clip((_mh - 1 - _my_g) / 12.0, 0.0, 1.0)
    )
    _ma[:, :, 3] *= _m_feath
    GHOST_MINI_HEAD_RGBA = Image.fromarray(_ma.astype(np.uint8)).resize((62, 56), Image.Resampling.LANCZOS)
else:
    GHOST_MINI_HEAD_RGBA = None


def make_kelir_bg(mode, light_cx=0.5, light_cy=0.40):
    pal = PALETTES[mode]
    nx = (XX - W * light_cx) / (W * 0.52)
    ny = (YY - H * light_cy) / (H * 0.58)
    d = np.sqrt(nx * nx * 0.85 + ny * ny)
    t1 = np.clip(d / 0.65, 0.0, 1.0)[:, :, None]
    t2 = np.clip((d - 0.55) / 0.85, 0.0, 1.0)[:, :, None]
    c = pal["core"] * (1.0 - t1) + pal["mid"] * t1
    c = c * (1.0 - t2) + pal["edge"] * t2
    c = c + GOD_RAYS[:, :, None] * pal["ray_alpha"] * np.array(pal["ray_col"], dtype=np.float32)
    return np.clip(c, 0, 255).astype(np.uint8)


def draw_perspective_ground(img_rgba, mode, kind="road", light_cx=0.5):
    """
    Draw a true 2.5D perspective floor/road/water plane receding from horizon (y=72%)
    down to foreground (y=96%), giving unmistakable 3D spatial depth.
    """
    d = ImageDraw.Draw(img_rgba)
    hor_y = int(H * 0.73)
    pal = PALETTES[mode]
    vp_x = int(W * light_cx)

    if kind == "wood_floor":
        # Perspective interior wooden floorboards converging toward vanishing point
        for y in range(hor_y, H):
            f = (y - hor_y) / max(1, (H - hor_y))
            c_base = pal["mid"] * (0.28 * (1.0 - f * 0.65)) + pal["edge"] * (0.72 + 0.25 * f)
            d.line([(0, y), (W, y)], fill=(int(c_base[0]), int(c_base[1]), int(c_base[2]), 255))
        # Converging perspective plank lines
        for i in range(-12, 13):
            x_far = vp_x + i * 58
            x_near = vp_x + i * 210
            d.line([(x_far, hor_y), (x_near, H)], fill=(8, 5, 2, 165), width=2)
            d.line([(x_far + 2, hor_y), (x_near + 3, H)], fill=(int(pal["rim_col"][0]), int(pal["rim_col"][1]), int(pal["rim_col"][2]), 32), width=1)
        # Baseboard molding separating back wall & perspective floor
        d.rectangle([0, hor_y - 6, W, hor_y + 4], fill=(10, 6, 3, 255))
        d.line([(0, hor_y - 6), (W, hor_y - 6)], fill=(int(pal["rim_col"][0]), int(pal["rim_col"][1]), int(pal["rim_col"][2]), 55), width=1)

    elif kind == "pond":
        # Reflective dark fish pond plane under pacilingan
        for y in range(hor_y, H):
            f = (y - hor_y) / max(1, (H - hor_y))
            c_base = pal["mid"] * (0.22 * (1.0 - f * 0.75)) + pal["edge"] * (0.78 + 0.2 * f)
            d.line([(0, y), (W, y)], fill=(int(c_base[0]), int(c_base[1]), int(c_base[2]), 255))
        # Perspective water shimmer bars widening toward foreground
        rng = np.random.default_rng(77)
        for i in range(28):
            f = (i / 28.0) ** 1.4
            ry = int(hor_y + 6 + f * (H - hor_y - 35))
            rw = int(35 + f * 150)
            rx = int(W * 0.5 + rng.uniform(-340, 340) * (0.5 + f))
            al = int(48 * (1.0 - f * 0.6))
            d.line([(rx - rw, ry), (rx + rw, ry)], fill=(int(pal["rim_col"][0]), int(pal["rim_col"][1]), int(pal["rim_col"][2]), al), width=max(1, int(1 + f * 2)))

    else:
        # Perspective rocky 1998 Banjar dirt road receding toward horizon
        for y in range(hor_y, H):
            f = (y - hor_y) / max(1, (H - hor_y))
            c_base = pal["mid"] * (0.20 * (1.0 - f * 0.72)) + pal["edge"] * (0.80 + 0.2 * f)
            d.line([(0, y), (W, y)], fill=(int(c_base[0]), int(c_base[1]), int(c_base[2]), 255))
        # Subtle tire ruts & scattered rocks scaling with perspective depth
        rng = np.random.default_rng(1998)
        for i in range(65):
            f = (i / 65.0) ** 1.6
            ry = int(hor_y + 4 + f * (H - hor_y - 25))
            rx = int(rng.uniform(20, W - 20))
            rw = int(3 + f * 14)
            rh = int(1 + f * 5)
            d.ellipse([rx - rw, ry - rh, rx + rw, ry + rh], fill=(7, 5, 3, int(140 + 80 * f)))
            # Tiny lit top rim on rock
            d.line([(rx - rw * 0.7, ry - rh), (rx + rw * 0.7, ry - rh)], fill=(int(pal["rim_col"][0]), int(pal["rim_col"][1]), int(pal["rim_col"][2]), int(35 * (1.0 - f * 0.4))), width=1)


def draw_bamboo_stalk(draw, x, y_bot, y_top, thickness, lean, col, rim_col=None, seed=0, leaves=True):
    rng = np.random.default_rng(seed)
    segs = 7
    pts = []
    for i in range(segs + 1):
        f = i / segs
        pts.append((x + lean * (f ** 1.5), y_bot + (y_top - y_bot) * f))
    for i in range(segs):
        w = max(2, int(thickness * (1.0 - 0.32 * (i / segs))))
        draw.line([pts[i], pts[i + 1]], fill=col, width=w)
        if rim_col is not None and w >= 5:
            # Subtle 2.5D cylindrical edge highlight on bamboo culm
            draw.line([(pts[i][0] + w * 0.35, pts[i][1]), (pts[i + 1][0] + w * 0.35, pts[i + 1][1])], fill=rim_col, width=max(1, w // 5))
        nx, ny = pts[i + 1]
        draw.line([(nx - w * 0.75, ny), (nx + w * 0.75, ny)], fill=col, width=max(2, w // 2))
        if leaves and i >= 2:
            for side in (-1, 1):
                if rng.random() < 0.78:
                    for k in range(3):
                        ang = side * (0.45 + 0.35 * k) + rng.uniform(-0.12, 0.12)
                        length = rng.uniform(28, 64) * (thickness / 10.0 + 0.5)
                        lx = nx + math.sin(ang) * length
                        ly = ny + math.cos(ang) * length * 0.55 + 14
                        mx = (nx + lx) * 0.5 + side * 4
                        my = (ny + ly) * 0.5 - 5
                        draw.polygon([(nx, ny), (mx, my), (lx, ly), (mx - side * 2, my + 4)], fill=col)


def draw_bush_cluster(draw, x0, x1, y_base, height, col, seed=1):
    rng = np.random.default_rng(seed)
    pts = [(x0, y_base + 50)]
    steps = max(14, int((x1 - x0) / 16))
    for i in range(steps + 1):
        f = i / steps
        px = x0 + (x1 - x0) * f
        arch = math.sin(f * math.pi)
        h = height * (0.35 + 0.65 * arch) * rng.uniform(0.65, 1.15)
        pts.append((px, y_base - h))
        if rng.random() < 0.55:
            pts.append((px + rng.uniform(-9, 9), y_base - h - rng.uniform(10, 26)))
    pts.append((x1, y_base + 50))
    draw.polygon(pts, fill=col)


def draw_wood_wall_25d(draw, pal):
    """2.5D interior wooden room with depth-receding side walls & warm plank grooves."""
    hor_y = int(H * 0.73)
    # Back plank wall
    for x in range(80, W - 80, 56):
        draw.line([(x, 42), (x, hor_y)], fill=(14, 8, 4, 105), width=2)
        draw.line([(x + 2, 42), (x + 2, hor_y)], fill=(int(pal["rim_col"][0]), int(pal["rim_col"][1]), int(pal["rim_col"][2]), 26), width=1)
    # Left & right angled 2.5D side walls converging into room!
    draw.polygon([(0, 0), (110, 46), (110, hor_y), (0, H)], fill=(12, 7, 4, 215))
    draw.polygon([(W, 0), (W - 110, 46), (W - 110, hor_y), (W, H)], fill=(12, 7, 4, 215))
    # Ceiling timber beams in 2.5D perspective
    draw.rectangle([0, 0, W, 46], fill=(9, 5, 2, 255))
    for i in range(-6, 7):
        xf = W // 2 + i * 95
        xn = W // 2 + i * 165
        draw.line([(xn, 0), (xf, 46)], fill=(16, 10, 5, 255), width=11)
        draw.line([(xn + 4, 0), (xf + 3, 46)], fill=(int(pal["rim_col"][0]), int(pal["rim_col"][1]), int(pal["rim_col"][2]), 35), width=2)


def draw_humanoid_25d(base_img, cx, foot_y, mode, scale=1.0, facing=1, pose="stand",
                      role="aji", t=0.0, light_dir=1, opacity=1.0, head_up=False):
    """
    UPGRADED v2.1 SMOOTH ANTI-ALIASED HUMANOID CHARACTER WITH 2.5D RIM LIGHTING!
    - 2x supersampled local mask -> silky-smooth anti-aliased edges (ZERO jaggies!)
    - Supports opacity fade-out (3:00 bush disappearance) & head_up tilt (5:57 staredown)
    """
    if opacity <= 0.01:
        return
    pal = PALETTES[mode]
    s = scale * (0.62 if role == "fajar" else (0.94 if role == "kakak" else 1.0))
    f = facing
    breath = math.sin(t * 2.1) * 1.4 * s

    # 1. Grounded 2.5D projected floor cast shadow
    sh_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dsh = ImageDraw.Draw(sh_layer)
    sh_dx = -light_dir * 42 * s
    sh_w = 54 * s if pose in ("sit", "crouch") else 46 * s
    dsh.ellipse([cx - sh_w + sh_dx * 0.5, foot_y - 7 * s, cx + sh_w + sh_dx, foot_y + 13 * s], fill=(0, 0, 0, int(145 * opacity)))
    sh_layer = sh_layer.filter(ImageFilter.GaussianBlur(radius=6))
    base_img.alpha_composite(sh_layer)

    # 2. Local tight bounding box + 2x supersampled canvas for ultra-clean anti-aliasing
    pad_x = max(110, int(130 * s))
    pad_top = max(210, int(245 * s))
    pad_bot = max(24, int(30 * s))
    bx0 = max(0, int(cx - pad_x))
    bx1 = min(W, int(cx + pad_x))
    by0 = max(0, int(foot_y - pad_top))
    by1 = min(H, int(foot_y + pad_bot))
    bw, bh = bx1 - bx0, by1 - by0
    if bw <= 4 or bh <= 4:
        return

    SS = 2
    mask_2x = Image.new("L", (bw * SS, bh * SS), 0)
    d = ImageDraw.Draw(mask_2x)

    def pt(x, y):
        return ((x - bx0) * SS, (y - by0) * SS)

    def poly_ss(pts):
        d.polygon([pt(px, py) for px, py in pts], fill=255)

    def ell_ss(x0e, y0e, x1e, y1e):
        p0, p1 = pt(x0e, y0e), pt(x1e, y1e)
        d.ellipse([min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])], fill=255)

    def line_ss(p1, p2, w):
        d.line([pt(p1[0], p1[1]), pt(p2[0], p2[1])], fill=255, width=max(2, int(round(w * SS))))

    def rrect_ss(x0r, y0r, x1r, y1r, rad):
        p0, p1 = pt(x0r, y0r), pt(x1r, y1r)
        d.rounded_rectangle([min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])], radius=int(rad * SS), fill=255)

    walk_cyc = math.sin(t * (11.5 if pose == "run" else 4.8))
    leg_sw = walk_cyc * (28 if pose == "run" else (16 if pose == "walk" else 0)) * s
    arm_sw = -walk_cyc * (25 if pose == "run" else (13 if pose == "walk" else 0)) * s

    if pose in ("sit", "drive_pain"):
        hip_x, hip_y = cx, foot_y - 34 * s
    elif pose == "crouch":
        hip_x, hip_y = cx - 10 * f * s, foot_y - 42 * s
    else:
        hip_x, hip_y = cx, foot_y - 102 * s

    lean = (19 if pose == "run" else (17 if pose == "crouch" else (14 if pose == "drive_pain" else (13 if pose == "stomach_pain" else (4 if pose == "sit" else 0))))) * f * s
    sh_x = hip_x + lean
    sh_y = hip_y - 66 * s + breath

    def draw_tapered_limb(p1, p2, r1, r2):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        L = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / L, dx / L
        poly_ss([
            (p1[0] + nx * r1, p1[1] + ny * r1),
            (p2[0] + nx * r2, p2[1] + ny * r2),
            (p2[0] - nx * r2, p2[1] - ny * r2),
            (p1[0] - nx * r1, p1[1] - ny * r1),
        ])
        ell_ss(p1[0] - r1, p1[1] - r1, p1[0] + r1, p1[1] + r1)
        ell_ss(p2[0] - r2, p2[1] - r2, p2[0] + r2, p2[1] + r2)

    # --- Sculpted Anatomical Legs & Shoes/Feet ---
    if pose in ("sit", "drive_pain"):
        kx, ky = hip_x + 42 * f * s, hip_y + 2 * s
        ax, ay = kx - 2 * f * s, foot_y - 4 * s
        draw_tapered_limb((hip_x, hip_y), (kx, ky), 12 * s, 9.5 * s)
        draw_tapered_limb((kx, ky), (ax, ay), 9 * s, 6.5 * s)
        poly_ss([(ax - 6 * s, ay + 4 * s), (ax + 18 * f * s, ay + 4 * s), (ax + 14 * f * s, ay - 3 * s), (ax - 5 * s, ay - 4 * s)])
    elif pose == "crouch":
        kx, ky = hip_x + 36 * f * s, hip_y - 8 * s
        ax, ay = cx + 10 * f * s, foot_y - 4 * s
        draw_tapered_limb((hip_x, hip_y), (kx, ky), 12.5 * s, 9.5 * s)
        draw_tapered_limb((kx, ky), (ax, ay), 9 * s, 6.5 * s)
        poly_ss([(ax - 6 * s, ay + 4 * s), (ax + 20 * f * s, ay + 4 * s), (ax + 15 * f * s, ay - 3 * s), (ax - 5 * s, ay - 4 * s)])
    else:
        for sign in (-1, 1):
            sw = leg_sw * sign
            kx = hip_x + sw * 0.52 + (9 * f * s if pose == "run" else 3 * f * s)
            ky = hip_y + 50 * s - abs(sw) * 0.14
            ax = hip_x + sw
            ay = foot_y - 4 * s - (max(0, -sw * f) * 0.22 if pose == "run" else 0)
            draw_tapered_limb((hip_x, hip_y), (kx, ky), 11.5 * s, 8.5 * s)
            draw_tapered_limb((kx, ky), (ax, ay), 8.2 * s, 5.8 * s)
            poly_ss([(ax - 6 * s, ay + 4 * s), (ax + 19 * f * s, ay + 4 * s), (ax + 15 * f * s, ay - 3 * s), (ax - 5 * s, ay - 5 * s)])

    # --- Sculpted Human Torso & Natural Draped Clothing ---
    if role == "kakak":
        if pose != "sit":
            poly_ss([
                (hip_x - 14 * f * s, hip_y - 6 * s),
                (hip_x + 14 * f * s, hip_y - 6 * s),
                (hip_x + 18 * f * s, foot_y - 6 * s),
                (hip_x - 19 * f * s, foot_y - 2 * s),
            ])
        poly_ss([
            (sh_x - 13 * f * s, sh_y + 2 * s),
            (sh_x + 11 * f * s, sh_y + 2 * s),
            (sh_x + 16 * f * s, sh_y + 24 * s),
            (hip_x + 10 * f * s, hip_y - 16 * s),
            (hip_x + 15 * f * s, hip_y + 12 * s),
            (hip_x - 15 * f * s, hip_y + 12 * s),
            (hip_x - 10 * f * s, hip_y - 16 * s),
            (sh_x - 14 * f * s, sh_y + 24 * s),
        ])
    else:
        poly_ss([
            (sh_x - 14 * f * s, sh_y + 2 * s),
            (sh_x + 14 * f * s, sh_y + 2 * s),
            (sh_x + 16 * f * s, sh_y + 26 * s),
            (hip_x + 12 * f * s, hip_y - 4 * s),
            (hip_x + 15 * f * s, hip_y + 16 * s),
            (hip_x - 15 * f * s, hip_y + 14 * s),
            (hip_x - 12 * f * s, hip_y - 4 * s),
            (sh_x - 15 * f * s, sh_y + 26 * s),
        ])
        if role == "aji":
            poly_ss([
                (sh_x - 7 * f * s, sh_y - 5 * s),
                (sh_x + 7 * f * s, sh_y - 2 * s),
                (sh_x + 10 * f * s, sh_y + 8 * s),
                (sh_x - 10 * f * s, sh_y + 8 * s),
            ])
        elif role == "fajar":
            bx = sh_x - 15 * f * s
            rrect_ss(bx - 10 * s, sh_y + 6 * s, bx + 10 * s, sh_y + 44 * s, 5)

    # --- Natural Human Neck & Trapezius Slope ---
    nk_x = sh_x + 2 * f * s
    nk_y = sh_y - 13 * s
    poly_ss([
        (sh_x - 13 * s, sh_y + 4 * s),
        (nk_x - 5.5 * s, nk_y),
        (nk_x + 5.5 * s, nk_y),
        (sh_x + 12 * s, sh_y + 4 * s),
    ])

    # --- Sculpted Realistic Human Side-Profile Head (supports upward head tilt!) ---
    looking_up = head_up or (pose == "look_up")
    hx = nk_x + (-5 * f * s if looking_up else 3 * f * s)
    hy = nk_y - (15 * s if looking_up else 16 * s)
    hr = 14.5 * s
    ell_ss(hx - hr * 0.95, hy - hr * 1.05, hx + hr * 0.92, hy + hr * 0.92)
    if looking_up:
        # Head tilted ~38 deg UP looking straight at the hanging ghost!
        face_pts = [
            (hx - hr * 0.15 * f, hy - hr * 1.05),   # forehead tilted back
            (hx + hr * 0.45 * f, hy - hr * 1.10),   # brow ridge facing UP-RIGHT
            (hx + hr * 0.85 * f, hy - hr * 1.32),   # nose tip pointing UP-RIGHT
            (hx + hr * 0.88 * f, hy - hr * 0.90),   # under nose
            (hx + hr * 1.05 * f, hy - hr * 0.72),   # parted lips
            (hx + hr * 1.15 * f, hy - hr * 0.35),   # chin tilted up
            (hx + hr * 0.65 * f, hy + hr * 0.35),   # jaw under
            (hx - hr * 0.10 * f, hy + hr * 0.55),   # back jaw
        ]
    else:
        face_pts = [
            (hx + hr * 0.68 * f, hy - hr * 0.72),   # forehead
            (hx + hr * 0.88 * f, hy - hr * 0.25),   # brow ridge
            (hx + hr * 1.24 * f, hy + hr * 0.14),   # nose tip
            (hx + hr * 0.96 * f, hy + hr * 0.26),   # under nose
            (hx + hr * 1.05 * f, hy + hr * 0.48),   # lips
            (hx + hr * 0.95 * f, hy + hr * 0.80),   # chin
            (hx + hr * 0.15 * f, hy + hr * 0.98),   # jaw under
            (hx - hr * 0.25 * f, hy + hr * 0.65),   # back jaw
        ]
    poly_ss(face_pts)

    # Hair / Caping / Sanggul
    if role == "kakak":
        ell_ss(hx - hr * 1.05, hy - hr * 1.12, hx + hr * 0.75, hy + hr * 0.15)
        b_x, b_y = hx - hr * 1.12 * f, hy - 3 * s
        ell_ss(b_x - 10 * s, b_y - 9 * s, b_x + 10 * s, b_y + 9 * s)
    elif role == "aji":
        if looking_up:
            poly_ss([
                (hx - hr * 1.05 * f, hy + 8 * s),
                (hx - hr * 1.12 * f, hy - 6 * s),
                (hx - hr * 0.65 * f, hy - 16 * s),
                (hx + hr * 0.20 * f, hy - 16 * s),
                (hx - hr * 0.45 * f, hy + 6 * s),
            ])
        else:
            poly_ss([
                (hx - hr * 1.05 * f, hy + 4 * s),
                (hx - hr * 1.08 * f, hy - 12 * s),
                (hx - hr * 0.35 * f, hy - 18 * s),
                (hx + hr * 0.82 * f, hy - 14 * s),
                (hx + hr * 0.65 * f, hy - 6 * s),
                (hx - hr * 0.55 * f, hy + 6 * s),
            ])
    elif role == "warga":
        poly_ss([(hx - 48 * s, hy - 1 * s), (hx + 48 * s, hy - 1 * s), (hx, hy - 32 * s)])
        line_ss((sh_x - 46 * f * s, sh_y - 36 * s), (sh_x + 42 * f * s, sh_y + 22 * s), max(3, 4.8 * s))
        poly_ss([
            (sh_x - 45 * f * s, sh_y - 36 * s),
            (sh_x - 58 * f * s, sh_y - 12 * s),
            (sh_x - 44 * f * s, sh_y - 7 * s),
            (sh_x - 36 * f * s, sh_y - 29 * s),
        ])

    # --- Sculpted Tapered Human Arms & Hands ---
    if pose == "drive_pain":
        # One hand reaching forward to grip steering wheel, the other pressed sharply out in front clutching cramping stomach!
        elb_drv = (sh_x + 27 * f * s, sh_y + 18 * s)
        hnd_drv = (sh_x + 62 * f * s, sh_y + 6 * s)
        draw_tapered_limb((sh_x, sh_y + 6 * s), elb_drv, 7.4 * s, 5.8 * s)
        draw_tapered_limb(elb_drv, hnd_drv, 5.8 * s, 4.4 * s)
        elb_pan = (sh_x + 2 * f * s, sh_y + 33 * s)
        hnd_pan = (hip_x + 26 * f * s, hip_y - 18 * s)
        draw_tapered_limb((sh_x + 2 * f * s, sh_y + 10 * s), elb_pan, 7.2 * s, 5.6 * s)
        draw_tapered_limb(elb_pan, hnd_pan, 5.6 * s, 4.6 * s)
    elif pose == "stomach_pain":
        elb = (sh_x - 5 * f * s, sh_y + 29 * s)
        hnd = (hip_x + 13 * f * s, hip_y - 13 * s)
        draw_tapered_limb((sh_x, sh_y + 6 * s), elb, 7.5 * s, 5.8 * s)
        draw_tapered_limb(elb, hnd, 5.8 * s, 4.5 * s)
    elif pose == "point":
        elb = (sh_x + 26 * f * s, sh_y + 10 * s)
        hnd = (sh_x + 56 * f * s, sh_y + 4 * s)
        draw_tapered_limb((sh_x, sh_y + 6 * s), elb, 7.2 * s, 5.6 * s)
        draw_tapered_limb(elb, hnd, 5.5 * s, 3.8 * s)
    elif pose == "crouch":
        elb = (sh_x + 18 * f * s, sh_y + 28 * s)
        hnd = (sh_x + 38 * f * s, sh_y + 12 * s)
        draw_tapered_limb((sh_x, sh_y + 6 * s), elb, 7.2 * s, 5.6 * s)
        draw_tapered_limb(elb, hnd, 5.5 * s, 4.2 * s)
    elif pose == "run":
        for sign in (-1, 1):
            elb = (sh_x + arm_sw * 0.5 * sign, sh_y + 24 * s)
            hnd = (elb[0] + 19 * f * s, elb[1] - 11 * s)
            draw_tapered_limb((sh_x, sh_y + 6 * s), elb, 7.2 * s, 5.6 * s)
            draw_tapered_limb(elb, hnd, 5.5 * s, 4.2 * s)
    else:
        elb = (sh_x + arm_sw * 0.5, sh_y + 29 * s)
        hnd = (sh_x + arm_sw + 6 * f * s, sh_y + 56 * s)
        draw_tapered_limb((sh_x, sh_y + 6 * s), elb, 7.4 * s, 5.8 * s)
        draw_tapered_limb(elb, hnd, 5.6 * s, 4.2 * s)

    # 3. Downsample 2x supersampled mask -> silky-smooth anti-aliased alpha (ZERO jaggies!)
    m_2x = np.asarray(mask_2x, dtype=np.float32) / 255.0
    sub_m = cv2.resize(m_2x, (bw, bh), interpolation=cv2.INTER_AREA)
    sub_m = cv2.GaussianBlur(sub_m, (0, 0), 0.45)

    shift_x = int(round(-light_dir * 3.5))
    shift_y = 2
    shifted = np.roll(np.roll(sub_m, shift_y, axis=0), shift_x, axis=1)
    rim = np.clip(sub_m - shifted, 0.0, 1.0)
    rim = cv2.GaussianBlur(rim, (0, 0), 1.3) * sub_m

    gx = np.linspace(0.0, 1.0, bw, dtype=np.float32)[None, :]
    lit_grad = gx if light_dir > 0 else (1.0 - gx)
    lit_grad = (lit_grad ** 1.8)[:, :, None]

    body_rgb = pal["char_dark"] * (1.0 - lit_grad) + pal["char_lit"] * lit_grad
    body_rgb = body_rgb + rim[:, :, None] * 0.72 * pal["rim_col"]
    body_rgb = np.clip(body_rgb, 0, 255).astype(np.uint8)
    body_a = np.clip(sub_m * 255.0 * opacity, 0, 255).astype(np.uint8)

    char_patch = Image.fromarray(np.dstack([body_rgb, body_a]))
    base_img.alpha_composite(char_patch, dest=(bx0, by0))


def draw_old_car_25d(base_img, cx, ground_y, mode, scale=1.0, facing=1,
                     headlights=True, show_passengers=True, fajar_only=False, t=0.0):
    """Proportional 1.55x-scaled 1998 car with 2x anti-aliased silhouette, feathered headlights, and shadow."""
    s = scale * 1.55
    f = facing
    bounce = math.sin(t * 14.0) * 1.4 * scale if headlights else 0.0
    gy = ground_y + bounce
    pal = PALETTES[mode]

    # Ground shadow + volumetric headlight cone
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dsh = ImageDraw.Draw(sh)
    dsh.ellipse([cx - 148 * s, gy - 14 * s, cx + 148 * s, gy + 20 * s], fill=(0, 0, 0, 180))
    if headlights:
        hx = cx + 128 * f * s
        hy = gy - 44 * s
        dsh.polygon([(hx, hy - 6 * s), (hx + 420 * f * s, hy - 68 * s), (hx + 420 * f * s, hy + 56 * s), (hx, hy + 8 * s)], fill=(248, 224, 155, 62))
        dsh.polygon([(hx, hy - 3 * s), (hx + 250 * f * s, hy - 30 * s), (hx + 250 * f * s, hy + 28 * s), (hx, hy + 5 * s)], fill=(255, 240, 195, 92))
        dsh.ellipse([hx + 35 * f * s, gy - 14 * s, hx + 350 * f * s, gy + 26 * s], fill=(240, 205, 130, 48))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=10))
    base_img.alpha_composite(sh)

    # 2x supersampled anti-aliased car layer inside local bounding box
    bx0 = max(0, int(cx - 155 * s))
    bx1 = min(W, int(cx + 155 * s))
    by0 = max(0, int(gy - 122 * s))
    by1 = min(H, int(gy + 22 * s))
    bw, bh = bx1 - bx0, by1 - by0
    if bw <= 4 or bh <= 4:
        return
    SS = 2
    car_2x = Image.new("RGBA", (bw * SS, bh * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(car_2x)

    def pt(x, y):
        return ((x - bx0) * SS, (y - by0) * SS)

    def poly_c(pts, fill):
        d.polygon([pt(px, py) for px, py in pts], fill=fill)

    def ell_c(x0e, y0e, x1e, y1e, fill):
        p0, p1 = pt(x0e, y0e), pt(x1e, y1e)
        d.ellipse([min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])], fill=fill)

    col = (8, 5, 2, 255)
    rim = (int(pal["rim_col"][0]), int(pal["rim_col"][1]), int(pal["rim_col"][2]), 105)

    poly_c([
        (cx - 135 * f * s, gy - 18 * s),
        (cx - 135 * f * s, gy - 54 * s),
        (cx - 102 * f * s, gy - 58 * s),
        (cx - 72 * f * s, gy - 102 * s),
        (cx + 42 * f * s, gy - 102 * s),
        (cx + 76 * f * s, gy - 58 * s),
        (cx + 132 * f * s, gy - 52 * s),
        (cx + 132 * f * s, gy - 18 * s),
    ], col)
    d.line([pt(cx - 72 * f * s, gy - 102 * s), pt(cx + 42 * f * s, gy - 102 * s)], fill=rim, width=4)
    d.line([pt(cx + 76 * f * s, gy - 58 * s), pt(cx + 132 * f * s, gy - 52 * s)], fill=rim, width=4)

    win_col = (132, 98, 54, 150) if headlights else (82, 68, 52, 125)
    poly_c([(cx - 64 * f * s, gy - 94 * s), (cx - 8 * f * s, gy - 94 * s), (cx - 8 * f * s, gy - 60 * s), (cx - 88 * f * s, gy - 60 * s)], win_col)
    poly_c([(cx + 2 * f * s, gy - 94 * s), (cx + 38 * f * s, gy - 94 * s), (cx + 64 * f * s, gy - 60 * s), (cx + 2 * f * s, gy - 60 * s)], win_col)

    if show_passengers:
        fx = cx - 34 * f * s if not fajar_only else cx + 22 * f * s
        fy = gy - 73 * s
        ell_c(fx - 9 * s, fy - 10 * s, fx + 9 * s, fy + 10 * s, col)
        poly_c([(fx - 10 * s, fy + 8 * s), (fx + 10 * s, fy + 8 * s), (fx + 11 * s, gy - 58 * s), (fx - 11 * s, gy - 58 * s)], col)
        if not fajar_only:
            ax = cx + 24 * f * s
            ay = gy - 79 * s
            ell_c(ax - 11 * s, ay - 12 * s, ax + 11 * s, ay + 12 * s, col)
            poly_c([(ax - 12 * s, ay + 10 * s), (ax + 12 * s, ay + 10 * s), (ax + 13 * s, gy - 58 * s), (ax - 13 * s, gy - 58 * s)], col)

    if headlights:
        hx = cx + 128 * f * s
        hy = gy - 44 * s
        ell_c(hx - 6 * s, hy - 8 * s, hx + 6 * s, hy + 8 * s, (255, 250, 225, 240))

    for wx in (cx - 82 * f * s, cx + 82 * f * s):
        r = 22 * s
        ell_c(wx - r, gy - r * 1.85, wx + r, gy + r * 0.15, (5, 3, 1, 255))
        ell_c(wx - r * 0.45, gy - r * 1.3, wx + r * 0.45, gy - r * 0.4, (58, 46, 32, 175))

    car_1x = car_2x.resize((bw, bh), Image.Resampling.LANCZOS)
    base_img.alpha_composite(car_1x, dest=(bx0, by0))


def draw_pacilingan_25d(draw, cx, water_y, pal, scale=1.0):
    """3D-extruded open-top bamboo pacilingan stilt shack over dark reflective pond."""
    s = scale
    col = pal["fg_sil"]
    rim = (int(pal["rim_col"][0]), int(pal["rim_col"][1]), int(pal["rim_col"][2]), 65)
    # Back stilts (slightly lighter/deeper)
    for dx in (-72, 72):
        draw.line([(cx + dx * s, water_y - 44 * s), (cx + dx * s, water_y + 34 * s)], fill=pal["mid_sil"], width=max(3, int(6 * s)))
    # 2.5D perspective deck top
    draw.polygon([
        (cx - 98 * s, water_y - 26 * s),
        (cx + 98 * s, water_y - 26 * s),
        (cx + 82 * s, water_y - 44 * s),
        (cx - 82 * s, water_y - 44 * s),
    ], fill=(16, 11, 7, 255))
    draw.rectangle([cx - 98 * s, water_y - 30 * s, cx + 98 * s, water_y - 20 * s], fill=col)
    draw.line([(cx - 98 * s, water_y - 28 * s), (cx + 98 * s, water_y - 28 * s)], fill=rim, width=1)
    # Front stilts
    for dx in (-84, -28, 28, 84):
        draw.line([(cx + dx * s, water_y - 26 * s), (cx + dx * s, water_y + 44 * s)], fill=col, width=max(4, int(7 * s)))
    # Open-top waist-high bamboo slatted enclosure (with 2.5D side wall depth!)
    wall_top = water_y - 126 * s
    draw.polygon([(cx - 92 * s, wall_top + 6 * s), (cx - 78 * s, wall_top - 6 * s), (cx - 78 * s, water_y - 38 * s), (cx - 92 * s, water_y - 26 * s)], fill=(14, 9, 5, 255))
    draw.polygon([(cx + 92 * s, wall_top + 6 * s), (cx + 78 * s, wall_top - 6 * s), (cx + 78 * s, water_y - 38 * s), (cx + 92 * s, water_y - 26 * s)], fill=(14, 9, 5, 255))
    for y in range(int(wall_top), int(water_y - 34 * s), max(8, int(14 * s))):
        draw.rectangle([cx - 84 * s, y, cx + 84 * s, y + max(4, int(7 * s))], fill=col)
        draw.line([(cx - 84 * s, y), (cx + 84 * s, y)], fill=rim, width=1)


def draw_oil_lamp_25d(base_img, x, y, t=0.0):
    flicker = 1.0 + 0.09 * math.sin(t * 17.3) + 0.05 * math.sin(t * 29.1)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dg = ImageDraw.Draw(glow)
    r1 = int(115 * flicker)
    r2 = int(42 * flicker)
    dg.ellipse([x - r1, y - r1, x + r1, y + r1], fill=(235, 155, 58, 76))
    dg.ellipse([x - r2, y - r2, x + r2, y + r2], fill=(255, 224, 130, 130))
    # Warm reflection pool on 2.5D wooden floor beneath lamp!
    dg.ellipse([x - int(85 * flicker), y + 10, x + int(85 * flicker), y + 48], fill=(240, 175, 85, 65))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=18))
    base_img.alpha_composite(glow)
    d = ImageDraw.Draw(base_img)
    d.rectangle([x - 14, y + 10, x + 14, y + 18], fill=(10, 6, 3, 255))
    d.rectangle([x - 5, y + 4, x + 5, y + 12], fill=(10, 6, 3, 255))
    d.polygon([(x, y - int(18 * flicker)), (x - 6, y + 3), (x + 6, y + 3)], fill=(255, 248, 200, 255))


def draw_pov_pacilingan_bg(mode):
    """Cached 1st-person POV looking out from inside crouching pacilingan toward dense bamboo."""
    key = ("pov_pacilingan", mode)
    if key in BG_CACHE:
        return BG_CACHE[key].copy()
    bg = Image.fromarray(make_kelir_bg(mode, 0.50, 0.36)).convert("RGBA")
    pal = PALETTES[mode]
    rim_rgba = (int(pal["rim_col"][0]), int(pal["rim_col"][1]), int(pal["rim_col"][2]), 42)
    far = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    df = ImageDraw.Draw(far)
    for i in range(18):
        draw_bamboo_stalk(df, 20 + i * 74, H, -30, 14, ((i % 3) - 1) * 32, pal["far_sil"], seed=400 + i, leaves=True)
    far = far.filter(ImageFilter.GaussianBlur(radius=4.5))
    bg.alpha_composite(far)
    mid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dm = ImageDraw.Draw(mid)
    for i in range(9):
        draw_bamboo_stalk(dm, 55 + i * 148, H, -30, 19, ((i % 2) * 2 - 1) * 30, pal["mid_sil"], rim_col=rim_rgba, seed=500 + i, leaves=True)
    for y in range(int(H * 0.62), H, 28):
        dm.rectangle([0, y, W, y + 15], fill=(8, 5, 3, 245))
        dm.line([(0, y), (W, y)], fill=rim_rgba, width=1)
    dm.rectangle([0, 0, 58, H], fill=(7, 4, 2, 240))
    dm.rectangle([W - 58, 0, W, H], fill=(7, 4, 2, 240))
    bg.alpha_composite(mid)
    BG_CACHE[key] = bg
    return bg.copy()


def draw_car_pov_road(mode, t, p, scan_x=0.0):
    """
    Fix #3: 1st-person POV from inside the 1998 car windshield looking down the dark,
    unpaved rocky Banjar road illuminated only by twin headlights!
    """
    pal = PALETTES[mode]
    vp_x = int(W * 0.50 + scan_x)
    vp_y = int(H * 0.50)
    bg = Image.fromarray(make_kelir_bg(mode, 0.50 + scan_x / W, 0.42)).convert("RGBA")
    d = ImageDraw.Draw(bg)

    # Dark receding gravel road & scrolling roadside bamboo/bushes
    d.polygon([(vp_x - 45, vp_y), (vp_x + 45, vp_y), (W + 180, H), (-180, H)], fill=(18, 13, 9, 255))
    # Moving gravel/rut perspective streaks rushing past
    rng = np.random.default_rng(1998)
    for i in range(36):
        z = ((i / 36.0) + t * 0.75) % 1.0
        zf = z ** 2.2
        y = vp_y + zf * (H - vp_y)
        spread = (0.04 + 0.96 * zf)
        rx_l = vp_x - (45 + 520 * spread) + rng.uniform(-12, 12)
        rx_r = vp_x + (45 + 520 * spread) + rng.uniform(-12, 12)
        rw = int(4 + zf * 26)
        rh = int(2 + zf * 7)
        d.ellipse([rx_l - rw, y - rh, rx_l + rw, y + rh], fill=(9, 6, 4, 200))
        d.ellipse([rx_r - rw, y - rh, rx_r + rw, y + rh], fill=(9, 6, 4, 200))
        # Roadside bamboo stalks rushing past left & right!
        if i % 3 == 0:
            bx_l = int(vp_x - (80 + 640 * spread))
            bx_r = int(vp_x + (80 + 640 * spread))
            bw_t = max(2, int(3 + zf * 18))
            col_b = (7, 5, 3, int(90 + 160 * zf))
            d.line([(bx_l, y + 20), (bx_l - int(18 * spread), -20)], fill=col_b, width=bw_t)
            d.line([(bx_r, y + 20), (bx_r + int(18 * spread), -20)], fill=col_b, width=bw_t)

    # Twin volumetric warm headlight beams onto road & bushes
    beams = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    db = ImageDraw.Draw(beams)
    for lx in (int(W * 0.24), int(W * 0.76)):
        db.polygon([
            (lx - 45, H - 60),
            (lx + 45, H - 60),
            (vp_x + 170, vp_y - 10),
            (vp_x - 170, vp_y - 10),
        ], fill=(248, 224, 152, 62))
        db.ellipse([vp_x - 240, vp_y + 10, vp_x + 240, int(H * 0.85)], fill=(255, 232, 168, 42))
    beams = beams.filter(ImageFilter.GaussianBlur(radius=24))
    bg.alpha_composite(beams)

    # Interior car windshield frame + right-hand drive dashboard + steering wheel (2x AA!)
    SS = 2
    cab = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    dc = ImageDraw.Draw(cab)
    c_dk = (6, 4, 3, 255)
    c_rim = (int(pal["rim_col"][0] * 0.45), int(pal["rim_col"][1] * 0.45), int(pal["rim_col"][2] * 0.45), 115)
    # Top roof header + A-pillars
    dc.polygon([(0, 0), (W * SS, 0), (W * SS, 76 * SS), (0, 76 * SS)], fill=c_dk)
    dc.polygon([(0, 0), (130 * SS, 0), (54 * SS, H * SS), (0, H * SS)], fill=c_dk)
    dc.polygon([(W * SS, 0), ((W - 130) * SS, 0), ((W - 54) * SS, H * SS), (W * SS, H * SS)], fill=c_dk)
    # Hanging rear-view mirror silhouette
    dc.rectangle([(W // 2 - 4) * SS, 68 * SS, (W // 2 + 4) * SS, 108 * SS], fill=c_dk)
    dc.rounded_rectangle([(W // 2 - 68) * SS, 98 * SS, (W // 2 + 68) * SS, 134 * SS], radius=12 * SS, fill=c_dk)
    # Dark hood & dashboard silhouette at bottom
    dc.polygon([(0, int(H * 0.78) * SS), (W * SS, int(H * 0.78) * SS), (W * SS, H * SS), (0, H * SS)], fill=c_dk)
    dc.line([(80 * SS, int(H * 0.78) * SS), ((W - 80) * SS, int(H * 0.78) * SS)], fill=c_rim, width=4)
    # Right-hand drive steering wheel & faint glowing 1998 amber/green speedometer gauges
    swx, swy = int(W * 0.71) * SS, int(H * 0.87) * SS
    dc.ellipse([swx - 95 * SS, swy - 32 * SS, swx + 95 * SS, swy + 24 * SS], fill=(18, 28, 16, 175))
    dc.ellipse([swx - 52 * SS, swy - 22 * SS, swx - 16 * SS, swy + 10 * SS], fill=(195, 165, 85, 165))
    dc.ellipse([swx + 12 * SS, swy - 22 * SS, swx + 48 * SS, swy + 10 * SS], fill=(120, 185, 115, 155))
    dc.arc([swx - 148 * SS, swy - 115 * SS, swx + 148 * SS, swy + 125 * SS], start=185, end=355, fill=(14, 10, 8, 255), width=22 * SS)
    dc.arc([swx - 148 * SS, swy - 115 * SS, swx + 148 * SS, swy + 125 * SS], start=195, end=345, fill=c_rim, width=4)
    # Aji's hands gripping steering wheel
    dc.ellipse([swx - 145 * SS, swy - 52 * SS, swx - 108 * SS, swy - 16 * SS], fill=(16, 12, 9, 255))
    dc.ellipse([swx + 108 * SS, swy - 52 * SS, swx + 145 * SS, swy - 16 * SS], fill=(16, 12, 9, 255))

    bg.alpha_composite(cab.resize((W, H), Image.Resampling.LANCZOS))
    return bg


def draw_car_cabin_pain(mode, t, p):
    """
    Fix #4: Realistic 2x-AA 1998 car cabin interior when Aji's stomach cramps while driving!
    Both Fajar (left rear seat) and Aji (front driver seat) sit clearly in padded car seats
    inside framed side/windshield windows; Aji grips the angled steering wheel with one hand
    while clutching his cramping stomach with the other as dark trees rush past outside.
    """
    bg = Image.fromarray(make_kelir_bg(mode, 0.72, 0.45)).convert("RGBA")
    bump_y = math.sin(t * 13.0) * 2.0 + math.sin(t * 23.0) * 0.9

    # Scrolling night roadside trees, bamboo & distant poles rushing past outside car windows
    ext = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    de = ImageDraw.Draw(ext)
    for i in range(14):
        tx = int((i * 145 - t * 280) % (W + 180)) - 90
        de.polygon([(tx, int(H * 0.65)), (tx + 14, int(H * 0.65)), (tx - 6, 40), (tx - 18, 40)], fill=(12, 9, 6, 175))
        if i % 3 == 0:
            de.line([(tx + 38, int(H * 0.65)), (tx + 34, 48)], fill=(16, 12, 8, 130), width=4)
    # Soft warm exterior headlight spill ahead of windshield on right
    de.polygon([
        (int(W * 0.80), int(H * 0.46)),
        (W + 60, int(H * 0.30)),
        (W + 60, int(H * 0.65)),
    ], fill=(235, 200, 125, 26))
    ext = ext.filter(ImageFilter.GaussianBlur(radius=3.5))
    bg.alpha_composite(ext)

    # Dashboard uplight + pulsating crimson-amber stomach cramp glow around seated Aji
    pulse = 0.55 + 0.45 * math.sin(t * 9.5)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dg = ImageDraw.Draw(glow)
    dg.ellipse([int(W * 0.68), int(H * 0.43), int(W * 0.91), int(H * 0.66)], fill=(225, 172, 88, 76))
    dg.ellipse([int(W * 0.53), int(H * 0.44), int(W * 0.68), int(H * 0.62)], fill=(205, 52, 28, int(92 * pulse)))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=28))
    bg.alpha_composite(glow)

    SS = 2
    rim_c = (135, 125, 108, 120)

    # 2x AA padded car seats placed cleanly BEHIND Fajar (left) & Aji (front driver)
    seats = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    ds = ImageDraw.Draw(seats)
    def seat_back(x0b, y0b, x1b, y1b, slant):
        pts = [
            ((x0b - slant) * SS, (y0b + bump_y) * SS),
            ((x1b - slant) * SS, (y0b + bump_y) * SS),
            (x1b * SS, (y1b + bump_y) * SS),
            (x0b * SS, (y1b + bump_y) * SS),
        ]
        ds.polygon(pts, fill=(14, 10, 7, 255))
        ds.line([pts[0], pts[1], pts[2]], fill=(95, 86, 72, 95), width=3)
    # Rear seat + headrest behind Fajar
    seat_back(int(W * 0.225), int(H * 0.44), int(W * 0.285), int(H * 0.68), slant=16)
    ds.rounded_rectangle([int(W * 0.208) * SS, int(H * 0.365 + bump_y) * SS, int(W * 0.258) * SS, int(H * 0.440 + bump_y) * SS], radius=12 * SS, fill=(14, 10, 7, 255))
    # Front driver seat + headrest snug directly behind seated Aji's back
    seat_back(int(W * 0.515), int(H * 0.34), int(W * 0.578), int(H * 0.68), slant=20)
    ds.rounded_rectangle([int(W * 0.496) * SS, int(H * 0.255 + bump_y) * SS, int(W * 0.554) * SS, int(H * 0.345 + bump_y) * SS], radius=14 * SS, fill=(15, 11, 8, 255))
    ds.line([(int(W * 0.520) * SS, int(H * 0.335 + bump_y) * SS), (int(W * 0.554) * SS, int(H * 0.335 + bump_y) * SS)], fill=rim_c, width=3)
    bg.alpha_composite(seats.resize((W, H), Image.Resampling.LANCZOS))

    # Fajar seated inside rear seat looking forward worriedly toward Aji
    draw_humanoid_25d(bg, int(W * 0.32), int(H * 0.66 + bump_y), mode, scale=1.72, facing=1, pose="sit", role="fajar", t=t, light_dir=1)

    # Aji SEATED DRIVING in front driver seat: one hand on steering wheel, other clutching cramping stomach!
    shiver_x = math.sin(t * 28.0) * 2.0
    shiver_y = math.cos(t * 22.0) * 1.5
    draw_humanoid_25d(bg, int(W * 0.59 + shiver_x), int(H * 0.68 + shiver_y + bump_y), mode, scale=1.58, facing=1, pose="drive_pain", role="aji", t=t, light_dir=1)

    # 2x AA 1998 Car Cabin Shell (roofline, A/B/C pillars, glass sheen, door sill, mirror, dashboard & wheel)
    cab = Image.new("RGBA", (W * SS, H * SS), (0, 0, 0, 0))
    dc = ImageDraw.Draw(cab)
    by = int(bump_y * SS)

    # Subtle diagonal window-glass sheen reflections
    for gx0 in (int(W * 0.24), int(W * 0.34), int(W * 0.56), int(W * 0.68)):
        dc.polygon([
            (gx0 * SS, int(H * 0.14) * SS + by),
            ((gx0 + 16) * SS, int(H * 0.14) * SS + by),
            ((gx0 - 44) * SS, int(H * 0.62) * SS + by),
            ((gx0 - 60) * SS, int(H * 0.62) * SS + by),
        ], fill=(220, 210, 190, 14))

    # Roof headliner & dome contour
    dc.polygon([
        (0, 0), (W * SS, 0),
        (W * SS, int(H * 0.145) * SS + by),
        (int(W * 0.77) * SS, int(H * 0.115) * SS + by),
        (int(W * 0.19) * SS, int(H * 0.115) * SS + by),
        (0, int(H * 0.145) * SS + by),
    ], fill=(8, 6, 4, 252))
    dc.line([(int(W * 0.18) * SS, int(H * 0.117) * SS + by), (int(W * 0.77) * SS, int(H * 0.117) * SS + by)], fill=rim_c, width=3)

    # Hanging interior rear-view mirror near top of front windshield
    dc.rectangle([int(W * 0.785) * SS, int(H * 0.115) * SS + by, int(W * 0.793) * SS, int(H * 0.155) * SS + by], fill=(10, 8, 6, 255))
    dc.rounded_rectangle([int(W * 0.755) * SS, int(H * 0.150) * SS + by, int(W * 0.822) * SS, int(H * 0.184) * SS + by], radius=6 * SS, fill=(14, 11, 8, 255), outline=rim_c, width=2)

    # Left rear C-pillar (framing rear passenger window cleanly)
    dc.polygon([
        (0, 0), (int(W * 0.20) * SS, int(H * 0.10) * SS + by),
        (int(W * 0.085) * SS, int(H * 0.635) * SS + by), (0, H * SS),
    ], fill=(7, 5, 3, 252))
    dc.line([(int(W * 0.195) * SS, int(H * 0.115) * SS + by), (int(W * 0.085) * SS, int(H * 0.625) * SS + by)], fill=rim_c, width=3)

    # Center B-pillar separating rear & front car doors
    dc.polygon([
        (int(W * 0.425) * SS, int(H * 0.11) * SS + by),
        (int(W * 0.460) * SS, int(H * 0.11) * SS + by),
        (int(W * 0.445) * SS, int(H * 0.635) * SS + by),
        (int(W * 0.405) * SS, int(H * 0.635) * SS + by),
    ], fill=(10, 7, 5, 245))
    dc.line([(int(W * 0.425) * SS, int(H * 0.115) * SS + by), (int(W * 0.405) * SS, int(H * 0.625) * SS + by)], fill=(120, 110, 96, 85), width=2)
    dc.line([(int(W * 0.460) * SS, int(H * 0.115) * SS + by), (int(W * 0.445) * SS, int(H * 0.625) * SS + by)], fill=(120, 110, 96, 85), width=2)

    # Sloped right front windshield A-pillar (classic 1998 sedan silhouette!)
    dc.polygon([
        (int(W * 0.76) * SS, int(H * 0.10) * SS + by),
        (W * SS, 0),
        (W * SS, H * SS),
        (int(W * 0.90) * SS, int(H * 0.56) * SS + by),
    ], fill=(7, 5, 3, 252))
    dc.line([(int(W * 0.76) * SS, int(H * 0.115) * SS + by), (int(W * 0.90) * SS, int(H * 0.55) * SS + by)], fill=rim_c, width=3)

    # Lower car door panels & exterior body beltline below y = H*0.625 (keeps Aji's belly-clutching hand visible!)
    sill_y = int(H * 0.625) * SS + by
    dc.polygon([
        (0, sill_y),
        (int(W * 0.74) * SS, sill_y),
        (int(W * 0.92) * SS, int(H * 0.555) * SS + by),
        (W * SS, int(H * 0.555) * SS + by),
        (W * SS, H * SS),
        (0, H * SS),
    ], fill=(7, 5, 3, 255))
    dc.line([(int(W * 0.085) * SS, sill_y), (int(W * 0.735) * SS, sill_y)], fill=rim_c, width=3)
    # Subtle door interior armrest strip
    dc.rounded_rectangle([int(W * 0.16) * SS, sill_y + 18 * SS, int(W * 0.34) * SS, sill_y + 34 * SS], radius=6 * SS, fill=(15, 11, 8, 220))
    dc.rounded_rectangle([int(W * 0.49) * SS, sill_y + 18 * SS, int(W * 0.68) * SS, sill_y + 34 * SS], radius=6 * SS, fill=(15, 11, 8, 220))

    # 1998 Dashboard hood + recessed side-profile speedometer binnacle + steering column + tilted wheel
    dc.polygon([
        (int(W * 0.725) * SS, int(H * 0.505) * SS + by),
        (int(W * 0.895) * SS, int(H * 0.525) * SS + by),
        (int(W * 0.945) * SS, int(H * 0.640) * SS + by),
        (int(W * 0.715) * SS, int(H * 0.640) * SS + by),
    ], fill=(11, 8, 5, 255))
    dc.line([(int(W * 0.725) * SS, int(H * 0.505) * SS + by), (int(W * 0.895) * SS, int(H * 0.525) * SS + by)], fill=rim_c, width=3)
    # Recessed speedometer visor + subtle amber/green backlit cluster slit in side profile
    dc.polygon([
        (int(W * 0.738) * SS, int(H * 0.518) * SS + by),
        (int(W * 0.785) * SS, int(H * 0.492) * SS + by),
        (int(W * 0.835) * SS, int(H * 0.520) * SS + by),
    ], fill=(16, 12, 8, 255))
    dc.line([(int(W * 0.742) * SS, int(H * 0.517) * SS + by), (int(W * 0.785) * SS, int(H * 0.492) * SS + by)], fill=rim_c, width=2)
    dc.polygon([
        (int(W * 0.748) * SS, int(H * 0.515) * SS + by),
        (int(W * 0.758) * SS, int(H * 0.506) * SS + by),
        (int(W * 0.756) * SS, int(H * 0.548) * SS + by),
        (int(W * 0.745) * SS, int(H * 0.548) * SS + by),
    ], fill=(225, 178, 86, 185))
    dc.line([(int(W * 0.766) * SS, int(H * 0.534) * SS + by), (int(W * 0.808) * SS, int(H * 0.538) * SS + by)], fill=(125, 185, 115, 145), width=4 * SS)

    # Steering column shaft + angled side-profile steering wheel aligned directly to Aji's forward hand!
    dc.line([(int(W * 0.755) * SS, int(H * 0.545) * SS + by), (int(W * 0.700) * SS, int(H * 0.485) * SS + by)], fill=(15, 11, 8, 255), width=11 * SS)
    sw_img = Image.new("RGBA", (150 * SS, 150 * SS), (0, 0, 0, 0))
    dsw = ImageDraw.Draw(sw_img)
    cx_w, cy_w = 75 * SS, 75 * SS
    dsw.ellipse([cx_w - 15 * SS, cy_w - 56 * SS, cx_w + 15 * SS, cy_w + 56 * SS], outline=(16, 12, 8, 255), width=11 * SS)
    dsw.ellipse([cx_w - 15 * SS, cy_w - 56 * SS, cx_w + 15 * SS, cy_w + 56 * SS], outline=(155, 142, 122, 125), width=2)
    dsw.line([(cx_w, cy_w - 50 * SS), (cx_w, cy_w + 50 * SS)], fill=(16, 12, 8, 255), width=6 * SS)
    dsw.ellipse([cx_w - 9 * SS, cy_w - 14 * SS, cx_w + 9 * SS, cy_w + 14 * SS], fill=(20, 15, 10, 255))
    sw_rot = sw_img.rotate(26, resample=Image.Resampling.BICUBIC)
    cab.alpha_composite(sw_rot, dest=(int((W * 0.698 - 75) * SS), int((H * 0.482 - 75) * SS) + by))

    bg.alpha_composite(cab.resize((W, H), Image.Resampling.LANCZOS))
    return bg


def draw_staredown_aji_closeup(base_img, mode, t=0.0):
    """
    Fix #10: Realistic 2x anti-aliased dark chiaroscuro close-up side-profile of Aji on lower-left,
    craning UP-RIGHT in silent dread (natural curved facial contour, NO cartoonish eye/nose!),
    lit by cold pale moonlight/ghost rim-light.
    """
    pal = PALETTES[mode]
    bx0, by0, bx1, by1 = 20, int(H * 0.40), int(W * 0.62), H
    bw, bh = bx1 - bx0, by1 - by0
    SS = 2
    mask_2x = Image.new("L", (bw * SS, bh * SS), 0)
    d = ImageDraw.Draw(mask_2x)

    def pt(x, y):
        return ((x - bx0) * SS, (y - by0) * SS)

    cx, cy = int(W * 0.37), int(H * 0.73)
    trem = math.sin(t * 24.0) * 1.2
    hx, hy = cx + trem, cy + trem * 0.6

    # Shoulders & collared 1998 jacket rising from bottom-left
    d.polygon([pt(bx0 - 20, H + 20), pt(cx - 105, cy + 48), pt(cx + 35, cy + 68), pt(cx + 115, H + 20)], fill=255)
    # Neck craning sharply up-right toward the ghost directly above
    d.polygon([pt(cx - 48, cy + 64), pt(hx - 48, hy + 8), pt(hx + 16, hy + 38), pt(cx + 26, cy + 78)], fill=255)
    # Organic cranium
    d.ellipse([pt(hx - 68, hy - 84)[0], pt(hx - 68, hy - 84)[1], pt(hx + 62, hy + 52)[0], pt(hx + 62, hy + 52)[1]], fill=255)
    # Smooth, natural upturned human facial profile looking steeply UP at the ghost above
    d.polygon([
        pt(hx - 20, hy - 82),  # hair/forehead
        pt(hx + 22, hy - 82),  # forehead tilted up
        pt(hx + 44, hy - 68),  # brow
        pt(hx + 50, hy - 62),  # nasal bridge dip
        pt(hx + 68, hy - 74),  # upturned nose tip pointing UP-RIGHT!
        pt(hx + 68, hy - 58),  # under nose
        pt(hx + 74, hy - 52),  # upper lip
        pt(hx + 70, hy - 42),  # parted terrified mouth
        pt(hx + 80, hy - 36),  # lower lip
        pt(hx + 82, hy - 14),  # chin curve
        pt(hx + 56, hy + 28),  # jawline
        pt(hx - 14, hy + 46),
    ], fill=255)
    # Natural 1998 male hair silhouette on back of head
    d.polygon([pt(hx - 76, hy + 10), pt(hx - 78, hy - 46), pt(hx - 38, hy - 88), pt(hx + 10, hy - 88), pt(hx - 18, hy - 54)], fill=255)

    m_2x = np.asarray(mask_2x, dtype=np.float32) / 255.0
    sub_m = cv2.resize(m_2x, (bw, bh), interpolation=cv2.INTER_AREA)
    sub_m = cv2.GaussianBlur(sub_m, (0, 0), 1.1)
    sub_m = np.clip((sub_m - 0.12) / 0.76, 0.0, 1.0)

    # Strong cold pale rim-light coming from UPPER-RIGHT/ABOVE (the white ghost inches above him!)
    shifted = np.roll(np.roll(sub_m, 7, axis=0), -5, axis=1)
    rim = cv2.GaussianBlur(np.clip(sub_m - shifted, 0.0, 1.0), (0, 0), 2.0) * sub_m

    gx = np.linspace(0.0, 1.0, bw, dtype=np.float32)[None, :]
    lit_grad = (gx ** 2.4)[:, :, None]
    body_rgb = pal["char_dark"] * (1.0 - lit_grad) + np.array([28, 30, 32], dtype=np.float32) * lit_grad
    body_rgb = body_rgb + rim[:, :, None] * 0.92 * np.array([218, 226, 234], dtype=np.float32)
    body_rgb = np.clip(body_rgb, 0, 255).astype(np.uint8)
    patch = Image.fromarray(np.dstack([body_rgb, np.clip(sub_m * 255.0, 0, 255).astype(np.uint8)]))
    base_img.alpha_composite(patch, dest=(bx0, by0))

    # Subtle, realistic dark eye socket + tiny narrow terrified eye glint looking UP!
    ed = ImageDraw.Draw(base_img)
    ex, ey = int(hx + 34), int(hy - 56)
    ed.polygon([(ex - 8, ey + 3), (ex, ey - 5), (ex + 8, ey - 3), (ex + 1, ey + 3)], fill=(185, 192, 198, 175))
    ed.ellipse([ex - 1, ey - 4, ex + 4, ey], fill=(10, 10, 12, 255))
    ed.ellipse([ex + 1, ey - 3, ex + 3, ey - 1], fill=(245, 248, 252, 230))


def draw_staredown_ghost_closeup(base_img, gx, t=0.0):
    """
    Fix #10 (06:09): 100% ink-wash caricature hanging corpse (NO plain-2D torso!).
    Her tattered white illustrated body & straight neck hang limp from the top edge,
    face rotated CCW to gaze straight DOWN-LEFT directly into upturned Aji's eyes,
    with organic ink-wash black hair cascading strictly straight DOWNWARD.
    """
    if GHOST_SIDE_FACE_RGBA is None:
        return
    sway = math.sin(t * 1.9) * 3.0
    cx = gx + sway

    # Position rotated 100% ink-wash corpse so tattered white upper torso exits cleanly above top edge (y < 0)
    # and her inverted pale face hangs very close directly above & right of Aji's upturned head, eye-to-eye!
    gw, gh = GHOST_SIDE_FACE_RGBA.size
    fx_dest = int(cx - gw * 0.30)
    fy_dest = int(-gh * 0.51)

    # Organic ink-wash pitch-black hair cascading STRICTLY STRAIGHT DOWNWARD across her FULL inverted scalp & back of head!
    dh_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ddh = ImageDraw.Draw(dh_ov)
    rng_sh = np.random.default_rng(609)
    scalp_cx = int(fx_dest + gw * 0.44)
    scalp_cy = int(fy_dest + gh * 0.87)
    for j in range(135):
        rel = rng_sh.uniform(-0.82, 1.00)
        hx_s = int(scalp_cx + rel * 116)
        # Follow the curved contour of her inverted forehead -> crown -> back-right skull!
        y0_s = int(scalp_cy - 30 * math.cos(rel * 1.45) - 22 * max(0.0, rel) + rng_sh.uniform(-16, 12))
        w1 = rng_sh.uniform(-12, 12) + math.sin(t * 2.1 + j * 0.55) * 4.5
        w2 = rng_sh.uniform(-20, 20) + math.sin(t * 1.8 + j * 0.72 + 1.1) * 8.5
        w3 = rng_sh.uniform(-24, 24) + math.sin(t * 1.6 + j * 0.88 + 2.0) * 11.0
        pts = [
            (hx_s, y0_s),
            (hx_s + w1 * 0.5, y0_s + 100),
            (hx_s + w2, y0_s + 220),
            (hx_s + w3, H + 20),
        ]
        # Denser pitch-black mass in core, wispy tapered edges matching ink-wash brush strokes
        edge_fade = 1.0 - 0.45 * (abs(rel) ** 2.2)
        alpha_s = int(rng_sh.uniform(175, 245) * edge_fade)
        width_s = int(rng_sh.uniform(2, 6) if abs(rel) < 0.75 else rng_sh.uniform(1, 4))
        ddh.line(pts, fill=(5, 4, 4, alpha_s), width=width_s)
        # Pale ink-wash hair highlight wisps matching ghost_side_full.jpg brushwork
        if j % 5 == 0:
            ddh.line([(px + 2, py) for px, py in pts], fill=(115, 114, 108, int(rng_sh.uniform(55, 115) * edge_fade)), width=1)
    dh_ov = dh_ov.filter(ImageFilter.GaussianBlur(radius=0.6))
    base_img.alpha_composite(dh_ov)

    # Composite 100% ink-wash corpse (torso + straight neck + inverted CCW face) cleanly in front!
    dx = max(0, fx_dest)
    dy = max(0, fy_dest)
    sx = max(0, -fx_dest)
    sy = max(0, -fy_dest)
    if sx < gw and sy < gh and dx < W and dy < H:
        base_img.alpha_composite(GHOST_SIDE_FACE_RGBA, dest=(dx, dy), source=(sx, sy))


def draw_ghost_vertical_side_25d(base_img, cx, top_y, foot_to_head_len=315.0, t=0.0):
    """
    2x supersampled, anatomically proportional STRAIGHT-VERTICAL upside-down WHITE female ghost
    in strict 100% LEFT-facing side profile (opposite Aji's right-facing crouch):
      - Single visible side-profile bare foot & leg clinging to top bamboo branch (toes pointing LEFT)
      - Proportional inverted female torso draped in tattered corpse-white shroud/dress
      - Visible hanging pale side-profile arm & hand dangling straight down beside her torso
      - Slender neck + inverted LEFT-facing pale skull/face (chin UP, forehead DOWN, dark hollow eye
        glinting straight LEFT into Aji's upturned eyes, parted dark screaming mouth)
      - Long pitch-black hair cascading straight DOWNWARD past Aji's face!
    """
    L = float(foot_to_head_len)
    s = L / 315.0
    sway = math.sin(t * 1.9) * 3.0 * s
    gx = cx + sway

    # Bounding box covering vertical body + hair tail + pale outer aura
    bx0 = max(0, int(gx - 125 * s))
    bx1 = min(W, int(gx + 115 * s))
    by0 = max(0, int(top_y - 26 * s))
    by1 = min(H, int(top_y + L + 185 * s))
    bw, bh = bx1 - bx0, by1 - by0
    if bw <= 4 or bh <= 4:
        return

    SS = 2
    mask_2x = Image.new("L", (bw * SS, bh * SS), 0)
    d = ImageDraw.Draw(mask_2x)

    def pt(x, y):
        return ((x - bx0) * SS, (y - by0) * SS)

    def poly_g(pts, fill=255):
        d.polygon([pt(px, py) for px, py in pts], fill=fill)

    def ell_g(x0e, y0e, x1e, y1e, fill=255):
        p0, p1 = pt(x0e, y0e), pt(x1e, y1e)
        d.ellipse([min(p0[0], p1[0]), min(p0[1], p1[1]), max(p0[0], p1[0]), max(p0[1], p1[1])], fill=fill)

    def limb_g(p1, p2, r1, r2):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        dist = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / dist, dx / dist
        poly_g([
            (p1[0] + nx * r1, p1[1] + ny * r1),
            (p2[0] + nx * r2, p2[1] + ny * r2),
            (p2[0] - nx * r2, p2[1] - ny * r2),
            (p1[0] - nx * r1, p1[1] - ny * r1),
        ])
        ell_g(p1[0] - r1, p1[1] - r1, p1[0] + r1, p1[1] + r1)
        ell_g(p2[0] - r2, p2[1] - r2, p2[0] + r2, p2[1] + r2)

    # 1. SINGLE VISIBLE SIDE-PROFILE FOOT & LEG (kaki kanan saja!) clinging to branch at top_y, toes LEFT!
    ank_x, ank_y = gx + 4 * s, top_y + 12 * s
    poly_g([
        (gx + 11 * s, top_y - 10 * s),
        (gx + 11 * s, top_y + 6 * s),
        (gx - 22 * s, top_y + 9 * s),
        (gx - 24 * s, top_y + 2 * s),
        (gx - 6 * s, top_y - 5 * s),
        (gx - 3 * s, top_y - 12 * s),
    ])
    knee_x, knee_y = gx + 1 * s, top_y + 76 * s
    hip_x, hip_y = gx + 4 * s, top_y + 134 * s
    limb_g((ank_x, ank_y), (gx + 5 * s, top_y + 44 * s), 5.5 * s, 9.5 * s)
    limb_g((gx + 5 * s, top_y + 44 * s), (knee_x, knee_y), 9.5 * s, 8.2 * s)
    limb_g((knee_x, knee_y), (hip_x, hip_y), 8.5 * s, 14.0 * s)

    # 2. PROPORTIONAL UPSIDE-DOWN SIDE-PROFILE FEMALE BODY & TATTERED WHITE DRESS (facing LEFT)
    sh_x, sh_y = gx + 2 * s, top_y + 236 * s
    poly_g([
        (hip_x - 16 * s, top_y + 88 * s),
        (hip_x - 10 * s, top_y + 106 * s),
        (hip_x - 19 * s, top_y + 94 * s),
        (hip_x - 18 * s, top_y + 138 * s),
        (gx - 12 * s, top_y + 178 * s),
        (gx - 19 * s, top_y + 210 * s),
        (sh_x - 15 * s, sh_y + 4 * s),
        (sh_x - 19 * s, sh_y + 22 * s),
        (sh_x - 8 * s, sh_y + 10 * s),
        (sh_x + 15 * s, sh_y + 14 * s),
        (sh_x + 21 * s, sh_y + 26 * s),
        (gx + 20 * s, top_y + 195 * s),
        (gx + 16 * s, top_y + 162 * s),
        (hip_x + 20 * s, top_y + 124 * s),
        (hip_x + 23 * s, top_y + 98 * s),
        (hip_x + 10 * s, top_y + 114 * s),
        (hip_x + 2 * s, top_y + 90 * s),
    ])

    # 3. VISIBLE HANGING SIDE-PROFILE ARM & BONY HAND clearly extended slightly forward-left in front of hair!
    elb_x, elb_y = sh_x - 22 * s, sh_y + 42 * s
    wri_x, wri_y = sh_x - 25 * s, sh_y + 84 * s
    limb_g((sh_x - 10 * s, sh_y + 4 * s), (elb_x, elb_y), 7.2 * s, 5.2 * s)
    limb_g((elb_x, elb_y), (wri_x, wri_y), 5.2 * s, 3.8 * s)
    poly_g([
        (wri_x - 4 * s, wri_y),
        (wri_x + 4 * s, wri_y),
        (wri_x + 5 * s, wri_y + 13 * s),
        (wri_x - 5 * s, wri_y + 13 * s),
    ])
    for fi, fdx in enumerate((-4, -1, 2, 5)):
        flen = (13 if fi in (1, 2) else 10) * s
        limb_g((wri_x + fdx * s, wri_y + 12 * s), (wri_x + (fdx - 1) * s, wri_y + 12 * s + flen), 1.4 * s, 0.9 * s)

    # 4. SLENDER NECK & INVERTED LEFT-FACING SKULL BASE
    nk_x, nk_y = sh_x + 1 * s, sh_y + 18 * s
    limb_g((sh_x, sh_y), (nk_x, nk_y), 7.2 * s, 6.2 * s)
    hx, hy = nk_x - 4 * s, nk_y + 24 * s
    hr = 20.0 * s
    ell_g(hx - hr * 0.80, hy - hr * 0.95, hx + hr * 1.00, hy + hr * 0.95)

    # 5. Downsample 2x mask -> silky-smooth 2.5D pale corpse-white shading + eerie ghostly aura!
    m_2x = np.asarray(mask_2x, dtype=np.float32) / 255.0
    sub_m = cv2.resize(m_2x, (bw, bh), interpolation=cv2.INTER_AREA)
    sub_m = cv2.GaussianBlur(sub_m, (0, 0), 0.5)

    aura_2d = cv2.GaussianBlur(sub_m, (0, 0), 14.0) * 0.45
    aura_rgb = np.zeros((bh, bw, 3), dtype=np.float32)
    aura_rgb[:, :] = np.array([228, 234, 240], dtype=np.float32)
    aura_patch = Image.fromarray(np.dstack([aura_rgb.astype(np.uint8), np.clip(aura_2d * 255.0, 0, 255).astype(np.uint8)]))
    base_img.alpha_composite(aura_patch, dest=(bx0, by0))

    # Rich chiaroscuro ink-wash volume shading on pale shroud (bright pale on LEFT, deeper corpse-grey on RIGHT)
    gx_norm = (1.0 - np.linspace(0.0, 1.0, bw, dtype=np.float32))[None, :]
    fold_wave = 0.5 + 0.5 * np.sin(np.linspace(0, 6.0 * math.pi, bw, dtype=np.float32))[None, :]
    lit = np.clip(0.18 + 0.68 * (gx_norm ** 1.35) + 0.16 * fold_wave, 0.0, 1.0)[:, :, None]
    pale_hi = np.array([238, 235, 226], dtype=np.float32)
    pale_sh = np.array([102, 100, 95], dtype=np.float32)
    body_rgb = pale_sh * (1.0 - lit) + pale_hi * lit

    shifted = np.roll(np.roll(sub_m, -2, axis=0), 3, axis=1)
    rim = cv2.GaussianBlur(np.clip(sub_m - shifted, 0.0, 1.0), (0, 0), 1.1) * sub_m
    body_rgb = np.clip(body_rgb + rim[:, :, None] * 42.0, 0, 255).astype(np.uint8)
    ghost_patch = Image.fromarray(np.dstack([body_rgb, np.clip(sub_m * 255.0, 0, 255).astype(np.uint8)]))
    base_img.alpha_composite(ghost_patch, dest=(bx0, by0))

    # 6. Composite rich ink-wash inverted LEFT-facing head + dark sleeve/arm shadow + organic cascading black hair!
    det = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dd = ImageDraw.Draw(det)

    # Subtle dark fabric fold lines on tattered white dress
    for fdx, fy0, fy1 in [(-5, 132, 224), (3, 122, 232), (10, 134, 218)]:
        dd.line([(gx + fdx * s, top_y + fy0 * s), (gx + (fdx - 2) * s, top_y + fy1 * s)], fill=(48, 46, 43, 72), width=max(1, int(2 * s)))

    if GHOST_MINI_HEAD_RGBA is not None:
        mh_w = max(16, int(round(62 * s)))
        mh_h = max(16, int(round(56 * s)))
        mh_img = GHOST_MINI_HEAD_RGBA.resize((mh_w, mh_h), Image.Resampling.LANCZOS)
        det.alpha_composite(mh_img, dest=(int(hx - mh_w * 0.56), int(hy - mh_h * 0.50)))

    # Long, organic, varied-height pitch-black hair cascading straight DOWNWARD from her inverted forehead & back of scalp!
    rng_h = np.random.default_rng(557)
    for hi in range(44):
        rel = rng_h.uniform(-0.48, 0.96)
        x0_h = hx + rel * hr
        y0_h = hy + (0.20 + 0.62 * math.cos(rel * 1.1)) * hr
        hlen = rng_h.uniform(105, 178) * s
        pts_h = [(x0_h, y0_h)]
        for hk in range(1, 7):
            hf = hk / 6.0
            px_h = x0_h + math.sin(t * 2.5 + hi * 0.6 + hf * 2.5) * (4.5 * hf * s) + rng_h.uniform(-3.5, 3.5) * hf * s
            pts_h.append((px_h, y0_h + hlen * hf))
        c_v = int(rng_h.uniform(4, 14))
        dd.line(pts_h, fill=(c_v, c_v, c_v, 238), width=max(1, int(rng_h.uniform(2.0, 4.0) * s)))

    # Subtle dark shadow line separating hanging front arm from hair/dress so pale arm & hand stay clearly visible!
    dd.line([(sh_x - 6 * s, sh_y + 12 * s), (elb_x + 5 * s, elb_y), (wri_x + 5 * s, wri_y + 4 * s)], fill=(28, 26, 24, 150), width=max(2, int(3 * s)))

    base_img.alpha_composite(det)


def draw_pov_hair_and_hand(base_img, mode, t=0.0, drop_frac=1.0, show_hand=False, pull_phase=0.0, tilt_up=0.0):
    """
    1st-person POV:
    - Thick messy pitch-black hair hanging straight down 10cm in front of Aji's face (lens).
    - Optional 1st-person rim-lit human hand reaching in from bottom-right to grab & tug the hair!
    - Optional upward tilt (tilt_up 0..1) leading directly into the upside-down white ghost face reveal.
    """
    pal = PALETTES[mode]
    # Vertical camera tilt offset when Aji slowly looks UP
    vy = int(tilt_up * 260)

    # 1. Hair bundle dangling right in front of the camera lens
    hair_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dh = ImageDraw.Draw(hair_layer)
    rng = np.random.default_rng(612)

    # Hand grip anchor when pulling
    tug_x = math.sin(pull_phase * 7.5) * 22.0 if show_hand else 0.0
    tug_y = abs(math.sin(pull_phase * 7.5)) * 18.0 if show_hand else 0.0
    grip_x = int(W * 0.51 + tug_x)
    grip_y = int(H * 0.49 + tug_y + vy)

    for i in range(62):
        spread = rng.normal(0.0, 68.0)
        x0 = W * 0.50 + spread
        base_len = rng.uniform(360, 560) * drop_frac
        w = int(rng.uniform(2.5, 7.5))
        grabbed = show_hand and (abs(spread) < 55.0)
        pts = [(x0, -40)]
        for k in range(1, 9):
            f = k / 8.0
            py = -40 + (base_len + vy * 0.7) * f
            sway = math.sin(t * 2.3 + i * 0.45 + f * 2.4) * (10.0 * f)
            px = x0 + sway + rng.uniform(-5, 5) * f
            if grabbed:
                # Pull grabbed strands tightly through Aji's fist!
                dist_grip = abs(py - grip_y)
                pull_w = max(0.0, 1.0 - dist_grip / 210.0)
                px = px * (1.0 - pull_w * 0.78) + grip_x * (pull_w * 0.78)
                py += tug_y * pull_w
            pts.append((px, py))
        # Subtle sheen on dark hair strands so they read in 2.5D depth
        c_val = int(rng.uniform(4, 15))
        dh.line(pts, fill=(c_val, c_val - 1, c_val - 2, 245), width=w)
        if i % 5 == 0:
            dh.line([(p[0] + 1, p[1]) for p in pts], fill=(int(pal["rim_col"][0] * 0.35), int(pal["rim_col"][1] * 0.35), int(pal["rim_col"][2] * 0.35), 42), width=1)

    # Slight foreground lens blur on outermost hair strands for 10cm macro depth
    base_img.alpha_composite(hair_layer)

    # 2. 1st-Person Sculpted 2x Anti-Aliased Rim-Lit Hand & Forearm reaching from bottom-right!
    if show_hand and tilt_up < 0.75:
        hand_drop = int(max(0.0, (tilt_up - 0.15) / 0.60) * 320)
        ax0, ay0 = int(W * 0.86), H + 40 + hand_drop
        wx, wy = grip_x + 56, grip_y + 38 + hand_drop
        gx, gy = grip_x + 4, grip_y + hand_drop

        hx0 = max(0, min(gx - 55, wx - 45) - 10)
        hx1 = min(W, max(ax0 + 60, gx + 40) + 10)
        hy0 = max(0, min(gy - 50, wy - 40) - 10)
        hy1 = H
        hbw, hbh = hx1 - hx0, hy1 - hy0
        if hbw > 4 and hbh > 4:
            SS = 2
            h_mask_2x = Image.new("L", (hbw * SS, hbh * SS), 0)
            dm = ImageDraw.Draw(h_mask_2x)

            def hp(x, y):
                return ((x - hx0) * SS, (y - hy0) * SS)

            dm.polygon([hp(ax0 - 44, ay0), hp(ax0 + 50, ay0), hp(wx + 24, wy - 14), hp(wx - 22, wy + 22)], fill=255)
            dm.polygon([hp(wx - 22, wy + 22), hp(wx + 24, wy - 14), hp(gx + 16, gy - 26), hp(gx - 22, gy - 16), hp(gx - 18, gy + 16), hp(gx + 18, gy + 26)], fill=255)
            for fi, dy_f in enumerate((-18, -5, 8, 20)):
                fx = gx - 24 + (fi % 2) * 3
                fy = gy + dy_f
                p0, p1 = hp(fx - 14, fy - 7), hp(gx + 14, fy + 7)
                dm.rounded_rectangle([p0[0], p0[1], p1[0], p1[1]], radius=6 * SS, fill=255)
            dm.polygon([hp(wx - 16, wy - 18), hp(gx - 6, gy - 34), hp(gx - 28, gy - 24), hp(gx - 22, gy - 10), hp(wx - 6, wy - 6)], fill=255)

            m_2x = np.asarray(h_mask_2x, dtype=np.float32) / 255.0
            sub_m = cv2.resize(m_2x, (hbw, hbh), interpolation=cv2.INTER_AREA)
            sub_m = cv2.GaussianBlur(sub_m, (0, 0), 0.45)

            shifted = np.roll(np.roll(sub_m, 4, axis=0), 4, axis=1)
            rim = cv2.GaussianBlur(np.clip(sub_m - shifted, 0.0, 1.0), (0, 0), 1.6) * sub_m
            lit = (1.0 - np.linspace(0.0, 1.0, hbw, dtype=np.float32)[None, :]) ** 1.6
            body = pal["char_dark"] * (1.0 - lit[:, :, None]) + pal["char_lit"] * lit[:, :, None]
            body = np.clip(body + rim[:, :, None] * 0.78 * pal["rim_col"], 0, 255).astype(np.uint8)
            hand_rgba = Image.fromarray(np.dstack([body, np.clip(sub_m * 255.0, 0, 255).astype(np.uint8)]))
            base_img.alpha_composite(hand_rgba, dest=(hx0, hy0))

        # Draw a few dark hair strands passing OVER the fingers so it looks truly grabbed!
        over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dov = ImageDraw.Draw(over)
        for j in range(10):
            ox = grip_x - 16 + j * 3.5
            dov.line([(ox, grip_y - 45 + hand_drop), (ox + math.sin(t * 4 + j) * 4, grip_y + 115 + hand_drop)], fill=(6, 4, 3, 230), width=3)
        base_img.alpha_composite(over)


def draw_bokeh_foreground(mode, seed=1):
    """Build L4 near-foreground heavily blurred bokeh bamboo/foliage framing left & right edges."""
    fg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(fg)
    col = (5, 3, 2, 235)
    # Left near-lens bamboo & drooping leaves
    draw_bamboo_stalk(d, 22, H + 30, -30, 28, 35, col, seed=900 + seed, leaves=True)
    draw_bamboo_stalk(d, 78, H + 30, -30, 18, -22, col, seed=910 + seed, leaves=True)
    # Right near-lens bamboo & drooping leaves
    draw_bamboo_stalk(d, W - 26, H + 30, -30, 30, -38, col, seed=920 + seed, leaves=True)
    draw_bamboo_stalk(d, W - 82, H + 30, -30, 18, 25, col, seed=930 + seed, leaves=True)
    return fg.filter(ImageFilter.GaussianBlur(radius=7.5))


def draw_brand_watermark(d, pos_key, alpha=102):
    """
    Draw strategic anti-crop brand watermark: 'FJRX Niskala'
    Placed inside inner-safe anchors (hard to crop out, subtle & cinematic).
    """
    coords = {
        "top_left":  (88, 62),
        "top_right": (W - 255, 62),
        "mid_left":  (88, int(H * 0.48)),
        "bot_right": (W - 262, int(H * 0.72)),
    }.get(pos_key, (88, 62))
    x, y = coords

    # Small minimalist crescent/diamond mark
    sh_col = (0, 0, 0, int(alpha * 0.9))
    fg_col = (232, 218, 192, alpha)
    accent = (205, 174, 118, alpha)

    d.polygon([(x + 6, y + 4), (x + 12, y + 11), (x + 6, y + 18), (x, y + 11)], fill=accent)
    tx1 = x + 20
    d.text((tx1 + 1, y + 2), BRAND_PREFIX, font=F_WM_BOLD, fill=sh_col)
    d.text((tx1, y + 1), BRAND_PREFIX, font=F_WM_BOLD, fill=fg_col)
    b1 = d.textbbox((0, 0), BRAND_PREFIX, font=F_WM_BOLD)
    tx2 = tx1 + (b1[2] - b1[0]) + 8
    d.text((tx2 + 1, y + 1), BRAND_SUFFIX, font=F_WM_SERIF, fill=sh_col)
    d.text((tx2, y), BRAND_SUFFIX, font=F_WM_SERIF, fill=accent)


def draw_overlays(img_rgb, t, mode, wm_pos, sub_info):
    arr = img_rgb.astype(np.float32)

    # Layer drifting volumetric mist across lower half (2.5D atmosphere)
    if mode in PALETTES:
        pal = PALETTES[mode]
        shift = int(t * 14.0) % W
        mist = np.roll(MIST_TEX, shift, axis=1)
        mist_band = np.clip((YY - H * 0.42) / (H * 0.45), 0.0, 1.0) * np.clip((H * 0.88 - YY) / (H * 0.16), 0.0, 1.0)
        m_alpha = (mist * mist_band * (0.20 if mode in ("B", "C") else 0.13))[:, :, None]
        arr = arr * (1.0 - m_alpha) + np.array(pal["mist_col"], dtype=np.float32) * m_alpha

    arr = arr * VIGNETTE_3 + GRAIN
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    im = Image.fromarray(arr).convert("RGBA")

    # Fine drifting dust motes
    if mode in PALETTES:
        dcol = PALETTES[mode]["dust_col"]
        dd = ImageDraw.Draw(im)
        for i in range(NUM_DUST):
            px = (DUST_X0[i] + DUST_VX[i] * t) % W
            py = (DUST_Y0[i] + DUST_VY[i] * t) % (H * 0.80)
            al = int(42 + 52 * (0.5 + 0.5 * math.sin(t * 1.9 + DUST_PH[i])))
            r = DUST_R[i]
            dd.ellipse([px - r, py - r, px + r, py + r], fill=(dcol[0], dcol[1], dcol[2], al))

    d = ImageDraw.Draw(im)

    # Top Episode Title
    spaced_title = "  ".join(list(TITLE_TEXT))
    tb = d.textbbox((0, 0), spaced_title, font=F_TITLE)
    tx = (W - (tb[2] - tb[0])) // 2
    d.text((tx + 1, 22), spaced_title, font=F_TITLE, fill=(0, 0, 0, 175))
    d.text((tx, 20), spaced_title, font=F_TITLE, fill=(200, 176, 136, 195))

    # Strategic Anti-Crop Brand Watermark: FJRX Niskala
    draw_brand_watermark(d, wm_pos, alpha=105)

    # Subtitles
    if sub_info is not None:
        speaker, text = sub_info
        lines = text.split("\n")
        is_dialog = speaker is not None
        txt_col = (226, 180, 102, 255) if is_dialog else (245, 243, 238, 255)
        line_h = 33
        base_y = H - 34 - len(lines) * line_h

        if is_dialog:
            sp_txt = " ".join(list(speaker.upper()))
            sb = d.textbbox((0, 0), sp_txt, font=F_SPEAKER)
            sx = (W - (sb[2] - sb[0])) // 2
            sy = base_y - 22
            d.line([(W // 2 - 90, sy - 6), (W // 2 + 90, sy - 6)], fill=(184, 149, 88, 90), width=1)
            d.text((sx + 1, sy + 1), sp_txt, font=F_SPEAKER, fill=(0, 0, 0, 210))
            d.text((sx, sy), sp_txt, font=F_SPEAKER, fill=(184, 149, 88, 235))

        for idx, line in enumerate(lines):
            lb = d.textbbox((0, 0), line, font=F_SUB)
            lx = (W - (lb[2] - lb[0])) // 2
            ly = base_y + idx * line_h
            for ox, oy in ((-1, 2), (1, 2), (0, 3)):
                d.text((lx + ox, ly + oy), line, font=F_SUB, fill=(0, 0, 0, 215))
            d.text((lx, ly), line, font=F_SUB, fill=txt_col)

    return np.asarray(im.convert("RGB"))


BG_CACHE = {}
BOKEH_CACHE = {}


def get_scene_bg_25d(scene_id, mode):
    key = (scene_id, mode)
    if key in BG_CACHE:
        return BG_CACHE[key]

    lcx, lcy = 0.50, 0.40
    if scene_id in ("banjar_road_1998", "car_driving_dark"):
        lcx, lcy = 0.72, 0.30
    elif scene_id in ("aji_kakak_sit_talk", "arrive_wedding_kakak"):
        lcx, lcy = 0.50, 0.48

    bg = Image.fromarray(make_kelir_bg(mode, lcx, lcy)).convert("RGBA")
    pal = PALETTES[mode]
    rim_rgba = (int(pal["rim_col"][0]), int(pal["rim_col"][1]), int(pal["rim_col"][2]), 48)

    # L1: Far blurred environment
    far = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    df = ImageDraw.Draw(far)
    indoor = scene_id in ("wedding_house_bandung", "arrive_wedding_kakak", "aji_kakak_sit_talk")

    if not indoor:
        if mode in ("B", "C") and scene_id not in ("hair_dangling_close", "ghost_white_reveal"):
            mx, my = int(W * 0.76), int(H * 0.21)
            df.ellipse([mx - 38, my - 38, mx + 38, my + 38], fill=(224, 212, 184, 175))
        for i in range(16):
            bx = 40 + i * 82
            draw_bamboo_stalk(df, bx, int(H * 0.76), 5, 9, ((i % 3) - 1) * 35, pal["far_sil"], seed=100 + i)
        far = far.filter(ImageFilter.GaussianBlur(radius=4.2))
        bg.alpha_composite(far)

    # L2: Perspective ground plane + midground set
    if indoor:
        draw_perspective_ground(bg, mode, kind="wood_floor", light_cx=0.50)
        mid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dm = ImageDraw.Draw(mid)
        draw_wood_wall_25d(dm, pal)
        if scene_id == "arrive_wedding_kakak":
            dm.rectangle([W // 2 - 88, 130, W // 2 + 88, int(H * 0.73)], fill=(252, 215, 135, 185))
        bg.alpha_composite(mid)
    elif scene_id in ("pacilingan_explain", "flashback_pacilingan", "realize_only_bamboo",
                      "aji_pulls_hair_lookup", "ghost_upside_down_full", "aji_flees_pacilingan",
                      "haunting_ending_shot"):
        draw_perspective_ground(bg, mode, kind="pond", light_cx=0.52)
        mid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dm = ImageDraw.Draw(mid)
        for i in range(9):
            bx = 60 + i * 145
            draw_bamboo_stalk(dm, bx, int(H * 0.76), -30, 15, ((i % 2) * 2 - 1) * 38, pal["mid_sil"], rim_col=rim_rgba, seed=300 + i)
        # Upper overarching bamboo branch
        dm.line([(0, 48), (W * 0.52, 74), (W, 44)], fill=pal["fg_sil"], width=16)
        if scene_id not in ("realize_only_bamboo", "aji_pulls_hair_lookup"):
            draw_pacilingan_25d(dm, int(W * 0.54), int(H * 0.78), pal, scale=1.18)
        bg.alpha_composite(mid)
    else:
        draw_perspective_ground(bg, mode, kind="road", light_cx=lcx)
        mid = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dm = ImageDraw.Draw(mid)
        hor_y = int(H * 0.75)
        draw_bush_cluster(dm, 0, 410, hor_y, 92, pal["mid_sil"], seed=11)
        draw_bush_cluster(dm, 870, W, hor_y, 108, pal["mid_sil"], seed=12)
        if scene_id in ("aji_fajar_intro", "school_pickup_car"):
            dm.rectangle([90, 265, 440, hor_y], fill=pal["mid_sil"])
            dm.polygon([(50, 270), (265, 155), (480, 270)], fill=pal["mid_sil"])
            dm.rectangle([185, 335, 242, 412], fill=(248, 205, 118, 175))
            dm.rectangle([282, 335, 339, 412], fill=(248, 205, 118, 175))
        bg.alpha_composite(mid)

    BG_CACHE[key] = bg
    return bg


def render_frame_25d(t):
    scene_start, scene_end, scene_id, mode, cam_style, wm_pos = SCENES[-1]
    for s in SCENES:
        if s[0] <= t < s[1]:
            scene_start, scene_end, scene_id, mode, cam_style, wm_pos = s
            break

    dur = max(0.01, scene_end - scene_start)
    lt = t - scene_start
    p = np.clip(lt / dur, 0.0, 1.0)

    if scene_id == "tamat_card":
        im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
        d = ImageDraw.Draw(im)
        fade = min(1.0, lt / 1.2) * min(1.0, (dur - lt) / 1.0)
        v = int(240 * np.clip(fade, 0.0, 1.0))
        bb = d.textbbox((0, 0), "Tamat", font=F_TAMAT)
        d.text(((W - (bb[2] - bb[0])) // 2, (H - (bb[3] - bb[1])) // 2 - 15), "Tamat", font=F_TAMAT, fill=(v, int(v * 0.98), int(v * 0.94), 255))
        draw_brand_watermark(d, "bot_right", alpha=int(95 * np.clip(fade, 0.0, 1.0)))
        return np.asarray(im.convert("RGB"))

    sub_info = None
    for s0, s1, spk, txt in SUBTITLES:
        if s0 <= t < s1:
            sub_info = (spk, txt)
            break

    canvas = get_scene_bg_25d(scene_id, mode).copy()
    gy = int(H * 0.81)

    # --- Hero 2.5D Choreography (L3) ---
    if scene_id == "banjar_road_1998":
        draw_old_car_25d(canvas, int(W * (0.20 + 0.36 * p)), gy, mode, scale=0.72, facing=1, headlights=True, t=t)

    elif scene_id == "aji_fajar_intro":
        draw_humanoid_25d(canvas, int(W * 0.45), gy, mode, scale=1.18, facing=1, pose="stand", role="aji", t=t, light_dir=1)
        draw_humanoid_25d(canvas, int(W * 0.56), gy, mode, scale=1.18, facing=-1, pose="stand", role="fajar", t=t, light_dir=-1)

    elif scene_id == "wedding_house_bandung":
        draw_oil_lamp_25d(canvas, int(W * 0.52), gy - 18, t=t)
        draw_humanoid_25d(canvas, int(W * 0.32), gy, mode, scale=1.15, facing=1, pose="stand", role="kakak", t=t, light_dir=1)
        draw_humanoid_25d(canvas, int(W * 0.42), gy, mode, scale=1.15, facing=1, pose="stand", role="aji", t=t, light_dir=1)
        draw_humanoid_25d(canvas, int(W * 0.66), gy, mode, scale=1.12, facing=-1, pose="stand", role="kakak", t=t + 1.0, light_dir=-1)

    elif scene_id == "school_pickup_car":
        draw_humanoid_25d(canvas, int(W * (0.20 + 0.13 * p)), gy, mode, scale=0.95, facing=1, pose="walk", role="fajar", t=t, light_dir=1)
        draw_humanoid_25d(canvas, int(W * 0.40), gy, mode, scale=0.95, facing=-1, pose="stand", role="aji", t=t, light_dir=-1)
        draw_old_car_25d(canvas, int(W * 0.72), gy, mode, scale=0.96, facing=1, headlights=False, show_passengers=False, t=t)

    elif scene_id == "car_driving_dark":
        draw_old_car_25d(canvas, int(W * (0.28 + 0.28 * p)), gy, mode, scale=0.96, facing=1, headlights=True, show_passengers=True, t=t)

    elif scene_id == "car_pov_road":
        canvas = draw_car_pov_road(mode, t, p, scan_x=math.sin(t * 0.5) * 18.0)

    elif scene_id == "car_stomach_pain":
        # Fix #4: Creative 2-beat cabin drama — clutching stomach inside moving car, then scanning bushes from windshield!
        if p < 0.58:
            canvas = draw_car_cabin_pain(mode, t, p / 0.58)
        else:
            canvas = draw_car_pov_road(mode, t, (p - 0.58) / 0.42, scan_x=math.sin(lt * 1.6) * 65.0)

    elif scene_id == "pacilingan_explain":
        pass

    elif scene_id == "meet_warga_sawah":
        draw_old_car_25d(canvas, int(W * 0.23), gy, mode, scale=0.94, facing=1, headlights=True, show_passengers=True, fajar_only=True, t=t)
        draw_humanoid_25d(canvas, int(W * 0.54), gy, mode, scale=0.95, facing=1, pose="stand", role="aji", t=t, light_dir=-1)
        draw_humanoid_25d(canvas, int(W * 0.72), gy, mode, scale=0.95, facing=-1, pose=("point" if p > 0.35 else "stand"), role="warga", t=t, light_dir=-1)

    elif scene_id == "hidden_path_bushes":
        draw_old_car_25d(canvas, int(W * 0.32), gy, mode, scale=0.96, facing=1, headlights=True, show_passengers=True, t=t)

    elif scene_id == "aji_tells_fajar":
        draw_old_car_25d(canvas, int(W * 0.30), gy, mode, scale=0.96, facing=1, headlights=True, show_passengers=True, fajar_only=True, t=t)
        draw_humanoid_25d(canvas, int(W * 0.56), gy, mode, scale=0.96, facing=-1, pose="stand", role="aji", t=t, light_dir=-1)

    elif scene_id == "aji_walks_into_dark":
        # Fix #5: Aji walks into dark bushes & smoothly fades out mysteriously!
        draw_old_car_25d(canvas, int(W * 0.24), gy, mode, scale=0.94, facing=1, headlights=True, show_passengers=True, fajar_only=True, t=t)
        ax = int(W * (0.50 + 0.34 * p))
        fade_op = 1.0 if p < 0.28 else max(0.0, 1.0 - (p - 0.28) / 0.64) ** 1.4
        draw_humanoid_25d(canvas, ax, gy - int(24 * p), mode, scale=0.95 * (1.0 - 0.28 * p), facing=1, pose="walk", role="aji", t=t, light_dir=-1, opacity=fade_op)
        # Foreground bush & mist layer on right half swallowing Aji into darkness
        bush_ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dbo = ImageDraw.Draw(bush_ov)
        draw_bush_cluster(dbo, int(W * 0.60), W, gy + 12, 135, (6, 4, 2, 225), seed=55)
        bush_ov = bush_ov.filter(ImageFilter.GaussianBlur(radius=2.2))
        canvas.alpha_composite(bush_ov)

    elif scene_id == "fajar_waits_bamboo":
        draw_old_car_25d(canvas, int(W * 0.44), gy, mode, scale=0.98, facing=1, headlights=True, show_passengers=True, fajar_only=True, t=t)

    elif scene_id == "aji_runs_back_pale":
        draw_old_car_25d(canvas, int(W * 0.25), gy, mode, scale=0.95, facing=1, headlights=True, show_passengers=True, fajar_only=True, t=t)
        draw_humanoid_25d(canvas, int(W * (0.88 - 0.40 * p)), gy, mode, scale=0.96, facing=-1, pose="run", role="aji", t=t, light_dir=-1)

    elif scene_id == "fajar_asks_car_leave":
        draw_old_car_25d(canvas, int(W * (0.32 + 0.48 * (p ** 1.4))), gy, mode, scale=0.96, facing=1, headlights=True, show_passengers=True, t=t)

    elif scene_id == "arrive_wedding_kakak":
        draw_oil_lamp_25d(canvas, int(W * 0.50), gy - 20, t=t)
        draw_humanoid_25d(canvas, int(W * 0.41), gy, mode, scale=1.20, facing=1, pose="stand", role="kakak", t=t, light_dir=1)
        draw_humanoid_25d(canvas, int(W * 0.59), gy, mode, scale=1.20, facing=-1, pose="stomach_pain", role="aji", t=t, light_dir=-1)

    elif scene_id == "aji_kakak_sit_talk":
        draw_oil_lamp_25d(canvas, int(W * 0.50), gy - 20, t=t)
        draw_humanoid_25d(canvas, int(W * 0.39), gy, mode, scale=1.26, facing=1, pose="sit", role="kakak", t=t, light_dir=1)
        draw_humanoid_25d(canvas, int(W * 0.61), gy, mode, scale=1.26, facing=-1, pose="sit", role="aji", t=t, light_dir=-1)

    elif scene_id == "flashback_pacilingan":
        if p < 0.42:
            draw_humanoid_25d(canvas, int(W * (0.18 + 0.34 * (p / 0.42))), gy - 30, mode, scale=1.10, facing=1, pose="walk", role="aji", t=t, light_dir=1)
        else:
            draw_humanoid_25d(canvas, int(W * 0.54), gy - 30, mode, scale=1.10, facing=1, pose="crouch", role="aji", t=t, light_dir=1)

    elif scene_id == "hair_dangling_close":
        canvas = draw_pov_pacilingan_bg(mode)
        drop_frac = min(1.0, lt / 2.2) ** 0.7
        draw_pov_hair_and_hand(canvas, mode, t=t, drop_frac=drop_frac, show_hand=False)

    elif scene_id == "realize_only_bamboo":
        canvas = draw_pov_pacilingan_bg(mode)
        draw_pov_hair_and_hand(canvas, mode, t=t, drop_frac=1.0, show_hand=False)

    elif scene_id == "aji_pulls_hair_lookup":
        canvas = draw_pov_pacilingan_bg(mode)
        tilt_up = max(0.0, (p - 0.56) / 0.44) ** 1.2
        draw_pov_hair_and_hand(canvas, mode, t=t, drop_frac=1.0, show_hand=True, pull_phase=lt, tilt_up=tilt_up)

    elif scene_id == "ghost_white_reveal":
        # Fix #8: Valak-like terrifying upside-down pale ghost in nocturnal bamboo forest!
        if GHOST_VALAK_CLOSEUP is not None:
            arr = np.asarray(GHOST_VALAK_CLOSEUP, dtype=np.float32)
            pulse = 1.0 + 0.05 * math.sin(t * 7.5)
            canvas = Image.fromarray(np.clip(arr * pulse, 0, 255).astype(np.uint8)).convert("RGBA")

    elif scene_id == "ghost_upside_down_full":
        # Fix #9 (5:57): Aji stays crouching looking UP-RIGHT, while straight-vertical upside-down white ghost
        # hangs straight down from upper bamboo branch facing strictly LEFT, face-to-face very close to Aji!
        draw_humanoid_25d(canvas, int(W * 0.42), gy - 30, mode, scale=1.12, facing=1, pose="crouch", role="aji", t=t, light_dir=1, head_up=True)
        draw_ghost_vertical_side_25d(canvas, int(W * 0.468), top_y=64, foot_to_head_len=315.0, t=t)

    elif scene_id == "ghost_staredown_closeup":
        # Fix #10 (6:09 "Bayangkan..."): Straight-vertical upside-down ghost directly ABOVE upturned Aji!
        canvas = draw_pov_pacilingan_bg(mode)
        # Subtle eerie pale cold glow around ghost's inverted pale face directly above Aji
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dg = ImageDraw.Draw(glow)
        dg.ellipse([int(W * 0.31), int(H * 0.14), int(W * 0.72), int(H * 0.66)], fill=(215, 224, 232, 52))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=36))
        canvas.alpha_composite(glow)
        # Straight-vertical upper ghost hanging directly ABOVE Aji's upturned head (NOT hunched!)
        draw_staredown_ghost_closeup(canvas, gx=int(W * 0.45), t=t)
        # Lower-left: 2x AA close-up side profile of Aji craning sharply UP directly beneath her face!
        draw_staredown_aji_closeup(canvas, mode, t=t)

    elif scene_id == "aji_flees_pacilingan":
        draw_humanoid_25d(canvas, int(W * (0.50 - 0.46 * p)), gy - 14, mode, scale=1.12, facing=-1, pose="run", role="aji", t=t, light_dir=1)
        draw_ghost_vertical_side_25d(canvas, int(W * 0.485), top_y=64, foot_to_head_len=315.0, t=t)

    elif scene_id == "haunting_ending_shot":
        draw_ghost_vertical_side_25d(canvas, int(W * 0.485), top_y=64, foot_to_head_len=315.0, t=t)

    # L4: Near-Foreground Bokeh Framing (2.5D parallax lens depth!)
    indoor = scene_id in ("wedding_house_bandung", "arrive_wedding_kakak", "aji_kakak_sit_talk", "car_pov_road", "car_stomach_pain", "ghost_white_reveal", "ghost_staredown_closeup")
    if not indoor:
        if mode not in BOKEH_CACHE:
            BOKEH_CACHE[mode] = draw_bokeh_foreground(mode, seed=1)
        bk = BOKEH_CACHE[mode]
        bk_dx = int((p - 0.5) * (-42 if cam_style == "pan_right" else (42 if cam_style == "pan_left" else 16)))
        canvas.alpha_composite(bk, dest=(bk_dx, 0))

    rgb = np.asarray(canvas.convert("RGB"))

    # 2.5D Camera Motion
    zoom, dx, dy = 1.0, 0.0, 0.0
    if cam_style == "push_in":
        zoom = 1.0 + 0.07 * p
    elif cam_style == "slow_zoom":
        zoom = 1.0 + 0.05 * p
    elif cam_style == "pan_right":
        zoom, dx = 1.06, (p - 0.5) * 48.0
    elif cam_style == "pan_left":
        zoom, dx = 1.06, (0.5 - p) * 48.0
    elif cam_style == "tilt_up":
        zoom, dy = 1.08, (0.5 - p) * 44.0
    elif cam_style == "car_bump":
        zoom = 1.02 + 0.03 * p
        dy = math.sin(t * 11.0) * 3.0 + math.sin(t * 23.0) * 1.4
        dx = math.sin(t * 3.2) * 2.5
    elif cam_style == "horror_zoom":
        hb_pulse = 0.014 * max(0.0, math.sin(2 * math.pi * t / 0.32)) if scene_id == "ghost_staredown_closeup" else 0.0
        zoom = 1.04 + 0.12 * (p ** 0.7) + hb_pulse
        if lt < 2.2:
            dx = math.sin(t * 42.0) * 5.0 * (1.0 - lt / 2.2)
            dy = math.cos(t * 37.0) * 4.0 * (1.0 - lt / 2.2)
    elif cam_style in ("shake_push", "shake_pan"):
        zoom = 1.05 + 0.05 * p
        dx = math.sin(t * 28.0) * 3.0
        dy = math.cos(t * 24.0) * 2.5

    if zoom != 1.0 or dx != 0.0 or dy != 0.0:
        M = np.array([
            [zoom, 0.0, (1.0 - zoom) * W * 0.5 - dx],
            [0.0, zoom, (1.0 - zoom) * H * 0.45 - dy],
        ], dtype=np.float32)
        rgb = cv2.warpAffine(rgb, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    if t < 1.0:
        rgb = (rgb.astype(np.float32) * (t / 1.0)).astype(np.uint8)
    elif scene_id == "haunting_ending_shot" and (scene_end - t) < 1.2:
        rgb = (rgb.astype(np.float32) * max(0.0, (scene_end - t) / 1.2)).astype(np.uint8)

    return draw_overlays(rgb, t, mode, wm_pos, sub_info)


def render_preview_stills():
    """Render updated v2.1 preview contact sheet + 7 full-res QA stills."""
    out_dir = os.path.join(BASE_DIR, "stills_25d_v2")
    os.makedirs(out_dir, exist_ok=True)
    sample_times = [77.0, 94.0, 144.0, 196.0, 221.0, 272.0, 320.0, 357.0, 368.0, 386.0, 405.0, 446.0]
    sheet = Image.new("RGB", (640 * 4, 360 * 3))
    for idx, ts in enumerate(sample_times):
        fr = render_frame_25d(ts)
        im = Image.fromarray(fr).resize((640, 360), Image.Resampling.LANCZOS)
        r, c = divmod(idx, 4)
        sheet.paste(im, (c * 640, r * 360))
    sheet.save(os.path.join(out_dir, "stills_25d_v2_sheet.jpg"), quality=92)

    hd_picks = [
        ("01_car_pov_road.jpg", 77.0),
        ("02_stomach_pain_cabin.jpg", 94.0),
        ("03_warga_proportional_aa.jpg", 144.0),
        ("04_aji_fade_3m.jpg", 196.0),
        ("05_valak_bamboo_closeup.jpg", 368.0),
        ("06_side_full_557.jpg", 386.0),
        ("07_staredown_closeup_609.jpg", 405.0),
    ]
    for fname, ts in hd_picks:
        Image.fromarray(render_frame_25d(ts)).save(os.path.join(out_dir, fname), quality=94)
    print("Saved v2.1 preview stills in", out_dir)


def render_full_video_nvenc(audio_path, out_mp4):
    total_frames = int(TOTAL_DURATION * FPS)
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-i", audio_path,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        out_mp4
    ]
    print(f"Starting NVIDIA GPU (h264_nvenc) 2.5D render: {total_frames} frames -> {out_mp4}")
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for i in range(total_frames):
            fr = render_frame_25d(i / FPS)
            proc.stdin.write(fr.tobytes())
            if (i + 1) % 900 == 0 or i + 1 == total_frames:
                elapsed = time.time() - t0
                fps_eff = (i + 1) / max(0.01, elapsed)
                eta = (total_frames - (i + 1)) / max(0.01, fps_eff)
                print(f"Progress: {i+1}/{total_frames} ({100*(i+1)/total_frames:.1f}%) | {fps_eff:.1f} fps | ETA {eta:.0f}s", flush=True)
    finally:
        proc.stdin.close()
        ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg h264_nvenc failed with exit code {ret}")
    print(f"Render 2.5D complete in {time.time() - t0:.1f}s -> {out_mp4}")


def render_segment_nvenc(start_s, end_s, out_mp4):
    """Render only [start_s, end_s) video-only frames via h264_nvenc for fast splicing."""
    f0 = int(round(start_s * FPS))
    f1 = int(round(end_s * FPS))
    total = f1 - f0
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "warning",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{W}x{H}", "-pix_fmt", "rgb24", "-r", str(FPS),
        "-i", "-",
        "-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0",
        "-pix_fmt", "yuv420p",
        out_mp4
    ]
    print(f"Rendering segment [{start_s}s..{end_s}s) = {total} frames on GPU -> {out_mp4}")
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    try:
        for idx in range(total):
            fr = render_frame_25d((f0 + idx) / FPS)
            proc.stdin.write(fr.tobytes())
            if (idx + 1) % 300 == 0 or idx + 1 == total:
                elapsed = time.time() - t0
                print(f"Segment progress: {idx+1}/{total} ({100*(idx+1)/total:.1f}%) | {(idx+1)/max(0.01, elapsed):.1f} fps", flush=True)
    finally:
        proc.stdin.close()
        ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg segment h264_nvenc failed with exit code {ret}")
    print(f"Segment render complete in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--preview":
        render_preview_stills()
    elif len(sys.argv) == 5 and sys.argv[1] == "--segment":
        render_segment_nvenc(float(sys.argv[2]), float(sys.argv[3]), sys.argv[4])
    else:
        audio_in = os.path.join(BASE_DIR, "mixed_audio.m4a")
        out_mp4 = os.path.join(BASE_DIR, "pacilingan_25d_fjrx.mp4")
        render_full_video_nvenc(audio_in, out_mp4)

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Any, Optional

from app.config import settings

_DB_LOCK = threading.Lock()

BUILTIN_STYLES = [
    {
        "id": "ai_storyboard_cepat",
        "name": "AI Storyboard 2D / Motion Grafik (Cepat & Variatif)",
        "render_mode": "ai_storyboard",
        "description": "Engine cepat utama (~1-2 menit/episode): setiap segmen berganti visual/grafik + animasi kamera FFmpeg & BGM.",
        "system_prompt": "Buat skrip visual per adegan yang kaya variasi, dengan kalimat narasi padat dan deskripsi adegan jelas.",
        "camera_default": "push_in",
        "lighting_default": "B",
        "accent_color": "#38bdf8",
        "bg_color": "#090d16",
    },
    {
        "id": "horor_kelir_25d",
        "name": "Horor Kelir Malam 2.5D",
        "render_mode": "25d_story",
        "description": "Gaya horor Indonesia 2.5D parallax gelap mencekam dengan ambience malam & SFX (videohoror_fjrx_kit).",
        "system_prompt": "Gunakan gaya penceritaan horor Indonesia yang atmosferik, kalimat pendek menegangkan, tempo dramatis, dominan pencahayaan malam gelap (B) dan dingin (C).",
        "camera_default": "push_in",
        "lighting_default": "B",
        "accent_color": "#ef4444",
        "bg_color": "#090b10",
    },
    {
        "id": "story_hangat_25d",
        "name": "Cerita Narasi Hangat 2.5D",
        "render_mode": "25d_story",
        "description": "Animasi 2.5D untuk kisah inspiratif, sejarah, atau dokumenter ringan dengan pencahayaan hangat.",
        "system_prompt": "Gunakan gaya narasi dokumenter yang hangat, mengalir, jelas, dan menyentuh emosi dengan pencahayaan hangat (A) dan transisi halus.",
        "camera_default": "pan_right",
        "lighting_default": "A",
        "accent_color": "#f59e0b",
        "bg_color": "#14110f",
    },
    {
        "id": "viral_stickman_3d",
        "name": "3D Stickman Storytelling (Rick's Clips)",
        "render_mode": "3d_explainer",
        "description": "Karakter stickman 3D ekspresif dengan latar minimalis kontras tinggi & komedi/storytelling cepat.",
        "system_prompt": "Gaya Rick's Clips: buat karakter stickman 3D dari SphereGeometry (kepala) + CylinderGeometry (badan, lengan, kaki) yang bergerak/melompat dinamis di Three.js. Narasi cepat, punchy, dan menghibur.",
        "camera_default": "push_in",
        "lighting_default": "bright",
        "accent_color": "#facc15",
        "bg_color": "#0f172a",
    },
    {
        "id": "viral_vox_netflix",
        "name": "3D Dokumenter Infografis (Netflix / Vox)",
        "render_mode": "3d_explainer",
        "description": "Gaya dokumenter editorial dengan blok data 3D, peta/grid berlayer, dan tipografi tegas.",
        "system_prompt": "Gaya Netflix/Vox: buat visualisasi data 3D (batang grafik, bidang peta/papan berlapis, garis penghubung) di Three.js. Narasi investigatif, informatif, dan terstruktur.",
        "camera_default": "pan_right",
        "lighting_default": "bright",
        "accent_color": "#ef4444",
        "bg_color": "#111318",
    },
    {
        "id": "viral_pixel_3d",
        "name": "3D Voxel / Pixel Edukasi",
        "render_mode": "3d_explainer",
        "description": "Dunia blok/voxel 3D warna-warni ala pixel art 3D untuk penjelasan konsep edukatif.",
        "system_prompt": "Gaya Pixel 3D Voxel: bangun seluruh objek dari susunan kubus BoxGeometry (voxel) berwarna cerah di Three.js. Narasi edukatif, mudah dicerna, dan teratur.",
        "camera_default": "slow_zoom",
        "lighting_default": "bright",
        "accent_color": "#22d3ee",
        "bg_color": "#0c1424",
    },
    {
        "id": "viral_roblox_story",
        "name": "3D Blocky Avatar (Gaya Roblox)",
        "render_mode": "3d_explainer",
        "description": "Karakter kotak-kotak blocky 3D dengan warna cerah dan alur cerita dramatis/seru.",
        "system_prompt": "Gaya Roblox 3D: buat karakter blocky (kepala silinder/kotak, torso kotak, lengan & kaki kotak warna kontras) di Three.js dengan animasi jalan/aksi. Narasi seru penuh twist.",
        "camera_default": "pan_left",
        "lighting_default": "bright",
        "accent_color": "#3b82f6",
        "bg_color": "#10192b",
    },
    {
        "id": "viral_zack_explainer",
        "name": "3D Mekanik & Anatomi (Zack D. Films)",
        "render_mode": "3d_explainer",
        "description": "Penjelasan visual cara kerja mesin/tubuh/kejadian secara detail, tajam, dan cepat.",
        "system_prompt": "Gaya Zack D. Films: langsung masuk ke inti masalah di kalimat pertama tanpa basa-basi. Buat model 3D komponen mekanik/anatomi yang saling berinteraksi di Three.js.",
        "camera_default": "push_in",
        "lighting_default": "bright",
        "accent_color": "#f97316",
        "bg_color": "#0b0f17",
    },
    {
        "id": "viral_fern_doc",
        "name": "3D Misteri & Investigasi (Gaya Fern)",
        "render_mode": "3d_explainer",
        "description": "Atmosfer gelap, misterius, dan sinematik dengan sorotan lampu dramatis untuk kisah investigasi.",
        "system_prompt": "Gaya Fern: atmosfer gelap berkabut, pencahayaan dramatis kontras tinggi, objek 3D siluet/monolit misterius di Three.js. Narasi tenang namun menegangkan.",
        "camera_default": "slow_zoom",
        "lighting_default": "C",
        "accent_color": "#a855f7",
        "bg_color": "#06080f",
    },
    {
        "id": "viral_zela_cinematic",
        "name": "3D Sinematik Modern (Zela Studio)",
        "render_mode": "3d_explainer",
        "description": "Visual 3D elegan, bersih, metalik/kaca dengan gerakan kamera sinematik halus.",
        "system_prompt": "Gaya Zela Studio: komposisi minimalis premium, material metalik/glossy elegan di Three.js, gerakan kamera halus. Narasi inspiratif & modern.",
        "camera_default": "push_in",
        "lighting_default": "bright",
        "accent_color": "#38bdf8",
        "bg_color": "#090d16",
    },
    {
        "id": "cinematic_director",
        "name": "Cinematic Shot-Director 2.5D",
        "render_mode": "25d_story",
        "description": "Mengutamakan variasi gerakan kamera sinematik & komposisi kontras tinggi dari cinematic-skills.",
        "system_prompt": "Terapkan prinsip shot-director: setiap segmen wajib memiliki perubahan sudut pandang kamera yang jelas (push_in, pan_left, pan_right, slow_zoom) dan hook kuat di 3 detik pertama.",
        "camera_default": "slow_zoom",
        "lighting_default": "C",
        "accent_color": "#a855f7",
        "bg_color": "#090d16",
    },
    {
        "id": "breakdown_only",
        "name": "Bedah Video Shot-by-Shot (rea-video)",
        "render_mode": "breakdown_only",
        "description": "Hanya membedah video referensi (hook, transkrip, daftar shot, & prompt remake) tanpa merender MP4.",
        "system_prompt": "Lakukan analisis mendalam shot-by-shot ala rea-video dan hasilkan blueprint skrip reduplikasi yang siap pakai.",
        "camera_default": "auto",
        "lighting_default": "auto",
        "accent_color": "#22c55e",
        "bg_color": "#0a1410",
    },
]


@contextmanager
def get_conn():
    conn = sqlite3.connect(str(settings.db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, col: str, ddl: str) -> None:
    existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")


def init_db() -> None:
    with _DB_LOCK:
        with get_conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS styles (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    render_mode TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    system_prompt TEXT NOT NULL,
                    camera_default TEXT NOT NULL DEFAULT 'push_in',
                    lighting_default TEXT NOT NULL DEFAULT 'B',
                    accent_color TEXT NOT NULL DEFAULT '#38bdf8',
                    bg_color TEXT NOT NULL DEFAULT '#0b1120',
                    created_at REAL NOT NULL,
                    is_builtin INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            now = time.time()
            for st in BUILTIN_STYLES:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO styles (
                        id, name, render_mode, description, system_prompt,
                        camera_default, lighting_default, accent_color, bg_color,
                        created_at, is_builtin
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        st["id"],
                        st["name"],
                        st["render_mode"],
                        st["description"],
                        st["system_prompt"],
                        st["camera_default"],
                        st["lighting_default"],
                        st["accent_color"],
                        st["bg_color"],
                        now,
                    ),
                )

            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    status TEXT NOT NULL,
                    progress INTEGER NOT NULL,
                    stage_label TEXT NOT NULL,
                    source_url TEXT,
                    source_file TEXT,
                    topic_prompt TEXT NOT NULL,
                    render_mode TEXT NOT NULL,
                    voice_name TEXT NOT NULL,
                    aspect_ratio TEXT NOT NULL,
                    target_seconds INTEGER NOT NULL,
                    style_id TEXT NOT NULL DEFAULT 'horor_kelir_25d',
                    watermark_text TEXT NOT NULL DEFAULT 'uinsuku.cloud',
                    voice_rate TEXT NOT NULL DEFAULT '+0%',
                    camera_style TEXT NOT NULL DEFAULT 'auto',
                    pause_for_review INTEGER NOT NULL DEFAULT 1,
                    render_quality TEXT NOT NULL DEFAULT 'draft',
                    bgm_style TEXT NOT NULL DEFAULT 'auto',
                    outputs_json TEXT,
                    plan_json TEXT,
                    analysis_json TEXT,
                    script_text TEXT,
                    output_mp4 TEXT,
                    error_message TEXT,
                    logs TEXT NOT NULL DEFAULT ''
                )
                """
            )
            _ensure_column(conn, "jobs", "style_id", "TEXT NOT NULL DEFAULT 'horor_kelir_25d'")
            _ensure_column(conn, "jobs", "watermark_text", "TEXT NOT NULL DEFAULT 'uinsuku.cloud'")
            _ensure_column(conn, "jobs", "voice_rate", "TEXT NOT NULL DEFAULT '+0%'")
            _ensure_column(conn, "jobs", "camera_style", "TEXT NOT NULL DEFAULT 'auto'")
            _ensure_column(conn, "jobs", "pause_for_review", "INTEGER NOT NULL DEFAULT 1")
            _ensure_column(conn, "jobs", "render_quality", "TEXT NOT NULL DEFAULT 'draft'")
            _ensure_column(conn, "jobs", "bgm_style", "TEXT NOT NULL DEFAULT 'auto'")
            _ensure_column(conn, "jobs", "outputs_json", "TEXT")
            _ensure_column(conn, "jobs", "plan_json", "TEXT")

            conn.execute(
                """
                UPDATE jobs
                SET status = 'failed',
                    stage_label = 'Terhenti saat server restart',
                    error_message = 'Server di-restart saat proses berjalan. Silakan jalankan ulang.'
                WHERE status IN ('analyzing', 'scripting', 'rendering')
                """
            )
            conn.commit()


def list_styles() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM styles ORDER BY is_builtin DESC, created_at ASC"
        ).fetchall()
        return [dict(r) for r in rows]


def get_style(style_id: str) -> Optional[dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM styles WHERE id = ?", (style_id,)).fetchone()
        return dict(row) if row else None


def create_style(
    *,
    name: str,
    render_mode: str,
    description: str,
    system_prompt: str,
    camera_default: str = "push_in",
    lighting_default: str = "B",
    accent_color: str = "#38bdf8",
    bg_color: str = "#0b1120",
) -> dict[str, Any]:
    style_id = "custom_" + uuid.uuid4().hex[:8]
    now = time.time()
    with _DB_LOCK:
        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO styles (
                    id, name, render_mode, description, system_prompt,
                    camera_default, lighting_default, accent_color, bg_color,
                    created_at, is_builtin
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    style_id,
                    name,
                    render_mode,
                    description,
                    system_prompt,
                    camera_default,
                    lighting_default,
                    accent_color,
                    bg_color,
                    now,
                ),
            )
            conn.commit()
    return get_style(style_id)  # type: ignore[return-value]


def delete_style(style_id: str) -> bool:
    with _DB_LOCK:
        with get_conn() as conn:
            cur = conn.execute(
                "DELETE FROM styles WHERE id = ? AND is_builtin = 0", (style_id,)
            )
            conn.commit()
            return cur.rowcount > 0


def create_job(
    *,
    source_url: Optional[str],
    source_file: Optional[str],
    topic_prompt: str,
    render_mode: str,
    voice_name: str,
    aspect_ratio: str,
    target_seconds: int,
    style_id: str = "horor_kelir_25d",
    watermark_text: str = "uinsuku.cloud",
    voice_rate: str = "+0%",
    camera_style: str = "auto",
    pause_for_review: bool = True,
    render_quality: str = "draft",
    bgm_style: str = "auto",
) -> dict[str, Any]:
    job_id = uuid.uuid4().hex[:12]
    now = time.time()
    with _DB_LOCK:
        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    id, created_at, updated_at, status, progress, stage_label,
                    source_url, source_file, topic_prompt, render_mode,
                    voice_name, aspect_ratio, target_seconds,
                    style_id, watermark_text, voice_rate, camera_style, pause_for_review, render_quality, bgm_style, logs
                ) VALUES (?, ?, ?, 'queued', 0, 'Menunggu antrean...', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '')
                """,
                (
                    job_id,
                    now,
                    now,
                    source_url,
                    source_file,
                    topic_prompt,
                    render_mode,
                    voice_name,
                    aspect_ratio,
                    target_seconds,
                    style_id,
                    watermark_text,
                    voice_rate,
                    camera_style,
                    1 if pause_for_review else 0,
                    render_quality,
                    bgm_style,
                ),
            )
            conn.commit()
    return get_job(job_id)  # type: ignore[return-value]


def get_job(job_id: str) -> Optional[dict[str, Any]]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        for jcol, key in (("analysis_json", "analysis"), ("outputs_json", "outputs")):
            if d.get(jcol):
                try:
                    d[key] = json.loads(d[jcol])
                except Exception:
                    d[key] = None
            else:
                d[key] = None
        return d


def list_jobs(limit: int = 30) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            for jcol, key in (("analysis_json", "analysis"), ("outputs_json", "outputs")):
                if d.get(jcol):
                    try:
                        d[key] = json.loads(d[jcol])
                    except Exception:
                        d[key] = None
                else:
                    d[key] = None
            d.pop("analysis_json", None)
            d.pop("plan_json", None)
            d.pop("outputs_json", None)
            result.append(d)
        return result


def claim_next_queued_job() -> Optional[dict[str, Any]]:
    with _DB_LOCK:
        with get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE status IN ('queued', 'render_queued') ORDER BY created_at ASC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            job_id = row["id"]
            if row["status"] == "queued":
                conn.execute(
                    "UPDATE jobs SET status = 'analyzing', progress = 5, stage_label = 'Memulai analisis video...', updated_at = ? WHERE id = ?",
                    (time.time(), job_id),
                )
            else:
                conn.execute(
                    "UPDATE jobs SET status = 'rendering', progress = 50, stage_label = 'Memulai Voiceover & Render...', updated_at = ? WHERE id = ?",
                    (time.time(), job_id),
                )
            conn.commit()
            return get_job(job_id)


def update_job(job_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = time.time()
    cols = ", ".join(f"{k} = ?" for k in fields.keys())
    vals = list(fields.values()) + [job_id]
    with _DB_LOCK:
        with get_conn() as conn:
            conn.execute(f"UPDATE jobs SET {cols} WHERE id = ?", vals)
            conn.commit()


def append_log(job_id: str, line: str) -> None:
    ts = time.strftime("%H:%M:%S")
    entry = f"[{ts}] {line}\n"
    with _DB_LOCK:
        with get_conn() as conn:
            conn.execute(
                "UPDATE jobs SET logs = logs || ?, updated_at = ? WHERE id = ?",
                (entry, time.time(), job_id),
            )
            conn.commit()


def delete_job(job_id: str) -> bool:
    with _DB_LOCK:
        with get_conn() as conn:
            cur = conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
            conn.commit()
            return cur.rowcount > 0

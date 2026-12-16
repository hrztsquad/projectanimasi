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
        "id": "3d_explainer_pro",
        "name": "3D Explainer Dinamis (Three.js)",
        "render_mode": "3d_explainer",
        "description": "Animasi 3D Three.js dinamis yang disesuaikan dengan karakter/objek video referensi + subtitle kata-per-kata.",
        "system_prompt": "Buat skrip explainer padat (~2.5 kata/detik) dan rancang objek 3D Three.js yang merepresentasikan konsep/karakter utama secara visual.",
        "camera_default": "push_in",
        "lighting_default": "bright",
        "accent_color": "#38bdf8",
        "bg_color": "#0b1120",
    },
    {
        "id": "cinematic_director",
        "name": "Cinematic Shot-Director 2.5D",
        "render_mode": "25d_story",
        "description": "Mengutamakan variasi 22 gerakan kamera sinematik & komposisi kontras tinggi dari cinematic-skills.",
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
                    analysis_json TEXT,
                    script_text TEXT,
                    output_mp4 TEXT,
                    error_message TEXT,
                    logs TEXT NOT NULL DEFAULT ''
                )
                """
            )
            # Safe migrations for existing v1 databases
            _ensure_column(conn, "jobs", "style_id", "TEXT NOT NULL DEFAULT 'horor_kelir_25d'")
            _ensure_column(conn, "jobs", "watermark_text", "TEXT NOT NULL DEFAULT 'uinsuku.cloud'")
            _ensure_column(conn, "jobs", "voice_rate", "TEXT NOT NULL DEFAULT '+0%'")
            _ensure_column(conn, "jobs", "camera_style", "TEXT NOT NULL DEFAULT 'auto'")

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
                    style_id, watermark_text, voice_rate, camera_style, logs
                ) VALUES (?, ?, ?, 'queued', 0, 'Menunggu antrean...', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '')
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
        if d.get("analysis_json"):
            try:
                d["analysis"] = json.loads(d["analysis_json"])
            except Exception:
                d["analysis"] = None
        else:
            d["analysis"] = None
        return d


def list_jobs(limit: int = 30) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            if d.get("analysis_json"):
                try:
                    d["analysis"] = json.loads(d["analysis_json"])
                except Exception:
                    d["analysis"] = None
            d.pop("analysis_json", None)
            result.append(d)
        return result


def claim_next_queued_job() -> Optional[dict[str, Any]]:
    with _DB_LOCK:
        with get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE status = 'queued' ORDER BY created_at ASC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            job_id = row["id"]
            conn.execute(
                "UPDATE jobs SET status = 'analyzing', progress = 5, stage_label = 'Memulai analisis video...', updated_at = ? WHERE id = ?",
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

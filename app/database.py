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


@contextmanager
def get_conn():
    conn = sqlite3.connect(str(settings.db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    with _DB_LOCK:
        with get_conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    status TEXT NOT NULL,          -- queued | analyzing | scripting | rendering | done | failed
                    progress INTEGER NOT NULL,     -- 0..100
                    stage_label TEXT NOT NULL,
                    source_url TEXT,
                    source_file TEXT,
                    topic_prompt TEXT NOT NULL,
                    render_mode TEXT NOT NULL,     -- '25d_story' | '3d_explainer'
                    voice_name TEXT NOT NULL,
                    aspect_ratio TEXT NOT NULL,    -- '16:9' | '9:16'
                    target_seconds INTEGER NOT NULL,
                    analysis_json TEXT,
                    script_text TEXT,
                    output_mp4 TEXT,
                    error_message TEXT,
                    logs TEXT NOT NULL DEFAULT ''
                )
                """
            )
            # Recover any jobs interrupted mid-run if server restarted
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


def create_job(
    *,
    source_url: Optional[str],
    source_file: Optional[str],
    topic_prompt: str,
    render_mode: str,
    voice_name: str,
    aspect_ratio: str,
    target_seconds: int,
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
                    voice_name, aspect_ratio, target_seconds, logs
                ) VALUES (?, ?, ?, 'queued', 0, 'Menunggu antrean...', ?, ?, ?, ?, ?, ?, ?, '')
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

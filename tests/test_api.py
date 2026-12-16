from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


def test_health_and_auth_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "app_password", "test-pass-123")

    with TestClient(app) as client:
        # Healthcheck
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # Unauthenticated job list should fail
        r = client.get("/api/jobs")
        assert r.status_code == 401

        # Wrong password
        r = client.post("/api/login", json={"password": "wrong"})
        assert r.status_code == 401

        # Correct password
        r = client.post("/api/login", json={"password": "test-pass-123"})
        assert r.status_code == 200

        # Submit a job (goes into queued state immediately without blocking)
        r = client.post(
            "/api/jobs",
            data={
                "topic_prompt": "Tes reduplikasi video horor pos ronda",
                "render_mode": "25d_story",
                "aspect_ratio": "16:9",
                "voice_name": "id-ID-ArdiNeural",
                "target_seconds": "30",
            },
        )
        assert r.status_code == 202
        job = r.json()["job"]
        assert job["status"] == "queued"

        # Fetch job list
        r = client.get("/api/jobs")
        assert r.status_code == 200
        assert any(j["id"] == job["id"] for j in r.json()["jobs"])

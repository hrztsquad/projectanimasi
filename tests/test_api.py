from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services.script_gen import compute_episode_durations


def test_episode_splitter():
    assert compute_episode_durations(400) == [400]
    eps = compute_episode_durations(1468)  # 24m 28s
    assert len(eps) == 3
    assert sum(eps) == 1468
    eps_60 = compute_episode_durations(3600)
    assert len(eps_60) == 6
    assert sum(eps_60) == 3600


def test_health_auth_styles_and_queue(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "app_password", "test-pass-123")

    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        assert client.get("/api/jobs").status_code == 401
        assert client.post("/api/login", json={"password": "test-pass-123"}).status_code == 200

        st_res = client.get("/api/styles")
        assert st_res.status_code == 200
        assert len(st_res.json()["styles"]) >= 11

        r = client.post(
            "/api/jobs",
            data={
                "topic_prompt": "Tes duplikasi video 24 menit",
                "style_id": "viral_fern_doc",
                "aspect_ratio": "16:9",
                "voice_name": "gemini:Kore",
                "render_quality": "draft",
                "target_seconds": "1468",
            },
        )
        assert r.status_code == 202
        job = r.json()["job"]
        assert job["status"] == "queued"
        assert job["target_seconds"] == 1468
        assert job["render_quality"] == "draft"

        rr = client.post(f"/api/jobs/{job['id']}/retry")
        assert rr.status_code == 200
        assert rr.json()["job"]["status"] == "queued"

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services.script_gen import compute_episode_durations


def test_episode_splitter_max_3_min():
    assert compute_episode_durations(150) == [150]
    eps = compute_episode_durations(1468)  # 24m 28s -> <= 3 min per episode
    assert len(eps) == 9
    assert all(e <= 180 for e in eps)
    assert sum(eps) == 1468


def test_v4_endpoints_auth_styles_pause_delete(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "app_password", "test-pass-123")

    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/jobs").status_code == 401
        assert client.post("/api/login", json={"password": "test-pass-123"}).status_code == 200

        st_res = client.get("/api/styles")
        assert st_res.status_code == 200
        styles = st_res.json()["styles"]
        assert any(s["id"] == "ai_storyboard_cepat" for s in styles)

        # Style preview endpoint returns JPEG
        pv = client.get("/api/styles/ai_storyboard_cepat/preview")
        assert pv.status_code == 200
        assert pv.headers["content-type"] == "image/jpeg"

        # Create job
        r = client.post(
            "/api/jobs",
            data={
                "topic_prompt": "Tes v4.0 AI Storyboard",
                "style_id": "ai_storyboard_cepat",
                "aspect_ratio": "16:9",
                "voice_name": "gemini:Kore",
                "bgm_style": "horror",
                "render_quality": "draft",
                "target_seconds": "180",
            },
        )
        assert r.status_code == 202
        jid = r.json()["job"]["id"]

        # Pause & Start
        assert client.post(f"/api/jobs/{jid}/pause").status_code == 200
        assert client.post(f"/api/jobs/{jid}/start").status_code == 200

        # Delete job
        assert client.delete(f"/api/jobs/{jid}").status_code == 200
        assert client.get(f"/api/jobs/{jid}").status_code == 404

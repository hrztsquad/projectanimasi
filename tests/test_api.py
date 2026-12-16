from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


def test_health_auth_styles_and_queue(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "app_password", "test-pass-123")

    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        assert client.get("/api/jobs").status_code == 401
        assert client.post("/api/login", json={"password": "wrong"}).status_code == 401
        assert client.post("/api/login", json={"password": "test-pass-123"}).status_code == 200

        # Built-in styles should be seeded
        st_res = client.get("/api/styles")
        assert st_res.status_code == 200
        styles = st_res.json()["styles"]
        assert len(styles) >= 5

        # Create custom style
        c_res = client.post(
            "/api/styles",
            json={
                "name": "Gaya Uji",
                "render_mode": "25d_story",
                "description": "Deskripsi uji",
                "system_prompt": "Gunakan tempo cepat",
            },
        )
        assert c_res.status_code == 200
        custom_id = c_res.json()["style"]["id"]

        # Submit job with Auto duration (0) and custom style
        r = client.post(
            "/api/jobs",
            data={
                "topic_prompt": "Tes reduplikasi video horor pos ronda",
                "style_id": custom_id,
                "aspect_ratio": "16:9",
                "voice_name": "id-ID-ArdiNeural",
                "voice_rate": "+10%",
                "camera_style": "push_in",
                "watermark_text": "brand-saya",
                "target_seconds": "0",
            },
        )
        assert r.status_code == 202
        job = r.json()["job"]
        assert job["status"] == "queued"
        assert job["target_seconds"] == 0
        assert job["watermark_text"] == "brand-saya"

        # Delete custom style
        assert client.delete(f"/api/styles/{custom_id}").status_code == 200

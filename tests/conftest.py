import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_SECRET", "s" * 40)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "app.db"))
    monkeypatch.setenv("GEMINI_MOCK", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("CACHE_ENABLED", "true")
    monkeypatch.setenv("SCRIPT_HELPER_ENABLED", "false")
    return Settings(_env_file=None)


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


@pytest.fixture
def admin_headers(settings):
    return {"X-Admin-Secret": settings.admin_secret}


@pytest.fixture
def api_key(client, admin_headers):
    response = client.post(
        "/api/keys",
        headers=admin_headers,
        json={"name": "uji", "rate_limit_rpm": 30, "quota_chars_per_day": 5000},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    return {"X-API-Key": body["key"], "id": body["id"], "prefix": body["prefix"], "raw": body["key"]}

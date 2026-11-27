import os

os.environ.setdefault("ADMIN_SECRET", "test-admin-secret-value-32chars-min")
os.environ.setdefault("GEMINI_API_KEY", "test-gemini-key")
os.environ.setdefault("GEMINI_MOCK", "true")
os.environ.setdefault("DATABASE_PATH", "/tmp/gemini-tts-pytest-default.db")
os.environ.setdefault("CACHE_ENABLED", "true")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        admin_secret="a" * 40,
        gemini_api_key="test-gemini-key",
        gemini_mock=True,
        database_path=str(tmp_path / "app.db"),
        cache_enabled=True,
        script_helper_enabled=False,
        rate_limit_rpm=20,
        quota_chars_per_day=50_000,
    )


@pytest.fixture
def api(settings):
    application = create_app(settings)
    client = TestClient(application)
    return client, application


def issue_key(client: TestClient, secret: str, **body) -> dict:
    payload = {"name": body.pop("name", "uji")}
    payload.update(body)
    response = client.post("/api/keys", json=payload, headers={"X-Admin-Secret": secret})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def auth(api):
    client, application = api
    created = issue_key(client, application.state.settings.admin_secret)
    return client, application, created

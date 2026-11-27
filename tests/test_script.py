from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_script_disabled_by_default(client, api_key):
    response = client.post(
        "/api/script",
        headers={"X-API-Key": api_key["raw"]},
        json={"text": "pemerintah alokasi 1,5T", "mode": "berita"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "script_helper_disabled"


def _enabled(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_SECRET", "s" * 40)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "app.db"))
    monkeypatch.setenv("GEMINI_MOCK", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("SCRIPT_HELPER_ENABLED", "true")
    monkeypatch.setenv("SCRIPT_MODEL", "gemini-test-text")
    return Settings(_env_file=None)


def test_script_requires_permission(tmp_path, monkeypatch):
    settings = _enabled(tmp_path, monkeypatch)
    local = TestClient(create_app(settings))
    admin = {"X-Admin-Secret": settings.admin_secret}
    created = local.post("/api/keys", headers=admin, json={"name": "tanpa"}).json()
    denied = local.post(
        "/api/script",
        headers={"X-API-Key": created["key"]},
        json={"text": "ada angka 12"},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "script_helper_disabled"


def test_script_warns_when_numbers_disappear(tmp_path, monkeypatch):
    settings = _enabled(tmp_path, monkeypatch)
    app = create_app(settings)
    app.state.script_helper._complete = lambda text, mode: ("naskah tanpa angka", ["diubah"])
    local = TestClient(app)
    admin = {"X-Admin-Secret": settings.admin_secret}
    created = local.post(
        "/api/keys",
        headers=admin,
        json={"name": "boleh", "script_helper_allowed": True},
    ).json()
    response = local.post(
        "/api/script",
        headers={"X-API-Key": created["key"]},
        json={"mode": "berita", "text": "naik 12 persen dan 1,5"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["script"] == "naskah tanpa angka"
    assert body["warnings"]
    assert "12" in body["warnings"][0]

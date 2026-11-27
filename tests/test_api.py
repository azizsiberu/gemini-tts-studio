import base64

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.errors import RetryableUpstream
from app.gemini_client import GeminiTTSClient
from app.main import create_app


def issue_key(client: TestClient, secret: str, **body) -> dict:
    payload = {"name": body.pop("name", "uji")}
    payload.update(body)
    response = client.post("/api/keys", json=payload, headers={"X-Admin-Secret": secret})
    assert response.status_code == 200, response.text
    return response.json()


def test_startup_rejects_short_or_missing_secret(monkeypatch):
    with pytest_raises_validation():
        Settings(_env_file=None, admin_secret="pendek")
    monkeypatch.delenv("ADMIN_SECRET", raising=False)
    try:
        Settings(_env_file=None)
        raise AssertionError("secret kosong harus gagal")
    except ValidationError:
        pass


def pytest_raises_validation():
    import pytest

    return pytest.raises(ValidationError)


def test_health_hides_secrets(api):
    client, _app = api
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["model"] == "gemini-3.8-flash-lite-tts"
    assert body["gemini_configured"] is True
    assert "test-gemini-key" not in client.get("/api/health").text
    assert len(client.get("/api/voices").json()["presets"]) == 10
    assert len(client.get("/api/voices").json()["expressions"]) == 6
    ids = {item["id"] for item in client.get("/api/modes").json()["modes"]}
    assert ids == {
        "edukatif",
        "berita",
        "dongeng",
        "iklan",
        "podcast",
        "audiobook",
        "ceramah",
        "cs_ivr",
        "dokumenter",
    }


def test_auth_and_admin_key_not_listed(api):
    client, app = api
    secret = app.state.settings.admin_secret
    assert client.post("/api/normalize", json={"text": "Halo"}).status_code == 401
    assert client.post("/api/normalize", json={"text": "Halo"}, headers={"X-API-Key": "gtts_salah"}).status_code == 403
    assert client.get("/api/keys").status_code == 401
    assert client.get("/api/keys", headers={"X-Admin-Secret": "salah"}).status_code == 403
    created = issue_key(client, secret, name="bot")
    full = created["key"]
    assert full.startswith("gtts_")
    assert created["prefix"] == full[:8]
    listed = client.get("/api/keys", headers={"X-Admin-Secret": secret}).text
    assert full not in listed
    assert "key_hash" not in listed
    off = client.patch(
        f"/api/keys/{created['id']}",
        json={"active": False},
        headers={"X-Admin-Secret": secret},
    )
    assert off.status_code == 200
    denied = client.post("/api/normalize", json={"text": "Halo"}, headers={"X-API-Key": full})
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "key_disabled"


def test_quota_rate_limit_cache_and_modes(api):
    client, app = api
    secret = app.state.settings.admin_secret
    limited = issue_key(client, secret, name="batas", rate_limit_rpm=1, quota_chars_per_day=5000)
    limited_headers = {"X-API-Key": limited["key"]}
    assert client.post("/api/normalize", json={"text": "Halo"}, headers=limited_headers).status_code == 200
    blocked = client.post("/api/normalize", json={"text": "Halo lagi"}, headers=limited_headers)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert blocked.headers["retry-after"]

    created = issue_key(client, secret, name="kuota", quota_chars_per_day=11, rate_limit_rpm=20)
    headers = {"X-API-Key": created["key"]}
    long = client.post("/api/tts", json={"text": "x" * 2501, "response": "json"}, headers=headers)
    assert long.status_code == 413
    assert long.json()["error"]["code"] == "text_too_long"
    bad_mode = client.post("/api/tts", json={"text": "Halo", "mode": "tidak-ada"}, headers=headers)
    assert bad_mode.status_code == 400
    assert bad_mode.json()["error"]["code"] == "invalid_mode"

    first = client.post("/api/tts", json={"text": "Halo dunia.", "response": "json", "format": "wav"}, headers=headers)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["cached"] is False
    assert body["chars"] == len("Halo dunia.")
    audio = base64.b64decode(body["audio_base64"])
    assert audio[:4] == b"RIFF"
    second = client.post("/api/tts", json={"text": "Halo dunia.", "response": "json", "format": "wav"}, headers=headers)
    assert second.status_code == 200, second.text
    assert second.json()["cached"] is True

    fresh = issue_key(client, secret, name="habis", quota_chars_per_day=4, rate_limit_rpm=20)
    over = client.post(
        "/api/tts",
        json={"text": "12345", "response": "json"},
        headers={"X-API-Key": fresh["key"]},
    )
    assert over.status_code == 429
    assert over.json()["error"]["code"] == "quota_exceeded"


def test_style_priority_and_podcast(api):
    client, app = api
    secret = app.state.settings.admin_secret
    created = issue_key(client, secret, name="gaya")
    headers = {"X-API-Key": created["key"]}
    base = {"text": "Selamat pagi, ini kabar.", "mode": "berita", "response": "json", "format": "wav"}
    news = client.post("/api/tts", json=base, headers=headers).json()
    assert news["expression"] == "tegas"
    assert "serius, kuat, meyakinkan" in news["style_used"]
    assert "televisi nasional" in news["style_used"]
    ceria = client.post("/api/tts", json={**base, "expression": "ceria"}, headers=headers).json()
    assert ceria["expression"] == "ceria"
    assert "bersemangat, senang, antusias" in ceria["style_used"]
    assert "serius, kuat, meyakinkan" not in ceria["style_used"]
    custom = client.post("/api/tts", json={**base, "style": "bisikan datar"}, headers=headers).json()
    assert custom["expression"] is None
    assert "bisikan datar" in custom["style_used"]
    assert "televisi nasional" not in custom["style_used"]
    raw = client.post(
        "/api/tts",
        json={**base, "voice_name": "Kore", "voice": None},
        headers=headers,
    ).json()
    assert raw["voice"] is None
    assert raw["voice_name"] == "Kore"
    assert "logat Indonesia" not in raw["style_used"]
    too_many = client.post(
        "/api/tts",
        json={
            "mode": "podcast",
            "turns": [
                {"speaker": "Budi", "text": "Satu."},
                {"speaker": "Sari", "text": "Dua."},
                {"speaker": "Raka", "text": "Tiga."},
            ],
            "response": "json",
        },
        headers=headers,
    )
    assert too_many.status_code == 400
    assert too_many.json()["error"]["code"] == "too_many_speakers"
    duo = client.post(
        "/api/tts",
        json={
            "mode": "podcast",
            "turns": [
                {"speaker": "Budi", "text": "Eh, cuma 3 langkah."},
                {"speaker": "Sari", "text": "Gampang bgt."},
            ],
            "response": "json",
        },
        headers=headers,
    )
    assert duo.status_code == 200, duo.text
    assert "tiga langkah" in duo.json()["normalized_text"]
    assert "banget" in duo.json()["normalized_text"]


def test_custom_mode_lexicon_and_builtin_guard(api):
    client, app = api
    secret = app.state.settings.admin_secret
    headers = {"X-Admin-Secret": secret}
    created = client.post(
        "/api/modes",
        json={
            "id": "ringkas",
            "name": "Ringkas",
            "style": "gaya ringkas khusus uji",
            "default_voice": "dewasa_laki",
            "default_expression": "normal",
            "normalizer_profile": "umum",
            "paragraph_gap_ms": 100,
        },
        headers=headers,
    )
    assert created.status_code == 200, created.text
    ids = {item["id"] for item in client.get("/api/modes").json()["modes"]}
    assert "ringkas" in ids
    removed = client.delete("/api/modes/berita", headers=headers)
    assert removed.status_code == 400
    edited = client.patch("/api/modes/berita", json={"style": "diubah"}, headers=headers)
    assert edited.status_code == 400
    off = client.patch("/api/modes/berita", json={"active": False}, headers=headers)
    assert off.status_code == 200
    assert "berita" not in {item["id"] for item in client.get("/api/modes").json()["modes"]}
    lex = client.post(
        "/api/lexicon",
        json={"term": "dll", "replacement": "DAN LAIN", "type": "singkatan"},
        headers=headers,
    )
    assert lex.status_code == 200
    key = issue_key(client, secret, name="kamus")
    preview = client.post(
        "/api/normalize",
        json={"text": "lihat dll", "mode": "umum"},
        headers={"X-API-Key": key["key"]},
    )
    # mode umum is not a content mode; preview without mode still uses lexicon
    preview = client.post(
        "/api/normalize",
        json={"text": "lihat dll"},
        headers={"X-API-Key": key["key"]},
    )
    assert preview.status_code == 200
    assert "DAN LAIN" in preview.json()["normalized_text"]


def test_voice_design_rejected_for_podcast(tmp_path):
    settings = Settings(
        _env_file=None,
        admin_secret="d" * 40,
        gemini_api_key="k",
        gemini_mock=True,
        database_path=str(tmp_path / "app.db"),
        voice_id_anak_laki="voice_anak123",
    )
    client = TestClient(create_app(settings))
    created = issue_key(client, settings.admin_secret, name="anak")
    response = client.post(
        "/api/tts",
        json={
            "mode": "podcast",
            "voices": ["anak_laki", "dewasa_perempuan"],
            "turns": [
                {"speaker": "Rafi", "text": "Halo."},
                {"speaker": "Sari", "text": "Hai."},
            ],
        },
        headers={"X-API-Key": created["key"]},
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_upstream_timeout_and_retry(tmp_path):
    settings = Settings(
        _env_file=None,
        admin_secret="e" * 40,
        gemini_api_key="k",
        gemini_mock=False,
        gemini_max_retries=1,
        database_path=str(tmp_path / "app.db"),
        cache_enabled=False,
    )

    def timeout_transport(_payload):
        raise TimeoutError("lambat")

    app = create_app(
        settings,
        tts_client=GeminiTTSClient(settings, transport=timeout_transport, sleeper=lambda _s: None),
    )
    client = TestClient(app)
    created = issue_key(client, settings.admin_secret, name="timeout")
    response = client.post(
        "/api/tts",
        json={"text": "Halo", "response": "json"},
        headers={"X-API-Key": created["key"]},
    )
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "upstream_timeout"

    calls = {"n": 0}

    def flaky(_payload):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RetryableUpstream(status=429)
        return b"\x00\x10" * 200

    app2 = create_app(
        settings,
        tts_client=GeminiTTSClient(settings, transport=flaky, sleeper=lambda _s: None, rng=lambda: 0),
    )
    client2 = TestClient(app2)
    created2 = issue_key(client2, settings.admin_secret, name="retry")
    ok = client2.post(
        "/api/tts",
        json={"text": "Halo retry", "response": "json"},
        headers={"X-API-Key": created2["key"]},
    )
    assert ok.status_code == 200, ok.text
    assert calls["n"] == 2


def test_script_helper_flag(tmp_path):
    settings = Settings(
        _env_file=None,
        admin_secret="f" * 40,
        gemini_api_key="k",
        gemini_mock=True,
        database_path=str(tmp_path / "app.db"),
        script_helper_enabled=False,
    )
    client = TestClient(create_app(settings))
    created = issue_key(client, settings.admin_secret, name="skrip", script_helper_allowed=True)
    denied = client.post(
        "/api/script",
        json={"text": "naik 12%", "mode": "berita"},
        headers={"X-API-Key": created["key"]},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["code"] == "script_helper_disabled"

    settings.script_helper_enabled = True
    client2 = TestClient(create_app(settings))
    plain = issue_key(client2, settings.admin_secret, name="tanpa")
    blocked = client2.post(
        "/api/script",
        json={"text": "naik 12%"},
        headers={"X-API-Key": plain["key"]},
    )
    assert blocked.status_code == 403

    allowed = issue_key(client2, settings.admin_secret, name="boleh", script_helper_allowed=True)

    def drop_numbers(_source, _instructions):
        return '{"script":"Naik dibanding tahun lalu.","notes":["angka dihapus"]}'

    app3 = create_app(
        settings,
        tts_client=GeminiTTSClient(settings, text_transport=drop_numbers),
    )
    client3 = TestClient(app3)
    allowed3 = issue_key(client3, settings.admin_secret, name="cek", script_helper_allowed=True)
    warned = client3.post(
        "/api/script",
        json={"mode": "berita", "text": "naik 12%"},
        headers={"X-API-Key": allowed3["key"]},
    )
    assert warned.status_code == 200, warned.text
    assert warned.json()["warnings"]
    ok = client2.post(
        "/api/script",
        json={"mode": "berita", "text": "naik 12%"},
        headers={"X-API-Key": allowed["key"]},
    )
    assert ok.status_code == 200, ok.text
    assert "12" in ok.json()["script"]
    assert ok.json()["warnings"] == []

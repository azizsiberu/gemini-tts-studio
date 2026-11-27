import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.gemini_client import GeminiTTSClient, RetryableGeminiError
from app.main import create_app


def test_health_hides_secrets(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["db"] == "ok"
    assert body["model"] == "gemini-3.8-flash-lite-tts"
    assert "gemini_configured" in body
    assert "test-gemini-key" not in response.text
    assert response.headers["x-content-type-options"] == "nosniff"


def test_voices_and_modes_public(client):
    voices = client.get("/api/voices")
    assert voices.status_code == 200
    assert len(voices.json()["presets"]) == 10
    assert len(voices.json()["expressions"]) == 6
    modes = client.get("/api/modes")
    assert modes.status_code == 200
    ids = {item["id"] for item in modes.json()["modes"]}
    assert "berita" in ids
    assert "podcast" in ids


def test_auth_matrix(client, admin_headers, api_key):
    missing = client.post("/api/tts", json={"text": "Halo."})
    assert missing.status_code == 401
    assert missing.json()["error"]["code"] == "missing_api_key"

    wrong = client.post("/api/tts", json={"text": "Halo."}, headers={"X-API-Key": "gtts_salah"})
    assert wrong.status_code == 403
    assert wrong.json()["error"]["code"] == "invalid_api_key"

    disabled = client.patch(f"/api/keys/{api_key['id']}", headers=admin_headers, json={"active": False})
    assert disabled.status_code == 200
    blocked = client.post("/api/tts", json={"text": "Halo."}, headers={"X-API-Key": api_key["raw"]})
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "key_disabled"

    no_admin = client.get("/api/keys")
    assert no_admin.status_code == 401
    bad_admin = client.get("/api/keys", headers={"X-Admin-Secret": "x" * 40})
    assert bad_admin.status_code == 403
    assert bad_admin.json()["error"]["code"] == "invalid_admin_secret"


def test_key_shown_once(client, admin_headers, api_key):
    listing = client.get("/api/keys", headers=admin_headers)
    assert listing.status_code == 200
    payload = listing.text
    assert api_key["raw"] not in payload
    assert "key_hash" not in payload
    row = listing.json()["keys"][0]
    assert "key" not in row
    assert row["prefix"] == api_key["prefix"]
    assert len(row["prefix"]) == 8
    assert row["prefix"].startswith("gtts_")


def test_text_too_long_and_bad_mode(client, api_key):
    headers = {"X-API-Key": api_key["raw"]}
    long = client.post("/api/tts", headers=headers, json={"text": "a" * 2501})
    assert long.status_code == 413
    assert long.json()["error"]["code"] == "text_too_long"
    bad = client.post("/api/tts", headers=headers, json={"text": "Halo.", "mode": "tidak_ada"})
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_mode"
    style = client.post("/api/tts", headers=headers, json={"text": "Halo.", "style": "x" * 301})
    assert style.status_code == 400


def test_tts_json_berita_and_bearer(client, api_key):
    response = client.post(
        "/api/tts",
        headers={"Authorization": f"Bearer {api_key['raw']}"},
        json={
            "text": "Selamat pagi, ini kabar terbaru hari ini.",
            "mode": "berita",
            "voice": "narator_berita",
            "format": "wav",
            "response": "json",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["chars"] == 41
    assert body["mode"] == "berita"
    assert body["voice"] == "narator_berita"
    assert body["expression"] == "tegas"
    assert "penyiar berita" in body["style_used"]
    assert "meyakinkan" in body["style_used"]
    assert body["cached"] is False
    assert body["audio_base64"]
    assert response.headers["x-request-id"]
    assert response.headers["x-cached"] == "false"


def test_rate_limit_and_quota(client, admin_headers):
    created = client.post(
        "/api/keys",
        headers=admin_headers,
        json={"name": "ketat", "rate_limit_rpm": 2, "quota_chars_per_day": 30},
    ).json()
    headers = {"X-API-Key": created["key"]}
    first = client.post("/api/tts", headers=headers, json={"text": "Halo.", "response": "json"})
    second = client.post("/api/tts", headers=headers, json={"text": "Halo dua.", "response": "json"})
    assert first.status_code == 200
    assert second.status_code == 200
    third = client.post("/api/tts", headers=headers, json={"text": "Halo tiga."})
    assert third.status_code == 429
    assert third.json()["error"]["code"] == "rate_limited"
    assert int(third.headers["retry-after"]) >= 1

    created_q = client.post(
        "/api/keys",
        headers=admin_headers,
        json={"name": "kuota", "rate_limit_rpm": 20, "quota_chars_per_day": 10},
    ).json()
    qh = {"X-API-Key": created_q["key"]}
    ok = client.post("/api/tts", headers=qh, json={"text": "123456", "response": "json"})
    assert ok.status_code == 200, ok.text
    blocked = client.post("/api/tts", headers=qh, json={"text": "654321", "response": "json"})
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "quota_exceeded"
    assert "00.00 WIB" in blocked.json()["error"]["message"]


def test_cache_does_not_spend_quota(client, admin_headers):
    created = client.post(
        "/api/keys",
        headers=admin_headers,
        json={"name": "cache", "rate_limit_rpm": 20, "quota_chars_per_day": 40},
    ).json()
    headers = {"X-API-Key": created["key"]}
    payload = {"text": "12345678901234567890", "response": "json", "format": "wav"}
    first = client.post("/api/tts", headers=headers, json=payload)
    second = client.post("/api/tts", headers=headers, json=payload)
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["cached"] is False
    assert second.json()["cached"] is True
    usage = client.get("/api/me/usage", headers=headers)
    assert usage.json()["used_chars_today"] == 20
    assert usage.json()["remaining_chars"] == 20


def test_podcast_rejects_third_speaker(client, api_key):
    response = client.post(
        "/api/tts",
        headers={"X-API-Key": api_key["raw"]},
        json={
            "mode": "podcast",
            "turns": [
                {"speaker": "Budi", "text": "satu"},
                {"speaker": "Sari", "text": "dua"},
                {"speaker": "Raka", "text": "tiga"},
            ],
        },
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "too_many_speakers"


def test_normalize_preview(client, api_key):
    response = client.post(
        "/api/normalize",
        headers={"X-API-Key": api_key["raw"]},
        json={
            "mode": "berita",
            "text": "JAKARTA, 27/11/2026. Anggaran Rp1,5 triliun, naik 12%.",
        },
    )
    assert response.status_code == 200, response.text
    text = response.json()["normalized_text"]
    assert "November" in text
    assert "rupiah" in text
    assert "persen" in text
    assert "<short pause>" in text


def test_custom_mode_and_lexicon(client, admin_headers, api_key):
    created = client.post(
        "/api/modes",
        headers=admin_headers,
        json={
            "duplicate_from": "berita",
            "id": "berita_pagi",
            "name": "Berita Pagi",
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["builtin"] is False
    assert created.json()["default_voice"] == "narator_berita"
    listed = client.get("/api/modes").json()["modes"]
    assert any(item["id"] == "berita_pagi" for item in listed)
    removed = client.delete("/api/modes/berita", headers=admin_headers)
    assert removed.status_code == 400
    off = client.patch("/api/modes/berita_pagi", headers=admin_headers, json={"active": False})
    assert off.status_code == 200
    assert all(item["id"] != "berita_pagi" for item in client.get("/api/modes").json()["modes"])

    added = client.post(
        "/api/lexicon",
        headers=admin_headers,
        json={"term": "xyzzy", "replacement": "eks wai zet", "type": "singkatan"},
    )
    assert added.status_code == 200, added.text
    preview = client.post(
        "/api/normalize",
        headers={"X-API-Key": api_key["raw"]},
        json={"text": "xyzzy"},
    )
    assert preview.json()["normalized_text"] == "eks wai zet"


def test_designed_voice_rejected_for_podcast(settings, monkeypatch):
    monkeypatch.setenv("VOICE_ID_ANAK_LAKI", "voice_anakuji")
    app = create_app(settings)
    local = TestClient(app)
    admin = {"X-Admin-Secret": settings.admin_secret}
    created = local.post("/api/keys", headers=admin, json={"name": "suara"}).json()
    response = local.post(
        "/api/tts",
        headers={"X-API-Key": created["key"]},
        json={
            "mode": "podcast",
            "voices": ["anak_laki", "dewasa_perempuan"],
            "turns": [
                {"speaker": "Rafi", "text": "halo"},
                {"speaker": "Sari", "text": "hai"},
            ],
        },
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "invalid_request"


def test_retry_then_success_through_api(settings):
    calls = {"n": 0}

    def transport(_request):
        calls["n"] += 1
        if calls["n"] < 3:
            raise RetryableGeminiError(503, retry_after=0)
        return b"\x01\x00" * 120

    gemini = GeminiTTSClient(settings, transport=transport, sleeper=lambda _s: None, jitter=lambda: 0)
    local = TestClient(create_app(settings, gemini=gemini))
    admin = {"X-Admin-Secret": settings.admin_secret}
    created = local.post("/api/keys", headers=admin, json={"name": "retry"}).json()
    response = local.post(
        "/api/tts",
        headers={"X-API-Key": created["key"]},
        json={"text": "Halo retry.", "response": "json", "format": "wav"},
    )
    assert response.status_code == 200, response.text
    assert calls["n"] == 3
    assert response.json()["cached"] is False


def test_timeout_becomes_504(settings):
    def transport(_request):
        raise TimeoutError()

    gemini = GeminiTTSClient(
        settings,
        transport=transport,
        sleeper=lambda _s: None,
        jitter=lambda: 0,
    )
    settings.gemini_max_retries = 1
    local = TestClient(create_app(settings, gemini=gemini))
    admin = {"X-Admin-Secret": settings.admin_secret}
    created = local.post("/api/keys", headers=admin, json={"name": "timeout"}).json()
    response = local.post(
        "/api/tts",
        headers={"X-API-Key": created["key"]},
        json={"text": "Halo timeout."},
    )
    assert response.status_code == 504
    assert response.json()["error"]["code"] == "upstream_timeout"


def test_startup_rejects_short_secret(monkeypatch):
    monkeypatch.setenv("ADMIN_SECRET", "terlalu-pendek")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
    with pytest.raises(ValidationError):
        create_app()

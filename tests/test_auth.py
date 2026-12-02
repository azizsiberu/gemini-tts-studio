def test_register_login_session_tts_and_admin_roles(api):
    client, _app = api

    status = client.get("/api/auth/status").json()
    assert status["has_users"] is False
    assert status["authenticated"] is False

    # First registered user becomes workspace admin
    reg1 = client.post(
        "/api/auth/register",
        json={"name": "Raka Pratama", "email": "raka@swara.id", "password": "password123"},
    )
    assert reg1.status_code == 200, reg1.text
    body1 = reg1.json()
    assert body1["user"]["role"] == "admin"
    assert body1["initial_api_key"].startswith("gtts_")

    # Session cookie lets user call TTS, normalize, me, and admin endpoints directly
    norm = client.post("/api/normalize", json={"text": "Rp1,5 triliun naik 12%", "mode": "berita"})
    assert norm.status_code == 200, norm.text
    assert "triliun" in norm.json()["normalized_text"]

    tts = client.post("/api/tts", json={"text": "Halo dari sesi akun.", "response": "json", "format": "wav"})
    assert tts.status_code == 200, tts.text
    assert tts.json()["chars"] == len("Halo dari sesi akun.")

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "raka@swara.id"
    assert len(me.json()["keys"]) == 1

    # Admin session can list admin endpoints without X-Admin-Secret
    admin_keys = client.get("/api/keys")
    assert admin_keys.status_code == 200
    admin_users = client.get("/api/admin/users")
    assert admin_users.status_code == 200
    assert len(admin_users.json()["users"]) == 1

    # Personal key creation and revocation
    created_key = client.post("/api/auth/me/keys", json={"name": "CI Bot"})
    assert created_key.status_code == 200, created_key.text
    key_id = created_key.json()["id"]
    assert created_key.json()["key"].startswith("gtts_")
    revoked = client.delete(f"/api/auth/me/keys/{key_id}")
    assert revoked.status_code == 200

    # Logout clears session
    out = client.post("/api/auth/logout")
    assert out.status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/keys").status_code == 401

    # By default (allow_public_registration=False), a second user cannot register
    blocked_reg = client.post(
        "/api/auth/register",
        json={"name": "Orang Lain", "email": "intruder@swara.id", "password": "password123"},
    )
    assert blocked_reg.status_code == 403
    assert blocked_reg.json()["error"]["code"] == "registration_closed"

    # When allow_public_registration=True, a second registered user is a member, not admin
    _app.state.settings.allow_public_registration = True
    reg2 = client.post(
        "/api/auth/register",
        json={"name": "Nadia Laras", "email": "nadia@swara.id", "password": "password123"},
    )
    assert reg2.status_code == 200, reg2.text
    assert reg2.json()["user"]["role"] == "member"
    assert client.get("/api/keys").status_code == 403
    assert client.post("/api/tts", json={"text": "Tes member.", "response": "json"}).status_code == 200

    # Bad login fails cleanly
    client.post("/api/auth/logout")
    bad = client.post("/api/auth/login", json={"email": "nadia@swara.id", "password": "salah-password"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "invalid_credentials"

    # Good login succeeds
    good = client.post("/api/auth/login", json={"email": "raka@swara.id", "password": "password123"})
    assert good.status_code == 200
    assert good.json()["user"]["role"] == "admin"


def test_podcast_more_than_two_turns_with_two_speakers(api):
    client, _app = api
    reg = client.post(
        "/api/auth/register",
        json={"name": "Host", "email": "host@swara.id", "password": "password123"},
    )
    assert reg.status_code == 200

    res = client.post(
        "/api/tts",
        json={
            "mode": "podcast",
            "voices": ["dewasa_laki", "dewasa_perempuan"],
            "turns": [
                {"speaker": "Budi", "text": "Selamat pagi semuanya."},
                {"speaker": "Sari", "text": "Pagi juga, gimana kabarnya?"},
                {"speaker": "Budi", "text": "Baik banget, hari ini kita bahas hal seru."},
                {"speaker": "Sari", "text": "Langsung masuk topik yuk."},
            ],
            "response": "json",
            "format": "wav",
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["chunks"] == 4


def test_normalizer_avoids_duplicate_pukul(api):
    client, _app = api
    client.post(
        "/api/auth/register",
        json={"name": "Tester", "email": "tester@swara.id", "password": "password123"},
    )
    res = client.post("/api/normalize", json={"text": "Pukul 07.30 WIB acara dimulai."})
    assert res.status_code == 200, res.text
    normalized = res.json()["normalized_text"]
    assert "pukul pukul" not in normalized.lower()
    assert "tujuh lewat tiga puluh menit" in normalized.lower()


def test_personal_api_keys_have_no_max_limit(api):
    client, _app = api
    reg = client.post(
        "/api/auth/register",
        json={"name": "Unlimited User", "email": "unlimited@swara.id", "password": "password123"},
    )
    assert reg.status_code == 200, reg.text

    for i in range(7):
        res = client.post("/api/auth/me/keys", json={"name": f"Key {i + 1}"})
        assert res.status_code == 200, res.text
        assert res.json()["key"].startswith("gtts_")

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    active_keys = [k for k in me.json()["keys"] if k["active"] and not k["revoked_at"]]
    assert len(active_keys) >= 8

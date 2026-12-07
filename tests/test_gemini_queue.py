import logging
import threading
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.errors import RetryableUpstream
from app.gemini_client import GeminiTTSClient
from app.gemini_queue import GeminiQueue, bind_gemini_key
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]
PCM = b"\x01\x00" * 40


def _settings(tmp_path, **overrides) -> Settings:
    data = dict(
        _env_file=None,
        admin_secret="q" * 40,
        gemini_api_key="test-gemini-key",
        gemini_mock=False,
        database_path=str(tmp_path / "queue.db"),
        cache_enabled=False,
        gemini_max_concurrency=2,
        gemini_per_key_concurrency=1,
        gemini_rpm=0,
        gemini_queue_timeout_s=2.0,
        gemini_max_queue=8,
        gemini_max_retries=4,
        rate_limit_rpm=1000,
    )
    data.update(overrides)
    return Settings(**data)


def _client(settings: Settings, transport, **kwargs) -> GeminiTTSClient:
    return GeminiTTSClient(
        settings,
        transport=transport,
        sleeper=kwargs.get("sleeper", lambda _s: None),
        rng=kwargs.get("rng", lambda: 0.0),
        queue=kwargs.get("queue"),
    )


def _text_of(payload: dict) -> str:
    return payload["input"][0]["content"][0]["text"]


def _issue(http: TestClient, secret: str, name: str) -> dict:
    response = http.post(
        "/api/keys",
        json={"name": name},
        headers={"X-Admin-Secret": secret},
    )
    assert response.status_code == 200, response.text
    return response.json()


def _speak(client: GeminiTTSClient, text: str, key: str) -> bytes:
    with bind_gemini_key(key):
        return client.synthesize(
            model="gemini-3.8-flash-lite-tts",
            text=text,
            style="jelas",
            voice="Kore",
            sample_rate=24000,
        )


def test_queue_setting_defaults():
    settings = Settings(_env_file=None, admin_secret="c" * 32)
    assert settings.gemini_max_concurrency == 2
    assert settings.gemini_rpm == 10
    assert settings.gemini_per_key_concurrency == 1
    assert settings.gemini_queue_timeout_s == 30
    assert settings.gemini_max_queue == 16
    assert settings.gemini_max_retries == 4


def test_env_example_and_readme_document_defaults():
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for line in (
        "GEMINI_MAX_CONCURRENCY=2",
        "GEMINI_RPM=10",
        "GEMINI_PER_KEY_CONCURRENCY=1",
        "GEMINI_QUEUE_TIMEOUT_S=30",
        "GEMINI_MAX_QUEUE=16",
        "GEMINI_MAX_RETRIES=4",
    ):
        assert line in example
        name = line.split("=", 1)[0]
        assert name in readme


def test_concurrency_limit(tmp_path):
    settings = _settings(tmp_path, gemini_max_concurrency=2, gemini_per_key_concurrency=1)
    lock = threading.Lock()
    state = {"in_flight": 0, "max_seen": 0}
    release = threading.Event()

    def transport(_payload):
        with lock:
            state["in_flight"] += 1
            state["max_seen"] = max(state["max_seen"], state["in_flight"])
        release.wait(3)
        with lock:
            state["in_flight"] -= 1
        return PCM

    client = _client(settings, transport)
    errors: list[BaseException] = []

    def run(key: str) -> None:
        try:
            _speak(client, f"teks {key}", key)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(f"key-{i}",)) for i in range(3)]
    for thread in threads:
        thread.start()
    deadline = time.time() + 2
    stats = client.queue.stats()
    while time.time() < deadline:
        stats = client.queue.stats()
        if stats["in_flight"] == 2 and stats["queued"] == 1:
            break
        time.sleep(0.01)
    try:
        assert stats["in_flight"] == 2
        assert stats["queued"] == 1
        assert state["max_seen"] == 2
        assert sum(item["in_flight"] for item in stats["per_key"].values()) == 2
    finally:
        release.set()
        for thread in threads:
            thread.join(timeout=2)
    assert errors == []
    assert not any(thread.is_alive() for thread in threads)


def test_per_key_fairness(tmp_path):
    settings = _settings(tmp_path, gemini_max_concurrency=2, gemini_per_key_concurrency=1)
    entered = {"a1": threading.Event(), "a2": threading.Event(), "b": threading.Event()}
    order: list[str] = []
    release = threading.Event()

    def transport(payload):
        text = _text_of(payload)
        order.append(text)
        entered[text].set()
        release.wait(3)
        return PCM

    client = _client(settings, transport)

    def run(key: str, text: str) -> None:
        _speak(client, text, key)

    first = threading.Thread(target=run, args=("key-a", "a1"))
    second = threading.Thread(target=run, args=("key-a", "a2"))
    other = threading.Thread(target=run, args=("key-b", "b"))
    first.start()
    assert entered["a1"].wait(2)
    second.start()
    deadline = time.time() + 2
    while time.time() < deadline:
        per = client.queue.stats()["per_key"].get("key-a", {})
        if per.get("queued", 0) >= 1 and per.get("in_flight", 0) >= 1:
            break
        if entered["a2"].is_set():
            break
        time.sleep(0.01)
    other.start()
    try:
        assert entered["b"].wait(2)
        assert not entered["a2"].is_set()
        assert order[:2] == ["a1", "b"]
    finally:
        release.set()
        first.join(timeout=2)
        second.join(timeout=2)
        other.join(timeout=2)
    assert entered["a2"].is_set()
    assert order == ["a1", "b", "a2"]


def test_rpm_paces_admission():
    clock = {"t": 1000.0}
    settings = Settings(
        _env_file=None,
        admin_secret="c" * 32,
        gemini_rpm=1,
        gemini_max_concurrency=2,
        gemini_queue_timeout_s=120,
        gemini_max_queue=4,
    )
    queue = GeminiQueue(settings, clock=lambda: clock["t"])
    queue.acquire("key-a")
    queue.release("key-a")
    parked: list[float] = []

    def park(timeout: float) -> None:
        parked.append(timeout)
        if len(parked) > 3:
            raise AssertionError(f"parked too often: {parked}")
        clock["t"] += timeout

    queue._park = park
    waited = queue.acquire("key-b")
    queue.release("key-b")
    assert parked
    assert parked[0] == 60
    assert waited == 60


def test_queue_timeout_returns_429(tmp_path):
    settings = _settings(
        tmp_path,
        gemini_max_concurrency=1,
        gemini_per_key_concurrency=1,
        gemini_queue_timeout_s=0.3,
        gemini_max_queue=4,
    )
    started = threading.Event()
    release = threading.Event()

    def transport(_payload):
        started.set()
        release.wait(2)
        return PCM

    client = _client(settings, transport)
    app = create_app(settings, tts_client=client)
    holder = threading.Thread(target=lambda: _speak(client, "tahan", "holder"))
    holder.start()
    assert started.wait(2)
    try:
        with TestClient(app) as http:
            created = _issue(http, settings.admin_secret, "timeout")
            response = http.post(
                "/api/tts",
                json={"text": "Halo antre", "response": "json"},
                headers={"X-API-Key": created["key"]},
            )
        assert response.status_code == 429
        assert response.status_code != 502
        assert response.headers["retry-after"]
        assert int(response.headers["retry-after"]) >= 1
        assert response.json()["error"]["code"] == "gemini_queue_timeout"
        assert client.queue.stats()["rejects"] >= 1
    finally:
        release.set()
        holder.join(timeout=2)


def test_queue_full_returns_429(tmp_path):
    settings = _settings(
        tmp_path,
        gemini_max_concurrency=1,
        gemini_per_key_concurrency=1,
        gemini_queue_timeout_s=2,
        gemini_max_queue=0,
    )
    started = threading.Event()
    release = threading.Event()

    def transport(_payload):
        started.set()
        release.wait(2)
        return PCM

    client = _client(settings, transport)
    app = create_app(settings, tts_client=client)
    holder = threading.Thread(target=lambda: _speak(client, "tahan", "holder"))
    holder.start()
    assert started.wait(2)
    try:
        with TestClient(app) as http:
            created = _issue(http, settings.admin_secret, "penuh")
            started_at = time.perf_counter()
            response = http.post(
                "/api/tts",
                json={"text": "Halo penuh", "response": "json"},
                headers={"X-API-Key": created["key"]},
            )
            elapsed = time.perf_counter() - started_at
            health = http.get("/api/health").json()
            admin = http.get(
                "/api/admin/usage",
                headers={"X-Admin-Secret": settings.admin_secret},
            ).json()
        assert elapsed < 0.8
        assert response.status_code == 429
        assert response.status_code != 502
        assert int(response.headers["retry-after"]) >= 1
        assert response.json()["error"]["code"] == "gemini_queue_full"
        assert health["gemini_queue"]["rejects"] >= 1
        assert health["gemini_queue"]["in_flight"] == 1
        assert "queued" in health["gemini_queue"]
        assert "per_key" in health["gemini_queue"]
        assert "retries" in health["gemini_queue"]
        assert admin["gemini_queue"]["rejects"] >= 1
        assert "test-gemini-key" not in str(health)
    finally:
        release.set()
        holder.join(timeout=2)


def test_retry_then_succeeds(tmp_path, caplog):
    settings = _settings(tmp_path, gemini_max_retries=4)
    calls = {"n": 0}

    def transport(_payload):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RetryableUpstream(status=503)
        return PCM

    delays: list[float] = []
    client = _client(settings, transport, sleeper=delays.append, rng=lambda: 0.0)
    with caplog.at_level(logging.INFO):
        audio = _speak(client, "Halo retry", "key-a")
    assert audio == PCM
    assert calls["n"] == 2
    assert delays == [1.0]
    assert client.queue.stats()["retries"] == 1
    messages = "\n".join(record.getMessage() for record in caplog.records)
    assert "gemini_retry" in messages
    assert "gemini_call" in messages
    assert "status=ok" in messages
    assert "attempts=2" in messages


def test_retries_exhausted_returns_503(tmp_path):
    settings = _settings(tmp_path, gemini_max_retries=2)
    calls = {"n": 0}

    def transport(_payload):
        calls["n"] += 1
        raise RetryableUpstream(status=429, retry_after=5)

    client = _client(settings, transport)
    app = create_app(settings, tts_client=client)
    with TestClient(app) as http:
        created = _issue(http, settings.admin_secret, "habis")
        response = http.post(
            "/api/tts",
            json={"text": "Halo gagal", "response": "json"},
            headers={"X-API-Key": created["key"]},
        )
    assert calls["n"] == 3
    assert response.status_code == 503
    assert response.status_code != 502
    assert response.headers["retry-after"] == "5"
    assert response.json()["error"]["code"] == "upstream_unavailable"
    assert client.queue.stats()["retries"] == 2


def test_honors_retry_after_header(tmp_path):
    settings = _settings(tmp_path, gemini_max_retries=2)

    class Response:
        headers = {"Retry-After": "9"}

    class Upstream(Exception):
        code = 429
        message = "Please retry in 1s"
        response = Response()

    calls = {"n": 0}

    def transport(_payload):
        calls["n"] += 1
        if calls["n"] == 1:
            raise Upstream()
        return PCM

    delays: list[float] = []
    client = _client(settings, transport, sleeper=delays.append, rng=lambda: 0.0)
    assert _speak(client, "Halo header", "key-a") == PCM
    assert delays == [9.0]


def test_honors_gemini_retry_delay(tmp_path):
    settings = _settings(tmp_path, gemini_max_retries=2)

    class Upstream(Exception):
        code = 429
        message = "Resource exhausted"
        response = None
        details = [
            {
                "@type": "type.googleapis.com/google.rpc.RetryInfo",
                "retryDelay": "7.5s",
            }
        ]

    calls = {"n": 0}

    def transport(_payload):
        calls["n"] += 1
        if calls["n"] == 1:
            raise Upstream()
        return PCM

    delays: list[float] = []
    client = _client(settings, transport, sleeper=delays.append, rng=lambda: 0.0)
    assert _speak(client, "Halo delay", "key-a") == PCM
    assert delays == [7.5]


def test_cache_hit_bypasses_limiter(tmp_path):
    settings = _settings(
        tmp_path,
        cache_enabled=True,
        gemini_max_concurrency=1,
        gemini_per_key_concurrency=1,
        gemini_max_queue=0,
        gemini_queue_timeout_s=0.3,
    )
    calls = {"n": 0}
    started = threading.Event()
    release = threading.Event()

    def transport(_payload):
        calls["n"] += 1
        if calls["n"] == 1:
            return PCM
        started.set()
        release.wait(2)
        return PCM

    client = _client(settings, transport)
    app = create_app(settings, tts_client=client)
    body = {"text": "Halo cache unik", "response": "json", "format": "wav"}
    holder: threading.Thread | None = None
    try:
        with TestClient(app) as http:
            created = _issue(http, settings.admin_secret, "cache")
            headers = {"X-API-Key": created["key"]}
            first = http.post("/api/tts", json=body, headers=headers)
            assert first.status_code == 200, first.text
            assert first.json()["cached"] is False
            holder = threading.Thread(target=lambda: _speak(client, "tahan", "holder"))
            holder.start()
            assert started.wait(2)
            cached = http.post("/api/tts", json=body, headers=headers)
            stats = client.queue.stats()
        assert cached.status_code == 200, cached.text
        assert cached.json()["cached"] is True
        assert calls["n"] == 2
        assert stats["in_flight"] == 1
        assert stats["rejects"] == 0
    finally:
        release.set()
        if holder is not None:
            holder.join(timeout=2)


def test_logs_omit_secrets(tmp_path, caplog):
    secret_key = "AIzaSySECRETKEY-do-not-log"
    secret_text = "TEKS-RAHASIA-UNIK-XYZ"
    full_app_key = "gtts_" + ("S" * 40)
    settings = _settings(tmp_path, gemini_api_key=secret_key, gemini_max_retries=2)
    calls = {"n": 0}

    class Upstream(Exception):
        code = 500
        message = f"boom {secret_key} {secret_text} {full_app_key}"
        response = None

    def transport(_payload):
        calls["n"] += 1
        if calls["n"] == 1:
            raise Upstream()
        return PCM

    client = _client(settings, transport)
    with caplog.at_level(logging.INFO):
        with bind_gemini_key(full_app_key):
            client.synthesize(
                model="gemini-3.8-flash-lite-tts",
                text=secret_text,
                style=secret_key,
                voice="Kore",
                sample_rate=24000,
            )
    blob = "\n".join(
        f"{record.getMessage()} {record.args!r}" for record in caplog.records
    )
    assert secret_key not in blob
    assert secret_text not in blob
    assert full_app_key not in blob
    assert "gemini_call" in blob
    assert "wait_ms=" in blob
    assert "status=ok" in blob
    assert "gemini_retry" in blob


def test_script_retries_exhausted_returns_503(tmp_path):
    settings = _settings(
        tmp_path,
        gemini_max_retries=1,
        script_helper_enabled=True,
        script_model="gemini-3.8-flash-lite-tts",
    )
    calls = {"n": 0}

    def text_transport(_source, _instructions):
        calls["n"] += 1
        raise RetryableUpstream(status=503, retry_after=4)

    client = GeminiTTSClient(settings, text_transport=text_transport, sleeper=lambda _s: None)
    app = create_app(settings, tts_client=client)
    with TestClient(app) as http:
        created = _issue(http, settings.admin_secret, "skrip")
        http.patch(
            f"/api/keys/{created['id']}",
            json={"script_helper_allowed": True},
            headers={"X-Admin-Secret": settings.admin_secret},
        )
        response = http.post(
            "/api/script",
            json={"text": "Naik dua belas persen.", "mode": "berita"},
            headers={"X-API-Key": created["key"]},
        )
    assert calls["n"] == 2
    assert response.status_code == 503
    assert response.headers["retry-after"] == "4"
    assert response.json()["error"]["code"] == "upstream_unavailable"


def test_health_queue_stats_shape(tmp_path):
    settings = _settings(tmp_path, gemini_mock=True)
    app = create_app(settings)
    with TestClient(app) as http:
        health = http.get("/api/health").json()
        admin = http.get(
            "/api/admin/usage",
            headers={"X-Admin-Secret": settings.admin_secret},
        ).json()
    for stats in (health["gemini_queue"], admin["gemini_queue"]):
        assert stats["queued"] == 0
        assert stats["in_flight"] == 0
        assert stats["per_key"] == {}
        assert stats["rejects"] == 0
        assert stats["retries"] == 0
    assert "test-gemini-key" not in str(health)

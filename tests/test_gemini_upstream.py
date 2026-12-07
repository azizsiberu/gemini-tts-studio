import threading

import httpx
from fastapi.testclient import TestClient
from google.genai._interactions_errors import RateLimitError
from google.genai.errors import ClientError

from app.config import Settings
from app.gemini_client import GeminiTTSClient
from app.main import create_app

PCM = b"\x01\x00" * 40
ROOT_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"


def _settings(tmp_path, **overrides) -> Settings:
    data = dict(
        _env_file=None,
        admin_secret="u" * 40,
        gemini_api_key="test-gemini-key",
        gemini_mock=False,
        database_path=str(tmp_path / "upstream.db"),
        cache_enabled=False,
        gemini_max_concurrency=4,
        gemini_per_key_concurrency=2,
        gemini_rpm=0,
        gemini_queue_timeout_s=5,
        gemini_max_queue=16,
        gemini_max_retries=4,
        rate_limit_rpm=1000,
        chunk_concurrency=2,
    )
    data.update(overrides)
    return Settings(**data)


def _response(status: int, body: dict, retry_after: str | None = None) -> httpx.Response:
    headers = {}
    if retry_after is not None:
        headers["retry-after"] = retry_after
    request = httpx.Request("POST", ROOT_URL)
    return httpx.Response(status, headers=headers, json=body, request=request)


def _rate_limit(body: dict, retry_after: str | None = None) -> RateLimitError:
    response = _response(429, body, retry_after)
    return RateLimitError("limited", response=response, body=body)


def _client(settings: Settings, transport, sleeper=None) -> GeminiTTSClient:
    return GeminiTTSClient(
        settings,
        transport=transport,
        sleeper=sleeper or (lambda _s: None),
        rng=lambda: 0.0,
    )


def _issue(http: TestClient, secret: str, name: str) -> dict:
    response = http.post("/api/keys", json={"name": name}, headers={"X-Admin-Secret": secret})
    assert response.status_code == 200, response.text
    return response.json()


def test_interactions_429_retries_and_honors_retry_after(tmp_path):
    """RateLimitError from the interactions API has status_code, not code."""
    settings = _settings(tmp_path, gemini_max_retries=4)
    body = {
        "error": {
            "code": 429,
            "status": "RESOURCE_EXHAUSTED",
            "message": "Resource exhausted. Please try again later.",
        }
    }
    calls = {"n": 0}

    def transport(_payload):
        calls["n"] += 1
        if calls["n"] == 1:
            raise _rate_limit(body, retry_after="9")
        return PCM

    delays: list[float] = []
    client = _client(settings, transport, sleeper=delays.append)
    audio = client.synthesize(
        model="gemini-3.8-flash-lite-tts",
        text="Halo",
        style="jelas",
        voice="Kore",
        sample_rate=24000,
    )
    assert audio == PCM
    assert calls["n"] == 2
    assert delays == [9.0]


def test_client_error_resource_exhausted_honors_retry_delay(tmp_path):
    settings = _settings(tmp_path)
    payload = {
        "error": {
            "code": 429,
            "status": "RESOURCE_EXHAUSTED",
            "message": "Resource exhausted",
            "details": [
                {
                    "@type": "type.googleapis.com/google.rpc.RetryInfo",
                    "retryDelay": "4s",
                }
            ],
        }
    }
    response = _response(429, payload)
    calls = {"n": 0}

    def transport(_payload):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ClientError(429, payload, response)
        return PCM

    delays: list[float] = []
    client = _client(settings, transport, sleeper=delays.append)
    assert client.synthesize(
        model="gemini-3.8-flash-lite-tts",
        text="Halo",
        style="jelas",
        voice="Kore",
        sample_rate=24000,
    )
    assert delays == [4.0]


def test_interactions_429_exhausted_is_not_502(tmp_path):
    settings = _settings(tmp_path, gemini_max_retries=2)
    body = {
        "error": {
            "code": 429,
            "status": "RESOURCE_EXHAUSTED",
            "message": "Resource exhausted. Please try again later.",
        }
    }
    calls = {"n": 0}

    def transport(_payload):
        calls["n"] += 1
        raise _rate_limit(body, retry_after="6")

    client = _client(settings, transport)
    app = create_app(settings, tts_client=client)
    with TestClient(app) as http:
        created = _issue(http, settings.admin_secret, "rpm")
        response = http.post(
            "/api/tts",
            json={"text": "Halo batas", "response": "json"},
            headers={"X-API-Key": created["key"]},
        )
    assert calls["n"] == 3
    assert response.status_code in {429, 503}
    assert response.status_code != 502
    assert response.headers["retry-after"] == "6"
    assert response.json()["error"]["code"] != "upstream_error"


def test_daily_quota_exhausted_returns_429(tmp_path):
    settings = _settings(tmp_path, gemini_max_retries=1)
    body = {
        "error": {
            "code": 429,
            "status": "RESOURCE_EXHAUSTED",
            "message": "You exceeded your current quota, please check your plan and billing details.",
            "details": [
                {
                    "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                    "violations": [
                        {"quotaId": "GenerateRequestsPerDayPerProjectPerModel"}
                    ],
                }
            ],
        }
    }
    calls = {"n": 0}

    def transport(_payload):
        calls["n"] += 1
        raise _rate_limit(body, retry_after="9")

    client = _client(settings, transport, sleeper=lambda _s: None)
    app = create_app(settings, tts_client=client)
    with TestClient(app) as http:
        created = _issue(http, settings.admin_secret, "kuota")
        response = http.post(
            "/api/tts",
            json={"text": "Halo kuota", "response": "json"},
            headers={"X-API-Key": created["key"]},
        )
    assert calls["n"] == 2
    assert response.status_code == 429
    assert response.status_code != 502
    assert response.json()["error"]["code"] == "gemini_daily_quota"
    assert int(response.headers["retry-after"]) >= 60
    readme = (__import__("pathlib").Path(__file__).resolve().parents[1] / "README.md").read_text(
        encoding="utf-8"
    )
    assert "gemini_daily_quota" in readme
    assert "Pacific" in readme


def test_multi_chunk_context_is_not_reused(tmp_path):
    """Chunk workers shared one Context.run, so the second chunk raised
    'cannot enter context ... is already entered' after Gemini had already
    returned audio.
    """
    settings = _settings(tmp_path, gemini_max_retries=0)
    hold = threading.Event()
    calls = {"n": 0}
    call_lock = threading.Lock()
    crashes: list[BaseException] = []

    def transport(_payload):
        with call_lock:
            calls["n"] += 1
            first = calls["n"] == 1
        if first:
            hold.wait(2)
        return PCM

    def hook(args) -> None:
        if args.exc_value is not None:
            crashes.append(args.exc_value)

    previous = threading.excepthook
    threading.excepthook = hook
    client = _client(settings, transport)
    app = create_app(settings, tts_client=client)
    results: list = []

    def post(http: TestClient, key: str, text: str) -> None:
        results.append(
            http.post(
                "/api/tts",
                json={"text": text, "response": "json", "format": "wav"},
                headers={"X-API-Key": key},
            )
        )

    try:
        with TestClient(app) as http:
            created = _issue(http, settings.admin_secret, "konteks")
            key = created["key"]
            workers = [
                threading.Thread(
                    target=post,
                    args=(http, key, "Kalimat pertama. Kalimat kedua."),
                ),
                threading.Thread(
                    target=post,
                    args=(http, key, "Kalimat ketiga. Kalimat keempat."),
                ),
            ]
            for worker in workers:
                worker.start()
            for worker in workers:
                worker.join(timeout=5)
    finally:
        hold.set()
        threading.excepthook = previous
    context_errors = [
        exc for exc in crashes if isinstance(exc, RuntimeError) and "already entered" in str(exc)
    ]
    assert context_errors == [], [str(exc) for exc in context_errors]
    assert len(results) == 2
    assert [item.status_code for item in results] == [200, 200]
    assert calls["n"] == 4

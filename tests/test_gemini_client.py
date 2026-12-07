from app.config import Settings
from app.errors import FatalUpstream, RetryableUpstream
from app.gemini_client import GeminiTTSClient


def _settings(**kwargs) -> Settings:
    data = dict(_env_file=None, admin_secret="c" * 32, gemini_mock=False, gemini_max_retries=3)
    data.update(kwargs)
    return Settings(**data)


def _synth(client: GeminiTTSClient) -> bytes:
    return client.synthesize(
        model="gemini-3.8-flash-lite-tts",
        text="Halo",
        style="jelas",
        voice="Kore",
        sample_rate=24000,
    )


def test_retry_then_success():
    calls = {"n": 0}

    def transport(_payload):
        calls["n"] += 1
        if calls["n"] < 3:
            raise RetryableUpstream(status=503)
        return b"\x01\x00" * 20

    delays: list[float] = []
    client = GeminiTTSClient(
        _settings(),
        transport=transport,
        sleeper=delays.append,
        rng=lambda: 0.0,
    )
    assert _synth(client).startswith(b"\x01\x00")
    assert calls["n"] == 3
    assert delays == [1.0, 2.0]


def test_maps_status_and_retry_after():
    class Response:
        headers = {"Retry-After": "9"}

    class Upstream(Exception):
        code = 429
        message = "slow"
        response = Response()

    calls = {"n": 0}

    def transport(_payload):
        calls["n"] += 1
        if calls["n"] == 1:
            raise Upstream()
        return b"\x02\x00" * 8

    delays: list[float] = []
    client = GeminiTTSClient(_settings(), transport=transport, sleeper=delays.append, rng=lambda: 0)
    assert _synth(client)
    assert delays == [9.0]


def test_no_retry_on_400():
    class Bad(Exception):
        code = 400
        message = "bad"
        response = None

    calls = {"n": 0}

    def transport(_payload):
        calls["n"] += 1
        raise Bad()

    client = GeminiTTSClient(_settings(), transport=transport, sleeper=lambda _s: None, rng=lambda: 0)
    try:
        _synth(client)
        raise AssertionError("should fail")
    except FatalUpstream as exc:
        assert exc.status == 400
    assert calls["n"] == 1


def test_timeout_becomes_retryable():
    def transport(_payload):
        raise TimeoutError("slow")

    client = GeminiTTSClient(
        _settings(gemini_max_retries=2),
        transport=transport,
        sleeper=lambda _s: None,
        rng=lambda: 0,
    )
    try:
        _synth(client)
        raise AssertionError("should fail")
    except RetryableUpstream as exc:
        assert exc.timeout is True


def test_sdk_client_forces_generativelanguage_endpoint(monkeypatch):
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "true")
    sdk = GeminiTTSClient(_settings(gemini_api_key="AQ.test-key"))._sdk_client()
    assert sdk._api_client.vertexai is False
    assert sdk._api_client._http_options.base_url == "https://generativelanguage.googleapis.com/"

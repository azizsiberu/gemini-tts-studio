from app.config import Settings
from app.gemini_client import (
    FatalGeminiError,
    GeminiTTSClient,
    RetryableGeminiError,
    SpeechRequest,
    UpstreamFailure,
    UpstreamTimeoutError,
)


def _settings(monkeypatch, retries=3):
    monkeypatch.setenv("ADMIN_SECRET", "s" * 40)
    monkeypatch.setenv("GEMINI_MOCK", "false")
    monkeypatch.setenv("GEMINI_MAX_RETRIES", str(retries))
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    return Settings(_env_file=None)


def _request():
    return SpeechRequest(model="gemini-3.8-flash-lite-tts", sample_rate=24000, text="Halo", style="jelas", voice="Kore")


def test_retries_429_then_succeeds(monkeypatch):
    settings = _settings(monkeypatch)
    calls = {"n": 0}

    def transport(_request):
        calls["n"] += 1
        if calls["n"] < 3:
            raise RetryableGeminiError(429, retry_after=None)
        return b"\x00\x00"

    sleeps = []
    client = GeminiTTSClient(settings, transport=transport, sleeper=sleeps.append, jitter=lambda: 0)
    result = client.synthesize_pcm(_request())
    assert result.pcm == b"\x00\x00"
    assert calls["n"] == 3
    assert sleeps == [1.0, 2.0]


def test_does_not_retry_400(monkeypatch):
    settings = _settings(monkeypatch)
    calls = {"n": 0}

    def transport(_request):
        calls["n"] += 1
        raise FatalGeminiError(400, "bad")

    client = GeminiTTSClient(settings, transport=transport, sleeper=lambda _s: None, jitter=lambda: 0)
    try:
        client.synthesize_pcm(_request())
        raised = False
    except UpstreamFailure:
        raised = True
    assert raised
    assert calls["n"] == 1


def test_timeout_after_retries(monkeypatch):
    settings = _settings(monkeypatch, retries=2)
    calls = {"n": 0}

    def transport(_request):
        calls["n"] += 1
        raise TimeoutError()

    client = GeminiTTSClient(settings, transport=transport, sleeper=lambda _s: None, jitter=lambda: 0)
    try:
        client.synthesize_pcm(_request())
        raised = False
    except UpstreamTimeoutError:
        raised = True
    assert raised
    assert calls["n"] == 3


def test_mock_without_network(monkeypatch):
    monkeypatch.setenv("ADMIN_SECRET", "s" * 40)
    monkeypatch.setenv("GEMINI_MOCK", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    settings = Settings(_env_file=None)
    client = GeminiTTSClient(settings)
    result = client.synthesize_pcm(_request())
    assert len(result.pcm) > 100
    assert len(result.pcm) % 2 == 0

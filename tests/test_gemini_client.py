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


def test_sdk_client_ai_studio_url():
    from google.genai._gaos.google_genai import (
        get_google_genai_api_version,
        get_google_genai_server_url,
    )

    settings = _settings(
        gemini_api_key="ai-studio-key",
        google_genai_use_vertexai=False,
        google_cloud_project="ignored-project",
        google_cloud_location="asia-southeast1",
    )
    assert settings.gemini_configured() is True
    sdk = GeminiTTSClient(settings)._sdk_client()
    assert get_google_genai_server_url(sdk._api_client) == "https://generativelanguage.googleapis.com"
    assert get_google_genai_api_version(sdk._api_client) == "v1beta"


def test_sdk_client_vertex_project_location_url():
    from google.genai._gaos.google_genai import (
        get_google_genai_api_version,
        get_google_genai_server_url,
    )

    settings = _settings(
        gemini_api_key="leftover-ai-studio-key",
        google_genai_use_vertexai=True,
        google_cloud_project="my-proj",
        google_cloud_location="asia-southeast1",
    )
    assert settings.gemini_configured() is True
    sdk = GeminiTTSClient(settings)._sdk_client()
    assert (
        get_google_genai_server_url(sdk._api_client)
        == "https://asia-southeast1-aiplatform.googleapis.com"
    )
    assert (
        get_google_genai_api_version(sdk._api_client)
        == "v1beta1/projects/my-proj/locations/asia-southeast1"
    )


def test_sdk_client_vertex_express_mode_url():
    from google.genai._gaos.google_genai import (
        get_google_genai_api_version,
        get_google_genai_server_url,
    )

    settings = _settings(
        gemini_api_key="",
        google_genai_use_vertexai=True,
        google_cloud_project="my-proj",
        google_cloud_location="asia-southeast1",
        vertex_api_key="vertex-express-key",
    )
    assert settings.gemini_configured() is True
    sdk = GeminiTTSClient(settings)._sdk_client()
    assert get_google_genai_server_url(sdk._api_client) == "https://aiplatform.googleapis.com"
    assert get_google_genai_api_version(sdk._api_client) == "v1beta1"


def test_vertex_configured_without_gemini_api_key():
    settings = _settings(
        gemini_api_key="",
        google_genai_use_vertexai=True,
        google_cloud_project="my-proj",
        google_cloud_location="global",
    )
    assert settings.gemini_configured() is True


def test_vertex_express_uses_generate_content():
    settings = _settings(
        gemini_api_key="",
        google_genai_use_vertexai=True,
        vertex_api_key="vertex-express-key",
    )
    tts = GeminiTTSClient(settings)
    sdk = tts._sdk_client()
    assert tts._use_generate_content(sdk) is True

    captured = {}

    class FakeInline:
        data = b"\x03\x00" * 10

    class FakePart:
        inline_data = FakeInline()

    class FakeContent:
        parts = [FakePart()]

    class FakeCandidate:
        content = FakeContent()

    class FakeResponse:
        candidates = [FakeCandidate()]

    class FakeModels:
        def generate_content(self, *, model, contents, config):
            captured["model"] = model
            captured["contents"] = contents
            captured["config"] = config
            return FakeResponse()

    class FakeClient:
        _api_client = sdk._api_client
        models = FakeModels()

    tts._sdk = FakeClient()
    pcm = _synth(tts)
    assert pcm == b"\x03\x00" * 10
    assert captured["model"] == "gemini-3.8-flash-lite-tts"
    part = captured["contents"][0].parts[0]
    assert part.text == "Halo"
    assert part.speech_metadata.style == "jelas"
    assert captured["config"].response_modalities == ["AUDIO"]
    assert captured["config"].speech_config.voice_config.prebuilt_voice_config.voice_name == "Kore"


def test_extract_pcm_strips_wav_header_and_c2pa_trailer():
    from app.audio import extract_pcm, pcm_to_wav

    pcm = b"\x05\x00" * 100
    wav_with_c2pa = pcm_to_wav(pcm, 24000) + b"C2PA" + b"\x08\x00\x00\x00" + b"12345678"
    assert extract_pcm(wav_with_c2pa) == pcm
    assert extract_pcm(pcm) == pcm

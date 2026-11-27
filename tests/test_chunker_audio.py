import wave
from io import BytesIO

from app.audio import duration_seconds, ffmpeg_available, join_pcm, pcm_to_wav, tone_pcm, transcode
from app.chunker import chunk_text
from app.config import Settings
from app.modes import load_builtin_modes


def _settings(**kwargs) -> Settings:
    data = dict(
        _env_file=None,
        admin_secret="b" * 32,
        chunk_max_chars=40,
        chunk_gap_ms=0,
    )
    data.update(kwargs)
    return Settings(**data)


def test_sentences_and_long_split():
    settings = _settings()
    modes = load_builtin_modes(settings)
    chunks = chunk_text("Halo. Apa kabar? Baik!", modes["edukatif"], settings)
    assert [item.text for item in chunks] == ["Halo.", "Apa kabar?", "Baik!"]
    assert chunks[0].gap_before_ms == 0
    long = chunk_text("alpha, beta, gamma, delta, epsilon, zeta", None, _settings(chunk_max_chars=18))
    assert len(long) >= 2
    bare = chunk_text("tanpa titik sama sekali", None, settings)
    assert len(bare) == 1


def test_paragraph_and_chapter_gaps():
    settings = _settings(chunk_max_chars=800, chunk_gap_ms=0)
    modes = load_builtin_modes(settings)
    text = "Bab I. Hujan turun.\n\nRara menunggu."
    chunks = chunk_text(text, modes["audiobook"], settings)
    assert chunks[0].gap_before_ms == 1500
    assert chunks[0].chapter
    assert any(item.gap_before_ms == 700 for item in chunks[1:])


def test_pcm_wav_roundtrip():
    pcm = tone_pcm(0.2, 24000, 440)
    joined = join_pcm([(pcm, 0), (pcm, 100)], 24000)
    silence_bytes = int(24000 * 0.1) * 2
    assert len(joined) == len(pcm) * 2 + silence_bytes
    wav = pcm_to_wav(joined, 24000)
    assert wav[:4] == b"RIFF"
    with wave.open(BytesIO(wav), "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getsampwidth() == 2
        assert handle.getframerate() == 24000
        assert handle.getnframes() == len(joined) // 2
    assert duration_seconds(pcm, 24000) == 0.2


def test_ffmpeg_mp3_when_present():
    if not ffmpeg_available():
        return
    wav = pcm_to_wav(tone_pcm(0.3, 24000), 24000)
    mp3, mime = transcode(wav, "mp3")
    ogg, ogg_mime = transcode(wav, "ogg")
    mulaw, mulaw_mime = transcode(wav, "wav_8k_mulaw")
    assert mime == "audio/mpeg" and len(mp3) > 100
    assert ogg_mime == "audio/ogg" and ogg[:4] == b"OggS"
    assert mulaw_mime == "audio/wav" and mulaw[:4] == b"RIFF"

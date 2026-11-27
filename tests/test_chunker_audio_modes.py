from app.audio import concat_pcm, duration_seconds, pcm_to_wav, silence
from app.chunker import chunk_text, split_sentences
from app.modes import compose_style, effective_expression, load_yaml_modes
from app.pauses import apply_pauses
from app.presets import EXPRESSIONS, load_presets


def test_split_sentences_and_abbrev():
    assert split_sentences("Halo. Dunia!") == ["Halo.", "Dunia!"]
    assert split_sentences("Jl. Sudirman panjang.") == ["Jl. Sudirman panjang."]
    assert split_sentences("tanpa titik sama sekali") == ["tanpa titik sama sekali"]
    chunks = chunk_text(
        "a, " * 300,
        strategy="sentence",
        max_chars=80,
        chunk_gap_ms=0,
        paragraph_gap_ms=0,
        chapter_gap_ms=0,
    )
    assert len(chunks) > 1
    assert all(len(chunk.text) <= 80 for chunk in chunks)


def test_paragraph_and_chapter_gaps():
    text = "Paragraf satu.\n\nBab II\nLanjutan."
    chunks = chunk_text(
        text,
        strategy="paragraph",
        max_chars=800,
        chunk_gap_ms=0,
        paragraph_gap_ms=700,
        chapter_gap_ms=1500,
    )
    assert len(chunks) == 2
    assert chunks[0].gap_after_ms == 1500


def test_wav_header_and_concat():
    pcm = b"\x00\x01" * 100
    wav = pcm_to_wav(pcm, 24000)
    assert wav[:4] == b"RIFF"
    assert wav[8:12] == b"WAVE"
    assert int.from_bytes(wav[24:28], "little") == 24000
    assert int.from_bytes(wav[22:24], "little") == 1
    assert int.from_bytes(wav[34:36], "little") == 16
    assert wav[44:] == pcm
    gap = silence(1000, 24000)
    assert len(gap) == 24000 * 2
    joined = concat_pcm([pcm, gap])
    assert joined == pcm + gap
    assert duration_seconds(pcm, 24000) == round(len(pcm) / (24000 * 2), 3)


def test_builtin_modes_and_style_priority():
    modes = load_yaml_modes()
    assert set(modes) == {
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
    assert modes["berita"].default_voice == "narator_berita"
    assert modes["berita"].default_expression == "tegas"
    assert modes["berita"].paragraph_gap_ms == 600
    assert modes["berita"].normalizer_profile == "berita"
    assert modes["podcast"].multi_speaker is True
    assert modes["audiobook"].chunk_by == "paragraph"
    assert modes["audiobook"].chapter_gap_ms == 1500
    assert modes["cs_ivr"].recommended_format == "wav_8k_mulaw"
    presets = load_presets()
    assert len(presets) == 10
    base = presets["narator_berita"].base_style
    custom = compose_style(base, modes["berita"].style, EXPRESSIONS["ceria"]["style"], "gaya khusus")
    assert custom.startswith(base.rstrip("."))
    assert "gaya khusus" in custom
    assert modes["berita"].style not in custom
    plain = compose_style(base, modes["berita"].style, EXPRESSIONS["tegas"]["style"], None)
    assert "penyiar berita" in plain
    assert "meyakinkan" in plain
    assert effective_expression(None, modes["berita"], None) == "tegas"
    assert effective_expression("ceria", modes["berita"], None) == "ceria"
    assert effective_expression("ceria", modes["berita"], "custom") is None
    paused = apply_pauses("JAKARTA, 27/11/2026. Fakta.", modes["berita"].pause_rules)
    assert "<short pause>" in paused


def test_ffmpeg_mp3_when_available():
    import shutil

    if not shutil.which("ffmpeg"):
        return
    from app.audio import encode_audio

    audio, mime = encode_audio(b"\x00\x01" * 2000, 24000, "mp3")
    assert mime == "audio/mpeg"
    assert audio[:3] == b"ID3" or audio[0] == 0xFF

"""Render sampel statis untuk kartu suara dan mode.

Butuh GEMINI_API_KEY sungguhan dan ffmpeg. File ditulis ke static/samples.
Pratinjau di UI memakai file ini, jadi tidak memotong kuota pengguna.
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.audio import encode_audio  # noqa: E402
from app.config import load_settings  # noqa: E402
from app.gemini_client import GeminiTTSClient, SpeechRequest  # noqa: E402
from app.modes import compose_style, load_yaml_modes  # noqa: E402
from app.presets import EXPRESSIONS, load_presets  # noqa: E402


def main() -> None:
    settings = load_settings()
    if settings.gemini_mock or not settings.gemini_configured:
        sys.exit("Matikan GEMINI_MOCK dan isi GEMINI_API_KEY sebelum merender sampel.")
    client = GeminiTTSClient(settings)
    presets = load_presets()
    modes = load_yaml_modes()
    voice_dir = ROOT / "static" / "samples" / "voices"
    mode_dir = ROOT / "static" / "samples" / "modes"
    voice_dir.mkdir(parents=True, exist_ok=True)
    mode_dir.mkdir(parents=True, exist_ok=True)
    line = "Halo, ini contoh suara untuk studio Bahasa Indonesia."
    for preset in presets.values():
        result = client.synthesize_pcm(
            SpeechRequest(
                model=settings.gemini_tts_model,
                sample_rate=24000,
                text=line,
                style=preset.base_style,
                voice=preset.voice,
            )
        )
        audio, _mime = encode_audio(result.pcm, 24000, "mp3")
        (voice_dir / f"{preset.id}.mp3").write_bytes(audio)
        print(preset.id)
    for mode in modes.values():
        preset = presets[mode.default_voice]
        style = compose_style(
            preset.base_style,
            mode.style,
            EXPRESSIONS[mode.default_expression]["style"],
            None,
        )
        result = client.synthesize_pcm(
            SpeechRequest(
                model=mode.recommended_model if mode.recommended_model in settings.allowed_model_list else settings.gemini_tts_model,
                sample_rate=24000,
                text=mode.sample_text[:400],
                style=style,
                voice=preset.voice,
            )
        )
        audio, _mime = encode_audio(result.pcm, 24000, "mp3")
        (mode_dir / f"{mode.id}.mp3").write_bytes(audio)
        print(mode.id)


if __name__ == "__main__":
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("GEMINI_API_KEY belum diisi.")
    main()

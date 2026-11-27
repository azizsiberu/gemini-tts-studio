"""Render sampel statis untuk kartu suara dan mode.

Sampel disimpan di static/samples dan tidak memotong kuota pengguna,
tetapi tetap memakai Gemini API Key admin. Lewati dengan --mock untuk
nada uji tanpa jaringan.

    python scripts/render_samples.py
    python scripts/render_samples.py --mock
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.audio import pcm_to_wav, transcode  # noqa: E402
from app.config import Settings  # noqa: E402
from app.gemini_client import GeminiTTSClient  # noqa: E402
from app.modes import build_style, load_builtin_modes  # noqa: E402
from app.presets import load_presets  # noqa: E402

SENTENCE = "Halo, ini sampel suara untuk studio."


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    settings = Settings()
    if args.mock:
        settings.gemini_mock = True
    if not settings.gemini_mock and not settings.gemini_configured():
        print("GEMINI_API_KEY kosong. Pakai --mock untuk nada uji.")
        return 1
    client = GeminiTTSClient(settings)
    presets = load_presets(settings)
    modes = load_builtin_modes(settings)
    preset_dir = ROOT / "static" / "samples" / "presets"
    mode_dir = ROOT / "static" / "samples" / "modes"
    preset_dir.mkdir(parents=True, exist_ok=True)
    mode_dir.mkdir(parents=True, exist_ok=True)

    for preset in presets.values():
        style, _expr = build_style(
            preset=preset,
            mode=None,
            expression="normal",
            explicit_style=None,
            voice_name=None,
            locale=settings.style_locale,
        )
        pcm = client.synthesize(
            model=settings.gemini_tts_model,
            text=SENTENCE,
            style=style,
            voice=preset.voice,
            sample_rate=24000,
        )
        wav = pcm_to_wav(pcm, 24000)
        audio, _mime = transcode(wav, "mp3")
        (preset_dir / f"{preset.id}.mp3").write_bytes(audio)
        print(f"preset {preset.id}")

    for mode in modes.values():
        preset = presets[mode.default_voice]
        style, _expr = build_style(
            preset=preset,
            mode=mode,
            expression=None,
            explicit_style=None,
            voice_name=None,
            locale=settings.style_locale,
        )
        pcm = client.synthesize(
            model=mode.recommended_model,
            text=mode.sample_text[:400],
            style=style,
            voice=preset.voice,
            sample_rate=24000,
        )
        wav = pcm_to_wav(pcm, 24000)
        audio, _mime = transcode(wav, "mp3")
        (mode_dir / f"{mode.id}.mp3").write_bytes(audio)
        print(f"mode {mode.id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

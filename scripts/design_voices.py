"""Buat suara voice design sekali, lalu simpan ID-nya di env VOICE_ID_*.

Jalankan manual oleh admin. Tidak dipanggil aplikasi saat request.

    python scripts/design_voices.py

Butuh GEMINI_API_KEY. google-genai >= 2.25 memanggil POST /v1beta/voices
dengan type prompted dan store=true.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.presets import load_presets  # noqa: E402


def main() -> int:
    settings = Settings()
    key = settings.resolved_gemini_key()
    if not key:
        print("GEMINI_API_KEY kosong. Tidak ada suara yang dibuat.")
        return 1
    from google import genai

    client = genai.Client(api_key=key, http_options={"api_version": "v1beta", "retry_options": {"attempts": 1}})
    presets = load_presets(settings)
    targets = ["anak_laki", "anak_perempuan", "lansia_laki", "lansia_perempuan"]
    print("Salin baris berikut ke .env setelah ID keluar. Jangan commit file itu.")
    for preset_id in targets:
        preset = presets[preset_id]
        if not preset.design_prompt:
            continue
        voice = client.voices.create(
            voice={
                "type": "prompted",
                "display_name": preset.name,
                "language_code": "id-ID",
                "description": preset.design_prompt,
                "prompted": {"input": preset.design_prompt},
            },
            api_version="v1beta",
            store=True,
        )
        voice_id = getattr(voice, "id", None) or getattr(voice, "name", None)
        env_name = "VOICE_ID_" + preset_id.upper()
        print(f"{env_name}={voice_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

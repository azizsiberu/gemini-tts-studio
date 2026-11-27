"""Buat empat suara Voice design sekali, lalu cetak ID untuk env.

Jalankan manual oleh admin. Butuh GEMINI_API_KEY sungguhan.
Hasilnya disimpan di stdout, bukan di repo.
"""

import os
import sys

from google import genai

VOICES = {
    "VOICE_ID_ANAK_LAKI": "Anak laki-laki Indonesia sekitar 8 tahun, ceria, polos, suara ringan, logat Indonesia baku.",
    "VOICE_ID_ANAK_PEREMPUAN": "Anak perempuan Indonesia sekitar 8 tahun, ceria, lembut, suara ringan, logat Indonesia baku.",
    "VOICE_ID_LANSIA_LAKI": "Laki-laki Indonesia lanjut usia, suara matang, pelan, bijak, logat Indonesia baku.",
    "VOICE_ID_LANSIA_PEREMPUAN": "Perempuan Indonesia lanjut usia, suara lembut, hangat, pelan, logat Indonesia baku.",
}


def main() -> None:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        sys.exit("GEMINI_API_KEY belum diisi. Jangan jalankan skrip ini dengan key palsu.")
    client = genai.Client(api_key=key, http_options={"api_version": "v1beta"})
    for env_name, prompt in VOICES.items():
        voice = client.voices.create(
            api_version="v1beta",
            store=True,
            voice={
                "type": "prompted",
                "display_name": env_name.removeprefix("VOICE_ID_").replace("_", " ").title(),
                "description": prompt,
                "language_code": "id-ID",
                "prompted": {"input": prompt},
            },
        )
        voice_id = getattr(voice, "id", None) or getattr(voice, "name", "")
        print(f"{env_name}={voice_id}")
    print("Salin baris di atas ke .env. Dengarkan sampel sebelum melepas badge beta.")


if __name__ == "__main__":
    main()

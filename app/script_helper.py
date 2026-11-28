import json
import re

from app.config import Settings
from app.gemini_client import GeminiTTSClient
from app.modes import Mode

_NUMBERS = re.compile(r"\d+(?:[.,]\d+)*")


def number_warning(source: str, script: str) -> list[str]:
    if sorted(_NUMBERS.findall(source)) != sorted(_NUMBERS.findall(script)):
        return ["Angka di naskah tidak sama dengan teks asli. Periksa sebelum generate."]
    return []


def build_prompt(source: str, mode: Mode | None) -> str:
    mode_name = mode.name if mode else "umum"
    podcast = ""
    if mode and mode.multi_speaker:
        podcast = ' Untuk podcast, tulis setiap giliran sebagai "Nama: kalimat".'
    return (
        "Rapikan teks berikut menjadi naskah yang enak diucapkan dalam Bahasa Indonesia "
        f"untuk mode {mode_name}. Aturan ketat: jangan menambah fakta, angka, nama, klaim, "
        "atau janji yang tidak ada di teks asli. Boleh memperbaiki ejaan ringan, memecah "
        f"kalimat panjang, dan menambah transisi pendek.{podcast} "
        'Balas hanya JSON dengan bentuk {"script":"...","notes":["..."]}.\n\n'
        f"Teks asli:\n{source}"
    )


def parse_model_output(raw: str, source: str) -> tuple[str, list[str]]:
    stripped = raw.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?", "", stripped).strip()
        stripped = re.sub(r"```$", "", stripped).strip()
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        return raw.strip(), ["Model tidak mengembalikan catatan terstruktur."]
    script = str(data.get("script") or "").strip()
    notes = data.get("notes") or []
    if not isinstance(notes, list):
        notes = [str(notes)]
    notes = [str(item) for item in notes if str(item).strip()]
    if not script:
        return source, ["Model mengembalikan naskah kosong, teks asli dipertahankan."]
    return script, notes


def run_script(
    *,
    source: str,
    mode: Mode | None,
    settings: Settings,
    client: GeminiTTSClient,
) -> dict:
    model = settings.script_model or settings.gemini_tts_model
    if settings.gemini_mock and client.text_transport is None:
        script = source.strip()
        if script:
            script = script[0].upper() + script[1:]
        notes = ["Mock: huruf awal dijadikan kapital. Tidak ada fakta yang ditambah."]
        return {
            "script": script,
            "notes": notes,
            "warnings": number_warning(source, script),
            "model": model,
        }
    raw = client.rewrite_script(source, build_prompt(source, mode), model)
    script, notes = parse_model_output(raw, source)
    return {
        "script": script,
        "notes": notes,
        "warnings": number_warning(source, script),
        "model": model,
    }

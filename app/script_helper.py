import re
from dataclasses import dataclass

from app.config import Settings
from app.modes import ContentMode

_NUMBERS = re.compile(r"\d+(?:[.,]\d+)*")


@dataclass
class ScriptResult:
    script: str
    notes: list[str]
    warnings: list[str]


class ScriptHelper:
    def __init__(self, settings: Settings, complete=None) -> None:
        self.settings = settings
        self._complete = complete

    def rewrite(self, text: str, mode: ContentMode | None) -> ScriptResult:
        if self._complete is not None:
            script, notes = self._complete(text, mode)
        elif self.settings.gemini_mock:
            script, notes = _tidy(text)
        elif not self.settings.script_model or not self.settings.gemini_configured:
            from app.gemini_client import GeminiNotConfigured

            raise GeminiNotConfigured()
        else:
            script, notes = self._sdk(text, mode)
        warnings = number_warnings(text, script)
        return ScriptResult(script=script.strip(), notes=notes, warnings=warnings)

    def _sdk(self, text: str, mode: ContentMode | None) -> tuple[str, list[str]]:
        from google import genai

        mode_name = mode.name if mode else "umum"
        mode_style = mode.style if mode else "kalimat lisan yang jelas"
        podcast = bool(mode and mode.multi_speaker)
        shape = (
            "Untuk podcast, tulis naskah dengan format 'Nama: kalimat' dan paling banyak dua nama."
            if podcast
            else "Tulis naskah satu suara."
        )
        prompt = (
            "Kamu merapikan teks menjadi naskah yang enak diucapkan.\n"
            "Aturan ketat: jangan menambah fakta, angka, nama, klaim, atau janji yang tidak ada di teks asli. "
            "Jangan menghapus angka. Hanya rapikan kalimat, pecah kalimat yang terlalu panjang, "
            "dan sesuaikan nada dengan mode.\n"
            f"Mode: {mode_name}. Gaya: {mode_style}. {shape}\n"
            "Balas hanya dengan naskah, tanpa catatan.\n\n"
            f"Teks asli:\n{text}"
        )
        client = genai.Client(
            api_key=self.settings.resolved_gemini_key(),
            http_options={"api_version": "v1beta"},
        )
        response = client.models.generate_content(model=self.settings.script_model, contents=prompt)
        script = (getattr(response, "text", None) or "").strip()
        return script, ["naskah dirapikan sesuai mode"]


def number_warnings(source: str, output: str) -> list[str]:
    missing = []
    for number in _NUMBERS.findall(source):
        variants = {number, number.replace(",", "."), number.replace(".", ""), number.replace(",", "")}
        if not any(item and item in output for item in variants):
            missing.append(number)
    if not missing:
        return []
    shown = ", ".join(missing[:8])
    return [f"Angka yang hilang dari naskah: {shown}"]


def _tidy(text: str) -> tuple[str, list[str]]:
    cleaned = " ".join(line.strip() for line in text.splitlines() if line.strip())
    notes = ["spasi dan baris kosong dirapikan"]
    if cleaned and cleaned[0].islower():
        cleaned = cleaned[0].upper() + cleaned[1:]
        notes.append("huruf pertama dijadikan kapital")
    return cleaned, notes

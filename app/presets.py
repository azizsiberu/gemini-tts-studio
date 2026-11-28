import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from app.config import Settings

PRESET_PATH = Path(__file__).resolve().parent / "presets.yaml"

PREBUILT_VOICES = [
    "Zephyr",
    "Puck",
    "Charon",
    "Kore",
    "Fenrir",
    "Leda",
    "Orus",
    "Aoede",
    "Callirrhoe",
    "Autonoe",
    "Enceladus",
    "Iapetus",
    "Umbriel",
    "Algieba",
    "Despina",
    "Erinome",
    "Algenib",
    "Rasalgethi",
    "Laomedeia",
    "Achernar",
    "Alnilam",
    "Schedar",
    "Gacrux",
    "Pulcherrima",
    "Achird",
    "Zubenelgenubi",
    "Vindemiatrix",
    "Sadachbia",
    "Sadaltager",
    "Sulafat",
]

EXPRESSIONS: dict[str, dict[str, str]] = {
    "normal": {
        "name": "Normal",
        "style": "intonasi standar, natural, jelas",
        "style_en": "standard intonation, natural, clear",
    },
    "ceria": {
        "name": "Ceria",
        "style": "bersemangat, senang, antusias",
        "style_en": "cheerful, happy, enthusiastic",
    },
    "tenang": {
        "name": "Tenang",
        "style": "lembut, santai, menenangkan, tempo agak pelan",
        "style_en": "soft, relaxed, calming, slightly slow",
    },
    "tegas": {
        "name": "Tegas",
        "style": "serius, kuat, meyakinkan",
        "style_en": "serious, strong, convincing",
    },
    "sedih": {
        "name": "Sedih",
        "style": "pelan, emosional, penuh empati",
        "style_en": "slow, emotional, empathetic",
    },
    "berbisik": {
        "name": "Berbisik",
        "style": "berbisik, volume pelan",
        "style_en": "whispered, quiet volume",
    },
}

_ENV = re.compile(r"\$\{([A-Z0-9_]+):-([^}]+)\}")


@dataclass
class Preset:
    id: str
    name: str
    gender: str
    age_group: str
    voice: str
    descriptor: str
    beta: bool
    description: str
    base_style: str
    base_style_en: str
    design_prompt: str

    def style(self, locale: str) -> str:
        if locale == "en" and self.base_style_en:
            return self.base_style_en
        return self.base_style

    @property
    def designed(self) -> bool:
        return is_designed_voice(self.voice)


def is_prebuilt_voice(name: str) -> bool:
    return name in PREBUILT_VOICES


def is_designed_voice(name: str) -> bool:
    return name.startswith("voice_") or name.startswith("voicekey_")


def _expand(value: str, env: dict[str, str]) -> str:
    def repl(match: re.Match[str]) -> str:
        current = (env.get(match.group(1)) or "").strip()
        return current or match.group(2)

    return _ENV.sub(repl, value)


def load_presets(settings: Settings) -> dict[str, Preset]:
    raw = yaml.safe_load(PRESET_PATH.read_text(encoding="utf-8")) or {}
    env = settings.voice_env()
    presets: dict[str, Preset] = {}
    for preset_id, item in raw.items():
        presets[preset_id] = Preset(
            id=preset_id,
            name=item["name"],
            gender=item.get("gender") or "",
            age_group=item.get("age_group") or "",
            voice=_expand(str(item["voice"]), env),
            descriptor=item.get("descriptor") or "",
            beta=bool(item.get("beta", False)),
            description=item.get("description") or "",
            base_style=item.get("base_style") or "",
            base_style_en=item.get("base_style_en") or "",
            design_prompt=item.get("design_prompt") or "",
        )
    return presets


def expression_style(expression_id: str, locale: str) -> str:
    item = EXPRESSIONS[expression_id]
    if locale == "en":
        return item["style_en"]
    return item["style"]

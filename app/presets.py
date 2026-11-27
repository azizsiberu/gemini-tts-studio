import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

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

EXPRESSIONS = {
    "normal": {"name": "Normal", "style": "intonasi standar, natural, jelas"},
    "ceria": {"name": "Ceria", "style": "bersemangat, senang, antusias"},
    "tenang": {"name": "Tenang", "style": "lembut, santai, menenangkan, tempo agak pelan"},
    "tegas": {"name": "Tegas", "style": "serius, kuat, meyakinkan"},
    "sedih": {"name": "Sedih", "style": "pelan, emosional, penuh empati"},
    "berbisik": {"name": "Berbisik", "style": "berbisik, volume pelan"},
}

_ENV = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")
PRESET_PATH = Path(__file__).resolve().parent / "presets.yaml"


@dataclass
class Preset:
    id: str
    name: str
    gender: str
    age_group: str
    voice: str
    descriptor: str
    beta: bool
    blurb: str
    base_style: str

    def public_dict(self, sample_url: str | None = None) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "gender": self.gender,
            "age_group": self.age_group,
            "descriptor": self.descriptor,
            "beta": self.beta,
            "blurb": self.blurb,
            "voice": self.voice,
            "sample_audio_url": sample_url,
        }


def expand_env(value: str) -> str:
    def repl(match: re.Match) -> str:
        found = os.environ.get(match.group(1), "")
        if found.strip():
            return found.strip()
        return match.group(2) or ""

    return _ENV.sub(repl, value)


def load_presets(path: Path | None = None) -> dict[str, Preset]:
    raw = yaml.safe_load((path or PRESET_PATH).read_text(encoding="utf-8")) or {}
    presets: dict[str, Preset] = {}
    for key, item in raw.items():
        presets[key] = Preset(
            id=key,
            name=item["name"],
            gender=item.get("gender") or "",
            age_group=item.get("age_group") or "",
            voice=expand_env(str(item["voice"])),
            descriptor=item.get("descriptor") or "",
            beta=bool(item.get("beta", False)),
            blurb=item.get("blurb") or "",
            base_style=item.get("base_style") or "",
        )
    return presets


def is_prebuilt(voice: str) -> bool:
    return voice in PREBUILT_VOICES


def is_designed(voice: str) -> bool:
    return voice.startswith("voice_")

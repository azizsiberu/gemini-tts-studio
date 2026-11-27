import shutil
import struct
import subprocess


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def pcm_to_wav(pcm: bytes, sample_rate: int, channels: int = 1, bits: int = 16) -> bytes:
    if len(pcm) % 2 == 1:
        pcm += b"\x00"
    data_size = len(pcm)
    byte_rate = sample_rate * channels * bits // 8
    block_align = channels * bits // 8
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + data_size,
        b"WAVE",
        b"fmt ",
        16,
        1,
        channels,
        sample_rate,
        byte_rate,
        block_align,
        bits,
        b"data",
        data_size,
    )
    return header + pcm


def silence(ms: int, sample_rate: int) -> bytes:
    if ms <= 0:
        return b""
    samples = sample_rate * ms // 1000
    return b"\x00\x00" * samples


def concat_pcm(parts: list[bytes]) -> bytes:
    return b"".join(parts)


def duration_seconds(pcm: bytes, sample_rate: int) -> float:
    if sample_rate <= 0:
        return 0.0
    return round(len(pcm) / (sample_rate * 2), 3)


def _ffmpeg(wav: bytes, args: list[str]) -> bytes:
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg tidak terpasang")
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", "pipe:0", *args, "pipe:1"],
        input=wav,
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        detail = proc.stderr.decode("utf-8", errors="replace")[:300]
        raise RuntimeError(detail or "ffmpeg gagal")
    return proc.stdout


def encode_audio(pcm: bytes, sample_rate: int, fmt: str) -> tuple[bytes, str]:
    wav = pcm_to_wav(pcm, sample_rate)
    if fmt == "wav":
        return wav, "audio/wav"
    if fmt == "mp3":
        data = _ffmpeg(wav, ["-codec:a", "libmp3lame", "-q:a", "4", "-f", "mp3"])
        return data, "audio/mpeg"
    if fmt == "ogg":
        data = _ffmpeg(wav, ["-codec:a", "libopus", "-f", "ogg"])
        return data, "audio/ogg"
    if fmt == "wav_8k_mulaw":
        data = _ffmpeg(wav, ["-ar", "8000", "-ac", "1", "-codec:a", "pcm_mulaw", "-f", "wav"])
        return data, "audio/wav"
    raise ValueError(f"format tidak dikenal: {fmt}")

import io
import math
import shutil
import struct
import subprocess
import wave


def silence(ms: int, sample_rate: int) -> bytes:
    if ms <= 0:
        return b""
    frames = int(sample_rate * ms / 1000)
    return b"\x00\x00" * frames


def join_pcm(parts: list[tuple[bytes, int]], sample_rate: int) -> bytes:
    out = bytearray()
    for pcm, gap_before in parts:
        if gap_before > 0:
            out += silence(gap_before, sample_rate)
        if len(pcm) % 2:
            pcm = pcm[:-1]
        out += pcm
    return bytes(out)


def extract_pcm(raw: bytes) -> bytes:
    """Return raw PCM bytes. If upstream returned a WAV container (e.g. with RIFF header
    and trailing C2PA provenance metadata), strip the container and return only audio frames.
    """
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WAVE":
        try:
            with wave.open(io.BytesIO(raw), "rb") as handle:
                return handle.readframes(handle.getnframes())
        except wave.Error:
            return raw
    return raw


def pcm_to_wav(pcm: bytes, sample_rate: int = 24000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm)
    return buffer.getvalue()


def duration_seconds(pcm: bytes, sample_rate: int) -> float:
    if sample_rate <= 0:
        return 0.0
    return round((len(pcm) // 2) / sample_rate, 3)


def tone_pcm(duration_s: float, sample_rate: int = 24000, freq: float = 220.0) -> bytes:
    count = max(1, int(duration_s * sample_rate))
    amplitude = int(0.18 * 32767)
    frames = bytearray()
    attack = max(1, int(sample_rate * 0.02))
    release = max(1, int(sample_rate * 0.05))
    for index in range(count):
        if index < attack:
            env = index / attack
        elif index > count - release:
            env = max(0.0, (count - index) / release)
        else:
            env = 1.0
        sample = int(amplitude * env * math.sin(2 * math.pi * freq * index / sample_rate))
        frames += struct.pack("<h", sample)
    return bytes(frames)


def mock_pcm(text: str, sample_rate: int = 24000) -> bytes:
    duration = min(6.0, max(0.45, len(text) * 0.055))
    freq = 160 + (sum(ord(char) for char in text) % 180)
    return tone_pcm(duration, sample_rate, freq)


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def transcode(wav_bytes: bytes, fmt: str) -> tuple[bytes, str]:
    if fmt == "wav":
        return wav_bytes, "audio/wav"
    if not ffmpeg_available():
        raise RuntimeError("ffmpeg tidak terpasang")
    if fmt == "mp3":
        args = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-codec:a",
            "libmp3lame",
            "-q:a",
            "4",
            "-f",
            "mp3",
            "pipe:1",
        ]
        mime = "audio/mpeg"
    elif fmt == "ogg":
        args = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-codec:a",
            "libopus",
            "-f",
            "ogg",
            "pipe:1",
        ]
        mime = "audio/ogg"
    elif fmt == "wav_8k_mulaw":
        args = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-ar",
            "8000",
            "-ac",
            "1",
            "-c:a",
            "pcm_mulaw",
            "-f",
            "wav",
            "pipe:1",
        ]
        mime = "audio/wav"
    else:
        raise RuntimeError(f"format tidak dikenal: {fmt}")
    proc = subprocess.run(args, input=wav_bytes, capture_output=True, check=False)
    if proc.returncode != 0 or not proc.stdout:
        detail = proc.stderr.decode("utf-8", errors="replace")[:300]
        raise RuntimeError(detail or "ffmpeg gagal")
    return proc.stdout, mime

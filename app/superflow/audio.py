"""Microphone capture.

Fixes over v1.0.x:
- chunks are never dropped when the driver reports an overflow
- proper polyphase resampling to 16 kHz (v1.0.x used linear interpolation, which aliases)
- frames are guarded by a lock (callback thread vs. stop)
- leading/trailing silence is trimmed before transcription
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass
from math import gcd
from pathlib import Path

import numpy as np

from .config import SAMPLE_RATE


@dataclass(frozen=True)
class Microphone:
    index: int
    name: str
    is_default: bool = False
    wasapi: bool = False


def _preferred_hostapi(sd) -> tuple[int, int, bool]:
    """(hostapi index, its default input device, is_wasapi). WASAPI gives full device
    names (MME cuts them to 31 characters) and lists each mic once."""
    apis = sd.query_hostapis()
    for i, api in enumerate(apis):
        if "WASAPI" in api["name"] and api.get("default_input_device", -1) >= 0:
            return i, api["default_input_device"], True
    default_in = sd.default.device[0]
    if default_in is None or default_in < 0:
        return 0, -1, False
    return sd.query_devices(default_in)["hostapi"], default_in, False


def list_microphones() -> list[Microphone]:
    import sounddevice as sd

    try:
        devices = sd.query_devices()
        api, default_in, wasapi = _preferred_hostapi(sd)
    except Exception:
        return []
    mics: list[Microphone] = []
    seen: set[str] = set()
    for i, d in enumerate(devices):
        if int(d.get("max_input_channels", 0)) <= 0 or d.get("hostapi") != api:
            continue
        name = str(d["name"]).strip()
        if name in seen or "Sound Mapper" in name or "Primary Sound Capture" in name:
            continue
        seen.add(name)
        mics.append(Microphone(i, name, i == default_in, wasapi))
    mics.sort(key=lambda m: not m.is_default)
    return mics


def find_microphone(name: str) -> Microphone | None:
    mics = list_microphones()
    if name:
        for m in mics:
            if m.name == name:
                return m
        for m in mics:  # a name saved from another audio API may be cut short
            if m.name.startswith(name) or name.startswith(m.name):
                return m
    for m in mics:
        if m.is_default:
            return m
    return mics[0] if mics else None


def _stream_kwargs(mic: Microphone) -> dict:
    import sounddevice as sd

    return {"extra_settings": sd.WasapiSettings(auto_convert=True)} if mic.wasapi else {}


def resample(audio: np.ndarray, source_rate: int, target_rate: int = SAMPLE_RATE) -> np.ndarray:
    audio = np.asarray(audio, dtype=np.float32).reshape(-1)
    if source_rate == target_rate or audio.size == 0:
        return audio
    from scipy.signal import resample_poly

    g = gcd(int(source_rate), int(target_rate))
    return resample_poly(audio, target_rate // g, source_rate // g).astype(np.float32)


def trim_silence(audio: np.ndarray, rate: int = SAMPLE_RATE, pad_s: float = 0.25) -> np.ndarray:
    """Cut silence at both ends using a simple adaptive energy gate."""
    if audio.size < rate // 4:
        return audio
    frame = rate // 50  # 20 ms
    n = audio.size // frame
    if n == 0:
        return audio
    rms = np.sqrt(np.mean(audio[: n * frame].reshape(n, frame) ** 2, axis=1))
    noise = float(np.percentile(rms, 10))
    peak = float(rms.max())
    if peak < 1e-4:
        return audio[:0]
    threshold = max(noise * 3.0, peak * 0.05, 2e-4)
    voiced = np.where(rms > threshold)[0]
    if voiced.size == 0:
        return audio[:0]
    pad = int(pad_s * rate)
    start = max(0, voiced[0] * frame - pad)
    end = min(audio.size, (voiced[-1] + 1) * frame + pad)
    return audio[start:end]


def peak_level(audio: np.ndarray) -> float:
    return float(np.max(np.abs(audio))) if audio.size else 0.0


class Recorder:
    """Records from one microphone. `level` (0..1) is updated live for the waveform."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._frames: list[np.ndarray] = []
        self._stream = None
        self._rate = SAMPLE_RATE
        self._fake_thread: threading.Thread | None = None
        self._fake_stop = threading.Event()
        self.level = 0.0
        self.overflows = 0
        self.started_at = 0.0

    @property
    def active(self) -> bool:
        return self._stream is not None or (self._fake_thread is not None and self._fake_thread.is_alive())

    def start(self, mic: Microphone | None) -> None:
        with self._lock:
            self._frames = []
        self.level = 0.0
        self.overflows = 0
        self.started_at = time.monotonic()

        fake = os.environ.get("SUPERFLOW_FAKE_MIC")
        if fake:
            self._start_fake(Path(fake))
            return
        if mic is None:
            raise RuntimeError("No microphone found.")

        import sounddevice as sd

        info = sd.query_devices(mic.index)
        rate = int(round(float(info.get("default_samplerate") or SAMPLE_RATE))) or SAMPLE_RATE
        self._rate = rate
        stream = sd.InputStream(
            samplerate=rate, channels=1, dtype="float32", device=mic.index,
            blocksize=0, latency="low", callback=self._callback, **_stream_kwargs(mic),
        )
        stream.start()
        self._stream = stream

    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ARG002
        if status:
            self.overflows += 1  # keep the audio anyway; dropping it loses words
        chunk = indata[:, 0].copy()
        with self._lock:
            self._frames.append(chunk)
        if chunk.size:
            rms = float(np.sqrt(np.mean(chunk * chunk)))
            self.level = max(0.0, min(1.0, rms * 14.0))

    def _start_fake(self, path: Path) -> None:
        """Dev/testing: stream a WAV file as if it were the microphone, in real time."""
        import wave

        with wave.open(str(path), "rb") as w:  # 16-bit PCM test clips; stdlib only, works in the EXE
            rate, channels = w.getframerate(), w.getnchannels()
            raw = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2")
        data = (raw.reshape(-1, channels).mean(axis=1) / 32768.0).astype(np.float32)
        self._rate = rate
        self._fake_stop.clear()

        def feed() -> None:
            block = rate // 50
            for i in range(0, data.size, block):
                if self._fake_stop.is_set():
                    return
                self._callback(data[i : i + block].reshape(-1, 1), block, None, None)
                time.sleep(block / rate)

        self._fake_thread = threading.Thread(target=feed, daemon=True)
        self._fake_thread.start()

    def stop(self) -> np.ndarray:
        """Stop and return 16 kHz mono float32 audio."""
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        if self._fake_thread is not None:
            self._fake_stop.set()
            self._fake_thread.join(timeout=1)
            self._fake_thread = None
        with self._lock:
            frames, self._frames = self._frames, []
        self.level = 0.0
        if not frames:
            return np.zeros(0, dtype=np.float32)
        return resample(np.concatenate(frames), self._rate)

    def cancel(self) -> None:
        self.stop()

    def elapsed(self) -> float:
        return time.monotonic() - self.started_at if self.active else 0.0


class LevelMonitor:
    """Live input level for the Settings mic meter (separate from recording)."""

    def __init__(self) -> None:
        self._stream = None
        self.level = 0.0

    def start(self, mic: Microphone | None) -> None:
        self.stop()
        if mic is None:
            return
        import sounddevice as sd

        def cb(indata, frames, t, status):  # noqa: ARG001
            rms = float(np.sqrt(np.mean(indata[:, 0] ** 2))) if frames else 0.0
            self.level = max(0.0, min(1.0, rms * 14.0))

        try:
            info = sd.query_devices(mic.index)
            self._stream = sd.InputStream(
                samplerate=int(info.get("default_samplerate") or SAMPLE_RATE), channels=1,
                dtype="float32", device=mic.index, callback=cb, **_stream_kwargs(mic),
            )
            self._stream.start()
        except Exception:
            self._stream = None

    def stop(self) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
        self._stream = None
        self.level = 0.0

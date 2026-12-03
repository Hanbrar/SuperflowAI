"""Speech-to-text engines and model downloads. Everything runs locally."""

from __future__ import annotations

import os

# Stream files straight into the target folder so the progress bar can measure them
# (the Xet backend downloads to a separate cache first, which hides progress).
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")

import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from . import config


@dataclass(frozen=True)
class ModelSpec:
    id: str
    label: str
    description: str
    engine: str  # "onnx" (onnx-asr) | "whisper" (faster-whisper)
    repo: str
    files: tuple[str, ...]
    size_mb: int
    loader_name: str = ""


MODELS: dict[str, ModelSpec] = {
    "parakeet-v2": ModelSpec(
        id="parakeet-v2",
        label="Accurate",
        description="NVIDIA Parakeet TDT 0.6B v2. Best accuracy, fast on most PCs.",
        engine="onnx",
        repo="istupakov/parakeet-tdt-0.6b-v2-onnx",
        files=("config.json", "vocab.txt", "nemo128.onnx", "encoder-model.int8.onnx", "decoder_joint-model.int8.onnx"),
        size_mb=662,
        loader_name="nemo-parakeet-tdt-0.6b-v2",
    ),
    "whisper-small-en": ModelSpec(
        id="whisper-small-en",
        label="Light",
        description="OpenAI Whisper small.en. Smaller download, for older PCs.",
        engine="whisper",
        repo="Systran/faster-whisper-small.en",
        files=("config.json", "model.bin", "tokenizer.json", "vocabulary.txt"),
        size_mb=484,
    ),
}
DEFAULT_MODEL = "parakeet-v2"

ProgressFn = Callable[[int, int], None]


def model_dir(spec: ModelSpec) -> Path:
    return config.models_dir() / spec.id


def is_downloaded(spec: ModelSpec) -> bool:
    return (model_dir(spec) / ".complete").exists()


def _folder_bytes(path: Path) -> int:
    total = 0
    for p in path.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            pass
    return total


def download(spec: ModelSpec, on_progress: ProgressFn | None = None) -> Path:
    """Download a model into the SuperFlow models folder, reporting bytes as they arrive."""
    from huggingface_hub import HfApi, snapshot_download

    target = model_dir(spec)
    target.mkdir(parents=True, exist_ok=True)
    total = spec.size_mb * 1_000_000
    try:
        info = HfApi().model_info(spec.repo, files_metadata=True)
        sizes = [s.size or 0 for s in info.siblings if s.rfilename in spec.files]
        if sum(sizes):
            total = sum(sizes)
    except Exception:
        pass

    done = threading.Event()
    error: list[BaseException] = []

    def worker() -> None:
        try:
            snapshot_download(spec.repo, local_dir=target, allow_patterns=list(spec.files))
        except BaseException as exc:  # surfaced below
            error.append(exc)
        finally:
            done.set()

    threading.Thread(target=worker, daemon=True).start()
    while not done.wait(0.25):
        if on_progress:
            on_progress(min(_folder_bytes(target), total), total)
    if error:
        raise RuntimeError(f"Download failed: {error[0]}") from error[0]
    (target / ".complete").write_text(time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
    if on_progress:
        on_progress(total, total)
    return target


def delete(spec: ModelSpec) -> None:
    shutil.rmtree(model_dir(spec), ignore_errors=True)


def split_long(audio: np.ndarray, rate: int = config.SAMPLE_RATE, target_s: float = 30.0,
               window_s: float = 6.0, max_s: float = 40.0) -> list[np.ndarray]:
    """Split long recordings into ~30 s chunks, cutting at the quietest 20 ms
    within a few seconds of each boundary so words are not cut in half."""
    if audio.size <= max_s * rate:
        return [audio]
    frame = rate // 50
    chunks: list[np.ndarray] = []
    start = 0
    while audio.size - start > max_s * rate:
        lo = start + int((target_s - window_s) * rate)
        hi = start + int((target_s + window_s) * rate)
        seg = audio[lo:hi]
        n = seg.size // frame
        energy = (seg[: n * frame].reshape(n, frame) ** 2).mean(axis=1)
        cut = lo + int(np.argmin(energy)) * frame + frame // 2
        chunks.append(audio[start:cut])
        start = cut
    chunks.append(audio[start:])
    return chunks


class Transcriber:
    """Loads one model and turns 16 kHz mono audio into text."""

    def __init__(self, spec: ModelSpec) -> None:
        self.spec = spec
        self._engine = None
        self._lock = threading.Lock()

    @property
    def loaded(self) -> bool:
        return self._engine is not None

    def load(self) -> None:
        with self._lock:
            if self._engine is not None:
                return
            path = model_dir(self.spec)
            if self.spec.engine == "onnx":
                import onnx_asr

                self._engine = onnx_asr.load_model(
                    self.spec.loader_name, path=path, quantization="int8", providers=["CPUExecutionProvider"]
                )
            else:
                from faster_whisper import WhisperModel

                self._engine = WhisperModel(str(path), device="cpu", compute_type="int8")
        # Warm-up so the first real dictation is not slower than the rest.
        self.transcribe(np.zeros(config.SAMPLE_RATE // 2, dtype=np.float32))

    def transcribe(self, audio: np.ndarray) -> str:
        if self._engine is None:
            raise RuntimeError("Model is not loaded yet.")
        audio = np.asarray(audio, dtype=np.float32)
        with self._lock:
            if self.spec.engine == "onnx":
                parts = [str(self._engine.recognize(c, sample_rate=config.SAMPLE_RATE)).strip()
                         for c in split_long(audio)]
                return " ".join(p for p in parts if p)
            segments, _ = self._engine.transcribe(
                audio, language="en", beam_size=5, vad_filter=True,
                condition_on_previous_text=False, without_timestamps=True,
            )
            return " ".join(s.text.strip() for s in segments).strip()

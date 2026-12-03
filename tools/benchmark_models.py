"""Compare local speech-to-text models on the same English clips.

Usage (from the repo root, inside the dev venv):

    python tools/benchmark_models.py prepare      # download test clips into .bench/
    python tools/benchmark_models.py run          # run every model, write .bench/results.json
    python tools/benchmark_models.py report       # print a markdown table

Each model runs in its own subprocess so peak RAM is measured cleanly.
Test data (all CC-BY-4.0): LibriSpeech test-clean / test-other, FLEURS en_us,
Earnings-22 (accented, conversational), plus synthetic dictation clips made
with the Windows speech synthesizer.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / ".bench"
CLIPS = BENCH / "clips"
RESULTS = BENCH / "results.json"
PER_SET = 20

V106_PROMPT = (
    "GitHub, Vercel, SuperFlow, PyInstaller, Whisper, API, VS Code, ChatGPT, Claude, OpenAI, Anthropic, "
    "Python, JavaScript, TypeScript, React, Next.js, vibe coding, pull request, commit, deploy, repo, "
    "Ctrl, Alt, Space, hotkey, transcribe, dictation."
)

MODELS = {
    # exactly what v1.0.6 ships: tiny.en, greedy, no VAD, fixed vocabulary prompt
    "tiny.en as shipped in v1.0.6": ("whisper", "tiny.en", {"beam_size": 1, "vad_filter": False, "initial_prompt": V106_PROMPT}),
    "tiny.en, beam 5 + VAD": ("whisper", "tiny.en", {}),
    "small.en int8": ("whisper", "small.en", {}),
    "distil-large-v3.5 int8": ("whisper", "distil-large-v3.5", {}),
    "large-v3-turbo int8": ("whisper", "large-v3-turbo", {}),
    "parakeet-tdt-0.6b-v2 int8": ("onnx", "nemo-parakeet-tdt-0.6b-v2", {}),
    "parakeet-tdt-0.6b-v3 int8": ("onnx", "nemo-parakeet-tdt-0.6b-v3", {}),
}

# Sentences in the style people actually dictate: email, chat, code talk.
DICTATION = [
    "Hey Sam, can you push the fix to the main branch before the standup tomorrow?",
    "I reviewed the pull request and left three comments about the API error handling.",
    "Let's move the meeting to Thursday at two thirty because I have a dentist appointment.",
    "The build failed on Windows because PyInstaller could not find the icon file.",
    "Please send me the invoice and the receipt for last month's hosting bill.",
    "We should cache the response in Redis and expire it after ten minutes.",
    "Thanks for the update. I'll take a look tonight and get back to you in the morning.",
    "Open the settings page, pick your microphone, and then hold the hotkey to start talking.",
    "The React component re-renders every time the parent state changes, which is slow.",
    "Can you write a short summary of the quarterly results for the team newsletter?",
    "I'm running a few minutes late, so start the call without me and I'll join soon.",
    "Deploy the website to Vercel and check that the download button still works on mobile.",
    "Rename the variable to user count and add a unit test for the empty list case.",
    "My flight lands at seven fifteen, so dinner at eight should be fine for me.",
    "Add a line to the readme explaining how to export transcripts as a PDF file.",
]


# ---------------------------------------------------------------- prepare ---
def _save(name: str, audio, sr: int, text: str, manifest: list) -> None:
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly

    audio = np.asarray(audio, dtype=np.float32)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr != 16000:
        from math import gcd

        g = gcd(sr, 16000)
        audio = resample_poly(audio, 16000 // g, sr // g).astype(np.float32)
    path = CLIPS / f"{name}.wav"
    sf.write(path, audio, 16000, subtype="PCM_16")
    manifest.append({"id": name, "set": name.rsplit("_", 1)[0], "text": text, "seconds": len(audio) / 16000})


def _parquet_rows(repo: str, filename: str, text_col: str, n: int, max_s: float = 20.0):
    import pyarrow.parquet as pq
    import soundfile as sf
    from huggingface_hub import hf_hub_download

    path = hf_hub_download(repo, filename, repo_type="dataset")
    table = pq.read_table(path)
    rows = []
    for row in table.to_pylist():
        audio = row["audio"]
        data, sr = sf.read(io.BytesIO(audio["bytes"]))
        if len(data) / sr > max_s or len(data) / sr < 2.0:
            continue
        rows.append((data, sr, row[text_col]))
        if len(rows) >= n:
            break
    return rows


def prepare() -> None:
    import soundfile as sf

    CLIPS.mkdir(parents=True, exist_ok=True)
    manifest: list = []
    sources = [
        ("librispeech-clean", "openslr/librispeech_asr", "clean/test/0000.parquet", "text"),
        ("librispeech-other", "openslr/librispeech_asr", "other/test/0000.parquet", "text"),
        ("fleurs", "google/fleurs", "parquet-data/en_us/test-00000-of-00001.parquet", "transcription"),
        ("earnings22", "distil-whisper/earnings22", "chunked/test-00000-of-00038-6f4f182bdbb6f186.parquet", "transcription"),
    ]
    for set_name, repo, filename, col in sources:
        try:
            rows = _parquet_rows(repo, filename, col, PER_SET)
        except Exception as exc:  # keep going with the sets we can get
            print(f"skip {set_name}: {exc}")
            continue
        for i, (data, sr, text) in enumerate(rows):
            _save(f"{set_name}_{i:02d}", data, sr, text, manifest)
        print(f"{set_name}: {len(rows)} clips")

    # Synthetic dictation with the Windows speech synthesizer (System.Speech).
    tmp = BENCH / "tts"
    tmp.mkdir(exist_ok=True)
    for i, sentence in enumerate(DICTATION):
        out = tmp / f"{i:02d}.wav"
        safe = sentence.replace("'", "''")
        ps = (
            "Add-Type -AssemblyName System.Speech;"
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            f"$s.SetOutputToWaveFile('{out}');"
            f"$s.Speak('{safe}');$s.Dispose()"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
        data, sr = sf.read(out)
        _save(f"dictation-tts_{i:02d}", data, sr, sentence, manifest)
    print(f"dictation-tts: {len(DICTATION)} clips")

    (BENCH / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"total {len(manifest)} clips, {sum(m['seconds'] for m in manifest):.0f}s of audio")


# -------------------------------------------------------------------- run ---
def _worker(label: str, device: str) -> None:
    """Runs inside a subprocess: load one model, transcribe every clip."""
    import numpy as np
    import psutil
    import soundfile as sf

    kind, name, opts = MODELS[label]
    manifest = json.loads((BENCH / "manifest.json").read_text(encoding="utf-8"))
    proc = psutil.Process()

    if device == "cuda":
        # CUDA libraries installed with pip (nvidia-cublas-cu12, nvidia-cudnn-cu12)
        import site

        for sp in site.getsitepackages():
            for dll_dir in Path(sp, "nvidia").glob("*/bin"):
                os.add_dll_directory(str(dll_dir))
                os.environ["PATH"] = str(dll_dir) + os.pathsep + os.environ["PATH"]

    t0 = time.perf_counter()
    if kind == "whisper":
        from faster_whisper import WhisperModel

        if device == "cuda":
            model = WhisperModel(name, device="cuda", compute_type="int8_float16")
        else:
            model = WhisperModel(name, device="cpu", compute_type="int8")

        def transcribe(audio):
            kw = {"beam_size": 5, "vad_filter": True, **opts}
            segs, _ = model.transcribe(
                audio, language="en", condition_on_previous_text=False, without_timestamps=True, **kw,
            )
            return " ".join(s.text.strip() for s in segs).strip()
    else:
        import onnx_asr

        providers = ["DmlExecutionProvider", "CPUExecutionProvider"] if device == "dml" else ["CPUExecutionProvider"]
        model = onnx_asr.load_model(name, quantization="int8", providers=providers)

        def transcribe(audio):
            return model.recognize(audio, sample_rate=16000).strip()

    # Warm up so the first clip doesn't pay one-time costs.
    transcribe(np.zeros(16000, dtype=np.float32))
    load_s = time.perf_counter() - t0

    out = []
    for item in manifest:
        audio, _ = sf.read(CLIPS / f"{item['id']}.wav", dtype="float32")
        t = time.perf_counter()
        hyp = transcribe(audio)
        out.append({"id": item["id"], "hyp": hyp, "latency": time.perf_counter() - t})
    peak = getattr(proc.memory_info(), "peak_wset", proc.memory_info().rss)
    print(json.dumps({"load_s": load_s, "peak_ram_mb": peak / 1e6, "items": out}))


def run(only: list[str], device: str) -> None:
    results = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
    for label in MODELS:
        if only and not any(o.lower() in label.lower() for o in only):
            continue
        key = f"{label} [{device}]"
        print(f"running {key} ...", flush=True)
        proc = subprocess.run(
            [sys.executable, __file__, "_worker", label, device],
            capture_output=True, text=True, encoding="utf-8",
        )
        if proc.returncode != 0:
            print(proc.stderr[-2000:])
            results[key] = {"error": proc.stderr[-500:]}
        else:
            results[key] = json.loads(proc.stdout.strip().splitlines()[-1])
        RESULTS.write_text(json.dumps(results, indent=1), encoding="utf-8")


# ----------------------------------------------------------------- report ---
def report() -> None:
    import jiwer
    from whisper_normalizer.english import EnglishTextNormalizer

    norm = EnglishTextNormalizer()
    manifest = {m["id"]: m for m in json.loads((BENCH / "manifest.json").read_text(encoding="utf-8"))}
    results = json.loads(RESULTS.read_text(encoding="utf-8"))
    sets = sorted({m["set"] for m in manifest.values()})

    head = "| Model | " + " | ".join(sets) + " | **All** | Avg latency / clip | Real-time factor | Load | Peak RAM |"
    print(head)
    print("|" + "---|" * (len(sets) + 6))
    for key, res in results.items():
        if "error" in res:
            print(f"| {key} | error |")
            continue
        refs_by_set: dict[str, tuple[list, list]] = {s: ([], []) for s in sets}
        all_r, all_h = [], []
        for item in res["items"]:
            m = manifest[item["id"]]
            r, h = norm(m["text"]), norm(item["hyp"])
            if not r.strip():
                continue
            refs_by_set[m["set"]][0].append(r)
            refs_by_set[m["set"]][1].append(h)
            all_r.append(r)
            all_h.append(h)
        cells = []
        for s in sets:
            r, h = refs_by_set[s]
            cells.append(f"{jiwer.wer(r, h) * 100:.1f}" if r else "-")
        total_audio = sum(manifest[i["id"]]["seconds"] for i in res["items"])
        total_lat = sum(i["latency"] for i in res["items"])
        avg = total_lat / len(res["items"])
        print(
            f"| {key} | " + " | ".join(cells)
            + f" | **{jiwer.wer(all_r, all_h) * 100:.1f}** | {avg:.2f}s | {total_audio / total_lat:.0f}x"
            + f" | {res['load_s']:.1f}s | {res['peak_ram_mb']:.0f} MB |"
        )


if __name__ == "__main__":
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "report"
    if cmd == "prepare":
        prepare()
    elif cmd == "run":
        args = sys.argv[2:]
        device = "cpu"
        if "--device" in args:
            i = args.index("--device")
            device = args[i + 1]
            args = args[:i] + args[i + 2:]
        run(args, device)
    elif cmd == "_worker":
        _worker(sys.argv[2], sys.argv[3])
    else:
        report()

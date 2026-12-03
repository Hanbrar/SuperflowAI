# Speech model benchmark

Run on 3 December 2026 on the development laptop:
- Intel Core i7-9750H (6 cores), 16 GB RAM, NVIDIA GTX 1650 (4 GB).
- Windows 11.

Reproduce it with `tools/benchmark_models.py` (`prepare`, `run`, `report`).

## Test set

95 English clips, 659 seconds of audio in total, the same clips for every model:

| Set | Clips | What it is | License |
|---|---|---|---|
| librispeech-clean | 20 | Read audiobooks, clean | CC BY 4.0 |
| librispeech-other | 20 | Read audiobooks, harder speakers | CC BY 4.0 |
| fleurs | 20 | Read sentences, many accents (FLEURS en_us) | CC BY 4.0 |
| earnings22 | 20 | Company earnings calls: accented, conversational, jargon | CC BY-SA 4.0 |
| dictation-tts | 15 | Dictation-style sentences (email, chat, code talk) spoken by the Windows speech synthesizer. **Synthetic** | written for this test |

The metric is word error rate (WER, lower is better), computed after Whisper's English text normaliser so punctuation and casing don't count. Latency is the wall-clock time per clip. Peak RAM is the process's peak working set.

## Results (CPU unless noted)

| Model | dictation-tts | earnings22 | fleurs | librispeech-clean | librispeech-other | **All** | Avg latency / clip | Peak RAM | Download |
|---|---|---|---|---|---|---|---|---|---|
| **tiny.en as shipped in v1.0.6** (greedy, no VAD, fixed prompt) | 1.4 | 19.2 | 11.6 | 5.1 | 8.6 | **9.6** | 0.58 s | 250 MB | 75 MB |
| tiny.en, beam 5 + VAD | 3.6 | 16.2 | 8.6 | 4.6 | 7.9 | **8.3** | 0.51 s | 289 MB | 75 MB |
| Whisper small.en int8 | 4.1 | 15.9 | 5.0 | 3.1 | 5.1 | **6.4** | 3.34 s | 758 MB | 484 MB |
| Distil-Whisper large-v3.5 int8 | 3.6 | 13.4 | 4.8 | 2.2 | 1.5 | **4.9** | 11.70 s | 1,894 MB | 1.5 GB |
| Whisper large-v3-turbo int8 | 4.5 | 13.4 | 4.5 | 2.4 | 1.8 | **5.1** | 11.74 s | 2,008 MB | 1.6 GB |
| Whisper large-v3-turbo int8, **GPU (CUDA)** | 4.1 | 13.1 | 4.1 | 2.4 | 2.3 | **4.9** | 2.32 s | 2,092 MB | 1.6 GB |
| NVIDIA Parakeet TDT 0.6B v3 int8 | 3.6 | 13.4 | 4.5 | 2.4 | 2.3 | **5.1** | 0.60 s | 1,092 MB | 670 MB |
| **NVIDIA Parakeet TDT 0.6B v2 int8** | 3.6 | 13.1 | 2.9 | 0.7 | 1.3 | **4.0** | **0.57 s** | 1,076 MB | 662 MB |
| NVIDIA Parakeet TDT 0.6B v2 int8, GPU (DirectML) | 3.6 | 13.1 | 2.7 | 0.7 | 1.3 | **3.9** | 0.90 s | 878 MB | 662 MB |

## Whole app, before and after

This is the model plus the clean-up SuperFlow applies before pasting: filler removal, clock times written as "2:30", and the default dictionary.

| Pipeline | dictation-tts | earnings22 | fleurs | librispeech-clean | librispeech-other | **All** |
|---|---|---|---|---|---|---|
| v1.0.6 (tiny.en, as shipped) | 1.4 | 19.2 | 11.6 | 5.1 | 8.6 | **9.6** |
| v1.1.0 (Parakeet v2 + clean-up + default dictionary) | 3.2 | 13.1 | 2.9 | 0.7 | 1.3 | **3.9** |

**Overall, v1.1.0 makes 59% fewer word errors than v1.0.6, at the same speed (about half a second per clip on this CPU).**

## Choice: Parakeet TDT 0.6B v2 (int8 ONNX)

- **Most accurate** of everything tested, on every real-speech set.
- **As fast as the old tiny model on CPU** (0.57 s per clip). The Whisper models that come close on accuracy (turbo, distil) take about 12 s per clip on this CPU.
- **CPU is the default.** On this GTX 1650, DirectML was slower than the CPU (0.90 s), and turbo on CUDA was still 2.3 s. Shipping GPU support would add about 1 GB of CUDA libraries for no gain on this class of hardware.
- **Size:** a 662 MB download, about 1.1 GB of RAM while running.
- **License:** CC BY 4.0 (model) and MIT (onnx-asr, ONNX Runtime). See `THIRD_PARTY_NOTICES.md`.
- **English only.** v3 adds 24 European languages but none of Hindi or Punjabi, and it's less accurate on English. Whisper large-v3-turbo is the candidate if Hindi or Punjabi come back into scope.
- **One model, no "light" option.** Whisper small.en was considered as a lighter fallback, but on this CPU it is 6× slower (3.3 s per clip) and less accurate (6.4% WER), for a download only 180 MB smaller. Shipping it would also add about 60 MB to the EXE (CTranslate2 and PyAV).

## Honest caveats

- **The synthetic dictation set favours v1.0.6.** v1.0.6 passed a hard-coded prompt containing words like PyInstaller, Vercel and React, and these sentences use those words. The default dictionary in v1.1.0 restores most of that vocabulary. Anything else can be added in the Dictionary screen.
- **Small sample.** 20 clips per set. The differences between Parakeet v2 and the large Whisper models are small enough that a different sample could reorder them. The gap to tiny.en is not.
- **Load times above include first-time downloads** for the Whisper models, so they aren't comparable. Parakeet loads from disk in about 12â€“16 s, and the app does this in the background at start.
- **No real human dictation clips yet.** Recording your own voice is the next best test.

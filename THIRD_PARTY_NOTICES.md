# Third-party notices

SuperFlow itself is MIT licensed (see `LICENSE`). It ships with, or downloads, the following.

## Speech models (downloaded on first launch, not bundled)

- **NVIDIA Parakeet TDT 0.6B v2**, ONNX int8 export by the onnx-asr project
  (`istupakov/parakeet-tdt-0.6b-v2-onnx`). Licensed under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Original model:
  <https://huggingface.co/nvidia/parakeet-tdt-0.6b-v2>. Converted to ONNX and quantized to int8; no other changes.
- **OpenAI Whisper small.en**, CTranslate2 conversion (`Systran/faster-whisper-small.en`). MIT license.

## Libraries in the Windows app

| Library | License |
|---|---|
| Qt for Python (PySide6) and Qt 6 | LGPL v3. Qt is dynamically linked; you can replace the Qt libraries extracted by the EXE. Source: <https://code.qt.io> |
| ONNX Runtime | MIT |
| onnx-asr | MIT |
| faster-whisper, CTranslate2 | MIT |
| huggingface_hub | Apache 2.0 |
| NumPy, SciPy | BSD 3-Clause |
| sounddevice, PortAudio | MIT |
| keyboard | MIT |

## Fonts

- **Pixelify Sans**: Copyright 2021 The Pixelify Sans Project Authors. SIL Open Font License 1.1.
- **Instrument Sans**: Copyright 2022 The Instrument Sans Project Authors. SIL Open Font License 1.1.

The licence texts are in `app/assets/fonts/` and `website/assets/fonts/`.

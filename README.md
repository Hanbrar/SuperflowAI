# SuperFlow

<p align="center">
  <img src="website/assets/fox.png" alt="SuperFlow fox" width="180">
</p>

<p align="center">
  Hold <kbd>Ctrl</kbd> <kbd>Win</kbd>, talk, let go. SuperFlow types what you said into whatever app you're in.<br>
  Free, open source, and it runs on your own Windows PC.
</p>

<p align="center">
  <a href="https://github.com/Hanbrar/SuperflowAI/releases/latest/download/SuperFlow.exe"><b>Download for Windows</b></a>
</p>

## What it does

- **Global shortcut.** Hold Ctrl+Win to talk and let go to finish, or switch to toggle mode. Esc cancels. Change the shortcut in Settings (press the keys you want).
- **Pastes at your cursor.** Afterwards your clipboard is put back the way it was.
- **Runs locally.** The speech model (NVIDIA Parakeet TDT 0.6B v2, 662 MB) downloads once on first launch, then everything works offline. English only for now.
- **Every transcript is saved** on your PC. You can search it, copy from it and delete entries.
- **Export** to PDF, text, Markdown or JSON: today, the last 7 days, everything, a search, or a hand-picked selection.
- **Dictionary.** Teach it names and terms ("get hub" → "GitHub").
- **Microphone picker** with a live level meter, a recording overlay (large, mini or off), filler-word removal and a tray icon.
- **Update check.** The app opens the download page when a newer release is tagged.

## Where your data lives

| What | Where |
|---|---|
| Transcripts and dictionary | `%APPDATA%\SuperFlow\history.sqlite3` |
| Settings | `%APPDATA%\SuperFlow\settings.json` |
| Speech model | `%LOCALAPPDATA%\SuperFlow\models\` |
| Log (for bug reports) | `%APPDATA%\SuperFlow\superflow.log` |

Nothing is sent anywhere. The only network calls are the one-time model download from Hugging Face and the update check against GitHub Releases.

## Accuracy

`tools/benchmark_models.py` compares local models on the same English clips. The results are in [docs/model-benchmark.md](docs/model-benchmark.md).

## Troubleshooting

- **The shortcut opens another app.** If another app uses the same keys, it can take focus and the text gets pasted there. For example, the Claude desktop app's Quick Entry uses Ctrl+Alt+Space, which is why SuperFlow 1.2 moved to Ctrl+Win. Pick a different shortcut in Settings, or change the other app's.
- **Nothing happens when you hold the keys.** Check that SuperFlow is in the tray and not paused. Some apps running as administrator only accept input from apps that are also run as administrator.
- **Something else.** `%APPDATA%\SuperFlow\superflow.log` shows what happened. Include it when you open an issue.

## Run from source (Windows)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python app\main.py
python -m pytest
```

## Build the EXE

```powershell
.\build_windows.ps1
```

This produces `dist\SuperFlow.exe`. Pushing a `v*` tag builds it in GitHub Actions and attaches it to the release. The version lives in `app/superflow/config.py` (`APP_VERSION`).

## Project layout

```
app/main.py              entry point
app/superflow/           storage, audio, transcriber, hotkeys, paste, export, updates
app/superflow/ui/        PySide6 interface (1-bit black and white)
app/assets/              logo and fonts
website/                 static site (Vercel root: website)
tools/                   model benchmark, screenshots, end-to-end test, brand assets
tests/                   pytest
app_mac/                 older macOS version (Tkinter), not yet redesigned
```

## Stack

Python, PySide6, ONNX Runtime with onnx-asr (Parakeet), sounddevice and keyboard. Third-party licences are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Made by Hanryck Brar. MIT licence.

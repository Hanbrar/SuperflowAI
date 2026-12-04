"""Ties together hotkey -> recorder -> model -> clean-up -> paste -> storage.

All public signals are delivered on the Qt main thread.
"""

from __future__ import annotations

import logging
import threading
import time

import numpy as np
from PySide6.QtCore import QObject, Signal, Slot

from . import audio, transcriber
from . import shortcut
from .config import FORCED_HOTKEY, SAMPLE_RATE
from .hotkeys import HotkeyListener
from .paste import Paster
from .storage import Entry, Settings, Store
from .textclean import clean_text

log = logging.getLogger("superflow.controller")

# States shown in the UI
LOADING = "loading"  # model loading from disk
DOWNLOADING = "downloading"  # first-run model download
NO_MODEL = "no-model"  # download needed / failed
READY = "ready"
RECORDING = "recording"
TRANSCRIBING = "transcribing"


class Controller(QObject):
    state_changed = Signal(str, str)  # state, message
    notice = Signal(str, str)  # kind ("ok" | "error" | "info"), message  -> overlay + status
    download_progress = Signal(int, int)  # bytes done, total
    entry_added = Signal(object)  # Entry
    entries_changed = Signal()
    shortcut_changed = Signal()

    # internal: hotkey thread -> main thread
    _hk_start = Signal()
    _hk_stop = Signal()
    _hk_cancel = Signal()
    _model_ready = Signal(str)  # error message or ""
    _download_done = Signal(str)  # error message or ""
    _transcribed = Signal(str, str, float, int)  # text, error, audio_s, latency_ms

    def __init__(self, store: Store, settings: Settings) -> None:
        super().__init__()
        self.store = store
        self.settings = settings
        self.recorder = audio.Recorder()
        self.paster = Paster(self)
        self.paster.finished.connect(self._on_pasted)
        self.state = LOADING
        self.message = ""
        self.transcriber: transcriber.Transcriber | None = None
        self.mic: audio.Microphone | None = audio.find_microphone(settings.microphone)
        self.hotkeys = HotkeyListener(
            on_start=self._hk_start.emit,
            on_stop=self._hk_stop.emit,
            on_cancel=self._hk_cancel.emit,
            mode=lambda: self.settings.activation,
            keys=self.hotkey,
        )
        self._hk_start.connect(self.start_recording)
        self._hk_stop.connect(self.stop_recording)
        self._hk_cancel.connect(self.cancel_recording)
        self._model_ready.connect(self._on_model_ready)
        self._download_done.connect(self._on_download_done)
        self._transcribed.connect(self._on_transcribed)
        self.notice.connect(lambda kind, msg: log.info("notice %s: %s", kind, msg))

    # -- lifecycle --------------------------------------------------------------
    def start(self) -> None:
        try:
            self.hotkeys.start()
            log.info("hotkey listener started for %s", shortcut.label(self.hotkey()))
        except Exception as exc:
            log.exception("hotkey listener failed")
            self.notice.emit("error", f"Couldn't register {self.hotkey_label()} ({exc}). "
                             "Try running SuperFlow as administrator.")
        self.prepare_model()

    def shutdown(self) -> None:
        self.hotkeys.stop()
        if self.recorder.active:
            self.recorder.cancel()

    def _set_state(self, state: str, message: str = "") -> None:
        if state != self.state:
            log.info("state %s -> %s %s", self.state, state, message)
        self.state, self.message = state, message
        self.hotkeys.recording = state == RECORDING
        self.state_changed.emit(state, message)

    # -- model ------------------------------------------------------------------
    @property
    def spec(self) -> transcriber.ModelSpec:
        return transcriber.MODELS.get(self.settings.model) or transcriber.MODELS[transcriber.DEFAULT_MODEL]

    def prepare_model(self) -> None:
        spec = self.spec
        if self.transcriber is not None and self.transcriber.spec.id == spec.id and self.transcriber.loaded:
            self._set_state(READY)
            return
        if not transcriber.is_downloaded(spec):
            self.download_model()
            return
        self._set_state(LOADING, "Loading the speech model")

        def work() -> None:
            try:
                t = transcriber.Transcriber(spec)
                t.load()
                self.transcriber = t
                self._model_ready.emit("")
            except Exception as exc:
                self._model_ready.emit(str(exc) or exc.__class__.__name__)

        threading.Thread(target=work, daemon=True).start()

    def download_model(self) -> None:
        spec = self.spec
        self._set_state(DOWNLOADING, f"Downloading the speech model ({spec.size_mb} MB). This happens once.")

        def work() -> None:
            try:
                transcriber.download(spec, lambda d, t: self.download_progress.emit(d, t))
                self._download_done.emit("")
            except Exception as exc:
                self._download_done.emit(str(exc) or exc.__class__.__name__)

        threading.Thread(target=work, daemon=True).start()

    @Slot(str)
    def _on_download_done(self, error: str) -> None:
        if error:
            self._set_state(NO_MODEL, "The speech model didn't download. Check your connection, then try again.")
            return
        self.prepare_model()

    @Slot(str)
    def _on_model_ready(self, error: str) -> None:
        if error:
            self._set_state(NO_MODEL, f"The speech model couldn't load ({error}). Download it again from Settings.")
            return
        self._set_state(READY)

    # -- shortcut ---------------------------------------------------------------
    def hotkey(self) -> tuple[str, ...]:
        if FORCED_HOTKEY:
            return shortcut.parse(FORCED_HOTKEY)
        keys = shortcut.parse(self.settings.hotkey)
        return keys if not shortcut.validate(keys) else shortcut.DEFAULT

    def hotkey_label(self) -> str:
        return shortcut.label(self.hotkey())

    def set_hotkey(self, keys) -> str:
        """Save a new shortcut. Returns an error message, or "" when saved."""
        keys = shortcut.parse(keys)
        error = shortcut.validate(keys)
        if error:
            return error
        self.settings.hotkey = list(keys)
        self.settings.save()
        log.info("shortcut changed to %s", shortcut.label(keys))
        self.shortcut_changed.emit()
        return ""

    # -- microphone -------------------------------------------------------------
    def set_microphone(self, name: str) -> None:
        self.settings.microphone = name
        self.settings.save()
        self.mic = audio.find_microphone(name)

    # -- recording --------------------------------------------------------------
    @Slot()
    def start_recording(self) -> None:
        if self.state == RECORDING:
            return
        if self.state == TRANSCRIBING:
            self.notice.emit("info", "Still writing the last one.")
            return
        if self.state in (LOADING, DOWNLOADING):
            self.notice.emit("info", "The speech model is still getting ready.")
            return
        if self.state == NO_MODEL:
            self.notice.emit("error", "No speech model yet. Open SuperFlow to download it.")
            return
        self.mic = audio.find_microphone(self.settings.microphone)
        try:
            self.recorder.start(self.mic)
        except Exception as exc:
            msg = "No microphone found. Plug one in, then pick it in Settings." if self.mic is None else (
                f"Couldn't open {self.mic.name}: {exc}")
            self.notice.emit("error", msg)
            return
        self._set_state(RECORDING)

    @Slot()
    def stop_recording(self) -> None:
        if self.state != RECORDING:
            return
        raw = self.recorder.stop()
        audio_s = raw.size / SAMPLE_RATE
        if audio_s < 0.3:
            self._set_state(READY)
            self.notice.emit("info", "Too short. Hold the keys while you talk.")
            return
        clip = audio.trim_silence(raw)
        if clip.size < SAMPLE_RATE * 0.2 or audio.peak_level(clip) < 0.003:
            self._set_state(READY)
            self.notice.emit("error", "Didn't hear anything. Check the microphone in Settings.")
            return
        self._set_state(TRANSCRIBING)
        t = self.transcriber

        def work(samples: np.ndarray) -> None:
            start = time.perf_counter()
            try:
                if t is None:
                    raise RuntimeError("model not loaded")
                text = t.transcribe(samples)
                err = ""
            except Exception as exc:
                text, err = "", str(exc) or exc.__class__.__name__
            self._transcribed.emit(text, err, audio_s, int((time.perf_counter() - start) * 1000))

        threading.Thread(target=work, args=(clip,), daemon=True).start()

    @Slot()
    def cancel_recording(self) -> None:
        if self.state != RECORDING:
            return
        self.recorder.cancel()
        self._set_state(READY)
        self.notice.emit("info", "Canceled")

    @Slot(str, str, float, int)
    def _on_transcribed(self, raw: str, error: str, audio_s: float, latency_ms: int) -> None:
        self._set_state(READY)
        if error:
            log.error("transcription failed: %s", error)
            self.notice.emit("error", f"Couldn't transcribe that ({error}).")
            return
        text = clean_text(raw, remove_fillers=self.settings.remove_fillers,
                          dictionary=[(h, w) for _, h, w in self.store.dictionary()])
        if not text:
            self.notice.emit("error", "Didn't catch any words. Try speaking a little closer to the mic.")
            return
        log.info("transcribed %.1fs of audio in %d ms (%d words)", audio_s, latency_ms, len(text.split()))
        entry: Entry = self.store.add_entry(
            text, raw_text=raw, audio_seconds=round(audio_s, 2), latency_ms=latency_ms, model=self.spec.id
        )
        self.entry_added.emit(entry)
        # A trailing space after full sentences lets back-to-back dictations flow together.
        to_paste = text + " " if len(text.split()) > 1 else text
        self.paster.paste(to_paste, self.settings.restore_clipboard)

    @Slot(bool, str)
    def _on_pasted(self, ok: bool, message: str) -> None:
        log.info("paste %s: %s", "ok" if ok else "failed", message)
        self.notice.emit("ok" if ok else "error", message)

    # -- entries ----------------------------------------------------------------
    def delete_entry(self, entry_id: int) -> None:
        self.store.delete_entry(entry_id)
        self.entries_changed.emit()

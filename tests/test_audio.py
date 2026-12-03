import numpy as np

from superflow.audio import resample, trim_silence


def test_resample_48k_to_16k_keeps_tone_and_length():
    sr = 48000
    t = np.arange(sr) / sr
    tone = np.sin(2 * np.pi * 440 * t).astype(np.float32)
    out = resample(tone, sr)
    assert out.dtype == np.float32 and abs(out.size - 16000) <= 1
    spectrum = np.abs(np.fft.rfft(out))
    assert abs(np.argmax(spectrum) - 440) <= 1


def test_resample_filters_aliasing():
    # a 10 kHz tone cannot exist at 16 kHz; it must be filtered out, not folded to 6 kHz
    sr = 48000
    t = np.arange(sr) / sr
    out = resample(np.sin(2 * np.pi * 10000 * t).astype(np.float32), sr)
    assert np.sqrt(np.mean(out**2)) < 0.05


def test_trim_silence_keeps_speech_with_padding():
    sr = 16000
    rng = np.random.default_rng(0)
    audio = np.concatenate([np.zeros(sr), rng.normal(0, 0.2, sr).astype(np.float32), np.zeros(sr)])
    trimmed = trim_silence(audio)
    assert sr <= trimmed.size <= sr + int(0.6 * sr)


def test_trim_silence_all_silent():
    assert trim_silence(np.zeros(16000, dtype=np.float32)).size == 0


def test_split_long_keeps_all_samples_and_cuts_in_silence():
    from superflow.transcriber import split_long

    sr = 16000
    rng = np.random.default_rng(1)
    speech = rng.normal(0, 0.2, 95 * sr).astype(np.float32)
    speech[31 * sr : 31 * sr + 4000] = 0  # a pause near the 30 s mark
    chunks = split_long(speech)
    assert sum(c.size for c in chunks) == speech.size
    assert len(chunks) == 3
    assert 31 * sr <= chunks[0].size <= 31 * sr + 4000
    assert split_long(speech[: 20 * sr])[0].size == 20 * sr

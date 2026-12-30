import numpy as np
import soundfile as sf

from app.config import SAMPLE_RATE


def load_audio(path: str) -> np.ndarray:
    """Reads a recording's audio, which Scribe always writes as mono at SAMPLE_RATE.
    Stands in for whisperx.load_audio, which needs the ffmpeg command."""
    audio, rate = sf.read(path, dtype="float32")
    if rate != SAMPLE_RATE or audio.ndim != 1:
        raise ValueError(f"Expected mono audio at {SAMPLE_RATE} Hz: {path}")
    return audio

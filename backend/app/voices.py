"""Tells voices apart while a recording is still running (ADR 0013)."""

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from app.config import SAMPLE_RATE

# Also part of the speaker pipeline that runs after a recording. Not gated, so it
# needs no Hugging Face token.
EMBEDDING_MODEL = "pyannote/wespeaker-voxceleb-resnet34-LM"

# Cosine similarity to a known voice below which speech counts as a new voice.
# Tuned on the AMI meetings listed in ADR 0013.
_SAME_VOICE_SIMILARITY = 0.3
# Shorter speech gives an unreliable voiceprint, so it only ever goes to the
# closest known voice.
_MIN_SPEECH_SECONDS = 1.0
# A new voice gets its label once it has spoken this long. One odd-sounding
# sentence would otherwise show up as an extra speaker.
_LABEL_AFTER_SECONDS = 5.0
_MIN_EMBED_SAMPLES = SAMPLE_RATE // 2

Embed = Callable[[np.ndarray], np.ndarray]


def load_embedder() -> Embed:
    import torch
    from pyannote.audio import Model

    # Stays on the CPU: a sentence takes a fraction of a second there, and the
    # GPU is busy transcribing.
    model = Model.from_pretrained(EMBEDDING_MODEL)
    if model is None:
        raise RuntimeError(f"Could not load {EMBEDDING_MODEL}")
    model.eval()

    def embed(audio: np.ndarray) -> np.ndarray:
        with torch.inference_mode():
            samples = torch.from_numpy(audio.astype(np.float32))
            return model(samples[None, None])[0].numpy()

    return embed


def cut_speech(audio: np.ndarray, start: float, end: float) -> np.ndarray:
    """The samples between two times, widened if too short for the model."""
    last = min(len(audio), round(end * SAMPLE_RATE))
    first = min(round(start * SAMPLE_RATE), last - _MIN_EMBED_SAMPLES)
    first = max(0, first)
    return audio[first : max(last, first + _MIN_EMBED_SAMPLES)]


@dataclass
class Voice:
    # Sum of the voice's unit voiceprints, weighted by how long each one lasted.
    total: np.ndarray
    seconds: float
    label: str | None = None


class VoiceTracker:
    """Groups speech by voice as it arrives. A voice's label can appear after its
    first sentences, but never changes once given."""

    def __init__(self) -> None:
        self._voices: list[Voice] = []
        self._labels_given = 0

    def assign(self, embedding: np.ndarray, seconds: float) -> Voice | None:
        norm = float(np.linalg.norm(embedding))
        if not np.isfinite(norm) or norm == 0:
            return None
        unit = embedding / norm
        similarity = [
            float(v.total @ unit / np.linalg.norm(v.total)) for v in self._voices
        ]
        closest = int(np.argmax(similarity)) if similarity else None

        if seconds < _MIN_SPEECH_SECONDS:
            return None if closest is None else self._voices[closest]
        if closest is None or similarity[closest] < _SAME_VOICE_SIMILARITY:
            voice = Voice(total=unit * seconds, seconds=seconds)
            self._voices.append(voice)
        else:
            voice = self._voices[closest]
            voice.total = voice.total + unit * seconds
            voice.seconds += seconds
        # The first voice can't be a stray copy of another one.
        if voice.label is None and (
            voice is self._voices[0] or voice.seconds >= _LABEL_AFTER_SECONDS
        ):
            self._labels_given += 1
            voice.label = f"Speaker {self._labels_given}"
        return voice

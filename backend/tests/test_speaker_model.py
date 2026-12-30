import hashlib
import re
from pathlib import Path

import huggingface_hub.constants
import numpy as np

from app import transcription, voices
from app.config import SAMPLE_RATE, SPEAKER_MODEL_DIR


def test_files_match_the_ones_pyannote_published():
    readme = (SPEAKER_MODEL_DIR / "README.md").read_text()
    published = dict(re.findall(r"`(\S+)` \| `([0-9a-f]{64})`", readme))
    assert len(published) == 4
    for name, digest in published.items():
        content = Path(SPEAKER_MODEL_DIR / name).read_bytes()
        assert hashlib.sha256(content).hexdigest() == digest, name


def test_speakers_are_labelled_without_a_token_or_network(monkeypatch):
    monkeypatch.delenv("HF_TOKEN", raising=False)
    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_OFFLINE", True)
    monkeypatch.setattr(transcription, "AUX_DEVICE", "cpu")
    noise = np.random.default_rng(0).normal(0, 0.01, 3 * SAMPLE_RATE)
    segment = {"start": 0.0, "end": 3.0, "text": "hello"}
    result = transcription._assign_speakers(
        noise.astype(np.float32), {"segments": [segment]}
    )
    assert result["segments"][0]["text"] == "hello"


def test_live_labels_use_the_bundled_model_without_a_network(monkeypatch):
    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_OFFLINE", True)
    embed = voices.load_embedder()
    noise = np.random.default_rng(0).normal(0, 0.01, SAMPLE_RATE)
    assert embed(noise).shape == (256,)

import hashlib
import json
import re
from pathlib import Path

import numpy as np

from app import voices
from app.config import SAMPLE_RATE, SPEAKER_MODEL_DIR


def test_the_file_is_the_one_described():
    readme = (SPEAKER_MODEL_DIR / "README.md").read_text()
    listed = dict(re.findall(r"\| `(\S+)` \| `([0-9a-f]{64})`", readme))
    assert list(listed) == ["voiceprint.onnx"]
    content = (SPEAKER_MODEL_DIR / "voiceprint.onnx").read_bytes()
    assert hashlib.sha256(content).hexdigest() == listed["voiceprint.onnx"]


def test_voiceprints_match_the_ones_pytorch_made():
    """So that voices saved by earlier versions are still recognized. The reference
    is what pyannote.audio gave for this sound."""
    time = np.arange(2 * SAMPLE_RATE) / SAMPLE_RATE
    sound = 0.1 * np.sin(2 * np.pi * (150 + 40 * time) * time)
    sound += np.random.default_rng(0).normal(0, 0.02, len(time))
    reference = np.array(
        json.loads((Path(__file__).parent / "voiceprint_reference.json").read_text())
    )

    voiceprint = voices.load_embedder()(sound.astype(np.float32))

    np.testing.assert_allclose(voiceprint, reference, atol=1e-3)

import numpy as np
import pytest
import soundfile as sf

from app.audio import load_audio
from app.config import SAMPLE_RATE


def test_reads_a_recording_without_changing_its_samples(tmp_path):
    path = str(tmp_path / "a.wav")
    samples = np.array([0, 1, -1, 32767, -32768], dtype=np.int16)
    sf.write(path, samples, SAMPLE_RATE, subtype="PCM_16")

    audio = load_audio(path)

    assert audio.dtype == np.float32
    assert np.array_equal(audio, samples.astype(np.float32) / 32768)


@pytest.mark.parametrize(("rate", "shape"), [(48_000, (100,)), (SAMPLE_RATE, (100, 2))])
def test_refuses_audio_it_would_misread(tmp_path, rate, shape):
    path = str(tmp_path / "a.wav")
    sf.write(path, np.zeros(shape), rate)
    with pytest.raises(ValueError, match="mono"):
        load_audio(path)

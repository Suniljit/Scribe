"""The features the voice model hears: Kaldi's log mel filterbank, as
`torchaudio.compliance.kaldi.fbank` computes it, without needing PyTorch."""

import numpy as np

from app.config import SAMPLE_RATE

_FRAME = SAMPLE_RATE // 40  # 25 ms
_SHIFT = SAMPLE_RATE // 100  # 10 ms
_FFT = 512
_MELS = 80
_LOW_HZ = 20.0
_PREEMPHASIS = np.float32(0.97)


def _mel(hz):
    return 1127.0 * np.log1p(hz / 700.0)


def _mel_filters() -> np.ndarray:
    """Triangles evenly spaced in mels, over the bins of the power spectrum."""
    low, high = _mel(_LOW_HZ), _mel(SAMPLE_RATE / 2)
    step = (high - low) / (_MELS + 1)
    left = low + step * np.arange(_MELS)[:, None]
    bins = _mel(SAMPLE_RATE / _FFT * np.arange(_FFT // 2 + 1))[None]
    rising = (bins - left) / step
    falling = (left + 2 * step - bins) / step
    return np.maximum(0, np.minimum(rising, falling)).astype(np.float32)


_FILTERS = _mel_filters()
_WINDOW = np.hamming(_FRAME).astype(np.float32)


def fbank(audio: np.ndarray) -> np.ndarray:
    """(frames, mels) for mono audio at SAMPLE_RATE, with each band's mean taken
    off. The audio must be at least one frame (25 ms) long."""
    samples = audio.astype(np.float32) * (1 << 15)
    frames = np.lib.stride_tricks.sliding_window_view(samples, _FRAME)[::_SHIFT]
    frames = frames - frames.mean(axis=1, keepdims=True)
    before = np.concatenate([frames[:, :1], frames[:, :-1]], axis=1)
    frames = (frames - _PREEMPHASIS * before) * _WINDOW
    power = (np.abs(np.fft.rfft(frames, _FFT)) ** 2).astype(np.float32)
    bands = np.log(np.maximum(power @ _FILTERS.T, np.finfo(np.float32).eps))
    return bands - bands.mean(axis=0)

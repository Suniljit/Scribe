"""Tells speakers apart with NVIDIA's Nemotron 3 Diarization, on the Mac's GPU (ADR 0016).

Adapted from mlx-audio (https://github.com/Blaizzy/mlx-audio, MIT licence, copyright
2024 Prince Canuma; full text in nemotron-license.txt), whose dependencies clashed with
those of a package Scribe used then. Its network follows NVIDIA NeMo (Apache-2.0). Only the most accurate
setting is kept: 27 s of audio at a time. What the model remembers of each voice (the
"cache") carries the speakers from one window to the next.
"""

import math
from pathlib import Path
from typing import cast

import mlx.core as mx
import numpy as np
from mlx import nn

from app.config import NEMOTRON_MAX_SPEAKERS as MAX_SPEAKERS
from app.config import NEMOTRON_REPO, NEMOTRON_REVISION, SAMPLE_RATE

# Parts of the file that aren't needed to label speakers.
_UNUSED = (
    "preprocessor.",
    "sortformer_modules.hidden_to_spks.",
    "sortformer_modules.activity_head.",
)

_WIDTH = 512
_HEAD_WIDTH = 192
_LAYERS = 31
_HEADS = 8

# Audio features: one frame every 10 ms.
_HOP = SAMPLE_RATE // 100
_FFT = 512
_WINDOW = 400
_MELS = 128
_PREEMPHASIS = 0.97

# The model works in steps of 8 frames (80 ms). Everything below is in steps, and the
# values are the ones NVIDIA recommends for whole recordings.
_STEP = 8
_CHUNK = 340
_LOOKAHEAD = 40
_RECENT = 40
_CACHE = 264
_CACHE_UPDATE = 300
_SILENT_PER_SPEAKER = 1
_CACHE_PER_SPEAKER = _CACHE // MAX_SPEAKERS - _SILENT_PER_SPEAKER


class _Stack(nn.Module):
    def __init__(self):
        super().__init__()
        self.proj = nn.Linear(_MELS * _STEP, _WIDTH, bias=False)

    def __call__(self, features: mx.array) -> mx.array:
        return self.proj(features.reshape(1, -1, _MELS * _STEP))


class _Attention(nn.Module):
    def __init__(self):
        super().__init__()
        self.w_qkv = nn.Linear(_WIDTH, 3 * _WIDTH, bias=False)
        self.out_proj = nn.Linear(_WIDTH, _WIDTH)
        self.rope = nn.RoPE(_WIDTH // _HEADS)

    def __call__(self, x: mx.array, mask: mx.array) -> mx.array:
        qkv = self.w_qkv(x).reshape(1, -1, 3, _HEADS, _WIDTH // _HEADS)
        q, k, v = (qkv[:, :, i].transpose(0, 2, 1, 3) for i in range(3))
        x = mx.fast.scaled_dot_product_attention(
            self.rope(q),
            self.rope(k),
            v,
            scale=(_WIDTH // _HEADS) ** -0.5,
            mask=mask,
        )
        return self.out_proj(x.transpose(0, 2, 1, 3).reshape(1, -1, _WIDTH))


class _FeedForward(nn.Module):
    def __init__(self):
        super().__init__()
        self.linear1 = nn.Linear(_WIDTH, 4 * _WIDTH)
        self.linear2 = nn.Linear(4 * _WIDTH, _WIDTH)

    def __call__(self, x: mx.array) -> mx.array:
        return self.linear2(nn.gelu(self.linear1(x)))


class _Block(nn.Module):
    def __init__(self):
        super().__init__()
        self.norm1 = nn.LayerNorm(_WIDTH)
        self.attn = _Attention()
        self.norm2 = nn.LayerNorm(_WIDTH)
        self.ffn = _FeedForward()

    def __call__(self, x: mx.array, mask: mx.array) -> mx.array:
        x = x + self.attn(self.norm1(x), mask)
        return x + self.ffn(self.norm2(x))


class _Encoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.pre_encode = _Stack()
        self.embed_norm = nn.LayerNorm(_WIDTH)
        self.layers = [_Block() for _ in range(_LAYERS)]
        self.final_norm = nn.LayerNorm(_WIDTH)

    def __call__(self, x: mx.array, mask: mx.array) -> mx.array:
        x = self.embed_norm(x)
        for layer in self.layers:
            x = layer(x, mask)
        return self.final_norm(x)


class _SpeakerHead(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder_proj = nn.Linear(_WIDTH, _HEAD_WIDTH)
        self.subpixel_upsample = nn.Conv1d(
            _HEAD_WIDTH, _HEAD_WIDTH * _STEP, kernel_size=3, padding=1
        )
        self.first_hidden_to_hidden = nn.Linear(_HEAD_WIDTH, _HEAD_WIDTH)
        self.single_hidden_to_spks = nn.Linear(_HEAD_WIDTH, MAX_SPEAKERS)
        self.learnable_sil_emb = mx.zeros((_WIDTH,))

    def __call__(self, x: mx.array) -> mx.array:
        x = self.subpixel_upsample(self.encoder_proj(x)).reshape(1, -1, _HEAD_WIDTH)
        x = nn.relu(self.first_hidden_to_hidden(nn.relu(x)))
        return mx.sigmoid(self.single_hidden_to_spks(x))


class _Model(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = _Encoder()
        self.sortformer_modules = _SpeakerHead()

    def __call__(self, steps: mx.array, valid: int) -> mx.array:
        """How likely each speaker is talking, per 10 ms, over (1, steps, width)."""
        mask = (mx.arange(steps.shape[1]) < valid)[None, None, None]
        return self.sortformer_modules(self.encoder(steps, mask))[0]


class Diarizer:
    def __init__(self, file: Path):
        weights = cast(dict[str, mx.array], mx.load(str(file)))
        self._mel_filters = np.array(weights["preprocessor.fb"].astype(mx.float32))[0]
        self._model = _Model()
        self._model.load_weights(
            [(k, v) for k, v in weights.items() if not k.startswith(_UNUSED)]
        )
        mx.eval(self._model.parameters())
        head = self._model.sortformer_modules
        self._silence = _to_numpy(head.learnable_sil_emb)
        self._dtype = head.learnable_sil_emb.dtype

    def __call__(self, audio: np.ndarray) -> list[tuple[float, float, int]]:
        """(start, end, speaker) for mono audio at SAMPLE_RATE. Speakers are numbered
        in the order they first talk, and can overlap."""
        return _segments(self._activity(audio) > 0.5)

    def _activity(self, audio: np.ndarray) -> np.ndarray:
        frames = len(audio) // _HOP
        # Rounded up as in NVIDIA's version, which pads the last window.
        padded = math.ceil((frames + 1) / 16) * 16
        cache = np.zeros((0, _WIDTH), np.float32)
        cache_activity = np.zeros((0, MAX_SPEAKERS), np.float32)
        recent = np.zeros((0, _WIDTH), np.float32)
        compressed = False
        found = []
        for start in range(0, frames, _CHUNK * _STEP):
            size = min((_CHUNK + _LOOKAHEAD) * _STEP, padded - start)
            new = min(_CHUNK * _STEP, frames - start)
            features = mx.array(self._features(audio, start, size, frames))
            chunk = _to_numpy(
                self._model.encoder.pre_encode(features.astype(self._dtype))
            )[0]
            before = len(cache) + len(recent)
            activity = self._run(
                np.concatenate([cache, recent, chunk]),
                before + math.ceil(min(size, frames - start) / _STEP),
            )
            found.append(activity[before * _STEP : before * _STEP + new])

            steps = activity.reshape(-1, _STEP, MAX_SPEAKERS).mean(axis=1)
            new_steps = math.ceil(new / _STEP)
            recent = np.concatenate([recent, chunk[:new_steps]])
            recent_activity = steps[len(cache) : before + new_steps]
            if len(recent) <= _RECENT:
                continue
            moved = min(len(recent), max(_CACHE_UPDATE, len(recent) - _RECENT))
            if not compressed:
                cache_activity = steps[: len(cache)]
            cache = np.concatenate([cache, recent[:moved]])
            cache_activity = np.concatenate([cache_activity, recent_activity[:moved]])
            recent = recent[moved:]
            if len(cache) > _CACHE:
                cache, cache_activity = _compress(cache, cache_activity, self._silence)
                compressed = True
        return np.concatenate(found) if found else np.zeros((0, MAX_SPEAKERS))

    def _run(self, steps: np.ndarray, valid: int) -> np.ndarray:
        activity = _to_numpy(
            self._model(mx.array(steps).astype(self._dtype)[None], valid)
        )
        activity[valid * _STEP :] = 0
        return activity

    def _features(
        self, audio: np.ndarray, start: int, size: int, frames: int
    ) -> np.ndarray:
        """Log-mel features of `size` frames. Those past the last one are zero."""
        first = start * _HOP - _FFT // 2
        # One more sample in front, because preemphasis subtracts the previous one.
        wanted = np.arange(first - 1, first + (size - 1) * _HOP + _FFT)
        inside = (wanted >= 0) & (wanted < len(audio))
        samples = np.zeros(len(wanted), np.float32)
        samples[inside] = audio[wanted[inside]]
        samples = np.where(inside[1:], samples[1:] - _PREEMPHASIS * samples[:-1], 0)
        windows = np.lib.stride_tricks.sliding_window_view(samples, _FFT)[::_HOP]
        side = (_FFT - _WINDOW) // 2
        shape = np.pad(np.hanning(_WINDOW), side)
        power = np.abs(np.fft.rfft(windows * shape)) ** 2
        features = np.log(power @ self._mel_filters.T + 2**-24)
        features[max(0, frames - start) :] = 0
        return features.astype(np.float32)


def load() -> Diarizer:
    from huggingface_hub import hf_hub_download

    file = hf_hub_download(
        NEMOTRON_REPO, "model.safetensors", revision=NEMOTRON_REVISION
    )
    return Diarizer(Path(file))


def _to_numpy(x: mx.array) -> np.ndarray:
    return np.array(x.astype(mx.float32))


def _compress(
    steps: np.ndarray, activity: np.ndarray, silence: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Cuts the cache to size, keeping the clearest moments of each speaker. They are
    grouped by speaker, each group ending in silence."""
    likely = np.log(np.maximum(activity, 0.25))
    unlikely = np.log(np.maximum(1 - activity, 0.25))
    # High when this speaker, and nobody else, is talking.
    scores = likely - unlikely + unlikely.sum(axis=1, keepdims=True) - math.log(0.5)
    talking = activity > 0.5
    scores[~talking] = -np.inf
    # Moments shared with others only count for speakers with few clear ones.
    enough = (scores > 0).sum(axis=0) >= _CACHE_PER_SPEAKER // 2
    scores[(scores <= 0) & enough] = -np.inf
    scores[_CACHE:] += 0.05  # what was just heard

    # Raise each speaker's best moments, so that nobody is crowded out.
    for share, boost in ((0.75, 2 * math.log(2)), (1.5, math.log(2))):
        best = np.argsort(-scores, axis=0, kind="stable")[
            : int(_CACHE_PER_SPEAKER * share)
        ]
        np.put_along_axis(
            scores, best, np.take_along_axis(scores, best, axis=0) + boost, axis=0
        )

    scores = np.concatenate(
        [scores, np.full((_SILENT_PER_SPEAKER, MAX_SPEAKERS), np.inf)]
    )
    by_speaker = scores.T.ravel()
    kept = np.argsort(-by_speaker, kind="stable")[:_CACHE]
    kept = np.sort(kept[by_speaker[kept] > -np.inf]) % len(scores)

    new_steps = np.tile(silence, (_CACHE, 1))
    new_activity = np.zeros((_CACHE, MAX_SPEAKERS), np.float32)
    heard = np.flatnonzero(kept < len(steps))
    new_steps[heard] = steps[kept[heard]]
    new_activity[heard] = activity[kept[heard]]
    return new_steps, new_activity


def _segments(talking: np.ndarray) -> list[tuple[float, float, int]]:
    segments = []
    for speaker in range(talking.shape[1]):
        edges = np.diff(talking[:, speaker].astype(np.int8), prepend=0, append=0)
        segments += [
            (float(start) / 100, float(end) / 100, speaker)
            for start, end in zip(
                np.flatnonzero(edges == 1), np.flatnonzero(edges == -1), strict=True
            )
        ]
    return sorted(segments)

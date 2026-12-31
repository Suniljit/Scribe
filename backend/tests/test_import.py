import os
from datetime import UTC, datetime, timedelta

import av
import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from app import audio_files, library, media_import, storage, transcription
from app.main import app
from app.models import TranscriptionStatus, TranscriptJob
from app.routers import imports

OCTETS = {"Content-Type": "application/octet-stream"}


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    for module in (storage, media_import, imports):
        monkeypatch.setattr(module, "RECORDINGS_DIR", tmp_path)
    monkeypatch.setattr(transcription, "TRANSCRIPTS_DIR", tmp_path)
    monkeypatch.setattr(library, "DATA_DIR", tmp_path)
    return tmp_path


@pytest.fixture
def transcribed(monkeypatch) -> list[tuple]:
    calls: list[tuple] = []
    monkeypatch.setattr(
        imports, "start_transcription", lambda *args: calls.append(args)
    )
    return calls


def _picture(out) -> av.VideoStream:
    stream = out.add_stream("mpeg4", rate=5)
    assert isinstance(stream, av.VideoStream)
    stream.width, stream.height = 64, 64
    return stream


def _media(
    path, container: str, codec: str, rate=44100, video=False, metadata=None
) -> bytes:
    """Two seconds of a stereo tone, with a picture if `video`."""
    with av.open(str(path), "w", format=container) as out:
        out.metadata.update(metadata or {})
        picture = _picture(out) if video else None
        audio = out.add_stream(codec, rate=rate, layout="stereo")
        assert isinstance(audio, av.AudioStream)
        if picture:
            for _ in range(10):
                frame = av.VideoFrame(64, 64, "yuv420p")
                out.mux(picture.encode(frame))
            out.mux(picture.encode(None))
        tone = np.sin(2 * np.pi * 440 * np.arange(rate * 2) / rate)
        samples = (tone * 20000).astype(np.int16).repeat(2).reshape(1, -1)
        frame = av.AudioFrame.from_ndarray(samples, format="s16", layout="stereo")
        frame.sample_rate = rate
        out.mux(audio.encode(frame))
        out.mux(audio.encode(None))
    return path.read_bytes()


def _send(content: bytes, filename: str, headers=OCTETS, **params):
    return TestClient(app).post(
        "/api/recordings/import",
        params={"filename": filename, **params},
        content=content,
        headers=headers,
    )


@pytest.mark.parametrize(
    ("filename", "container", "codec", "rate", "video"),
    [
        ("call.mp4", "mp4", "aac", 44100, True),
        ("call.mov", "mov", "aac", 48000, True),
        ("call.mkv", "matroska", "libopus", 48000, False),
        ("call.webm", "webm", "libopus", 48000, False),
        ("call.m4a", "ipod", "aac", 44100, False),
        ("call.mp3", "mp3", "libmp3lame", 44100, False),
        ("call.wav", "wav", "pcm_s16le", 8000, False),
    ],
)
def test_makes_a_meeting_from_audio_or_video(
    data, transcribed, filename, container, codec, rate, video
):
    content = _media(data / filename, container, codec, rate, video)
    (data / filename).unlink()

    response = _send(content, filename)

    assert response.status_code == 200, response.text
    meta = response.json()
    assert (meta["name"], meta["status"]) == ("call", "stopped")
    assert meta["duration_seconds"] == pytest.approx(2, abs=0.15)
    audio, saved_rate = sf.read(meta["audio_path"])
    assert (saved_rate, audio.ndim) == (16000, 1)
    assert np.abs(audio).max() > 0.3
    assert transcribed == [(meta["id"], meta["audio_path"])]
    assert sorted(p.name for p in data.iterdir()) == sorted(
        [f"{meta['id']}.flac", f"{meta['id']}.meta.json"]
    )


@pytest.mark.parametrize("content", [b"not a recording", b""])
def test_refuses_a_file_it_cannot_read(data, transcribed, content):
    response = _send(content, "notes.txt")

    assert response.status_code == 400
    assert list(data.iterdir()) == []
    assert transcribed == []


def test_refuses_a_video_without_sound(data, transcribed):
    path = data / "silent.mp4"
    with av.open(str(path), "w") as out:
        picture = _picture(out)
        out.mux(picture.encode(av.VideoFrame(64, 64, "yuv420p")))
        out.mux(picture.encode(None))
    content = path.read_bytes()
    path.unlink()

    response = _send(content, "silent.mp4")

    assert response.json()["detail"] == "This file has no sound."
    assert list(data.iterdir()) == []


def test_refuses_what_another_website_could_send(data):
    response = _send(b"x", "a.mp3", headers={"Content-Type": "text/plain"})

    assert response.status_code == 415
    assert list(data.iterdir()) == []


def test_dates_the_meeting_from_the_file(data, transcribed):
    modified = datetime(2026, 3, 4, 5, 6, tzinfo=UTC)
    plain = _media(data / "a.wav", "wav", "pcm_s16le")
    tagged = _media(
        data / "b.mp4",
        "mp4",
        "aac",
        metadata={"creation_time": "2025-01-02T03:04:05.000000Z"},
    )

    from_disk = _send(plain, "a.wav", modified_ms=modified.timestamp() * 1000).json()
    from_tag = _send(tagged, "b.mp4", modified_ms=modified.timestamp() * 1000).json()
    future = datetime.now(UTC) + timedelta(days=3)
    unbelievable = _send(plain, "a.wav", modified_ms=future.timestamp() * 1000).json()

    assert datetime.fromisoformat(from_disk["created_at"]) == modified
    assert from_tag["created_at"].startswith("2025-01-02T03:04:05")
    assert datetime.fromisoformat(unbelievable["created_at"]) <= datetime.now(UTC)


def test_old_recording_keeps_its_audio_after_import(data, transcribed, monkeypatch):
    library.update_preferences({audio_files.RETENTION_PREFERENCE: 7})
    monkeypatch.setattr(
        transcription,
        "get_job",
        lambda i: TranscriptJob(recording_id=i, status=TranscriptionStatus.DONE),
    )
    monkeypatch.setattr(transcription, "get_result", lambda i: object())
    content = _media(data / "a.wav", "wav", "pcm_s16le")
    meta = _send(content, "a.wav", modified_ms=0.9e12).json()

    assert audio_files.delete_expired() == []
    later = datetime.now(UTC) + timedelta(days=8)
    assert audio_files.delete_expired(later) == [meta["id"]]


def test_removes_what_a_crash_left(data):
    for name in ("x.import.tmp", "x.import.flac.tmp", "y.flac"):
        (data / name).touch()

    media_import.delete_leftovers()

    assert os.listdir(data) == ["y.flac"]

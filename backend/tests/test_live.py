import importlib

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import recorder as recorder_module
from app import storage, transcription
from app.live import LiveTranscriber, TrackSplitter
from app.main import app
from app.models import TranscriptSegment

RATE = 48_000


def _tone(seconds: float, level: float = 0.2) -> np.ndarray:
    t = np.arange(round(seconds * RATE)) / RATE
    return (level * np.sin(2 * np.pi * 440 * t)).astype(np.float32)


def _silence(seconds: float) -> np.ndarray:
    return np.zeros(round(seconds * RATE), dtype=np.float32)


def _split(audio: np.ndarray) -> list[tuple[float, float]]:
    splitter = TrackSplitter(RATE)
    clips = []
    for i in range(0, len(audio), 4096):
        clips += splitter.push(audio[i : i + 4096])
    clips += splitter.flush()
    return [(start, len(clip) / RATE) for start, clip in clips]


def test_splits_at_pause_and_keeps_track_time():
    clips = _split(np.concatenate([_tone(4), _silence(10), _tone(4)]))
    assert len(clips) == 2
    assert clips[0] == (0.0, pytest.approx(4.6, abs=0.1))
    # Starts just ahead of the second tone, not where the silence began.
    assert clips[1][0] == pytest.approx(13.7, abs=0.1)


def test_silence_is_never_transcribed():
    assert _split(_silence(30)) == []


def test_unbroken_speech_is_cut_at_its_quietest_moment():
    audio = np.concatenate([_tone(12), _tone(0.1, level=0.1), _tone(8)])
    clips = _split(audio)
    assert clips[0][1] == pytest.approx(12.05, abs=0.1)
    assert sum(length for _, length in clips) == pytest.approx(20.1)


def test_clip_after_a_forced_cut_is_not_short():
    # The cut lands at 14 s, 2 s before a pause that would otherwise end the
    # next clip after about 3 s.
    speech = [_tone(14), _tone(0.05, level=0.1), _tone(2)]
    clips = _split(np.concatenate([*speech, _silence(2), _tone(8)]))
    assert clips[1][0] == pytest.approx(14.05, abs=0.1)
    assert clips[1][1] >= 8


def test_room_noise_does_not_hide_a_pause():
    clips = _split(np.concatenate([_tone(4), _tone(1, level=0.01), _tone(4)]))
    assert len(clips) == 2


@pytest.fixture(scope="module")
def whisperx_imported():
    """The app imports whisperx on first use, which can take longer than these
    tests wait for a job, especially on a fresh install."""
    importlib.import_module("whisperx.diarize")


@pytest.fixture
def client(tmp_path, monkeypatch, whisperx_imported):
    monkeypatch.setattr(recorder_module, "RECORDINGS_DIR", tmp_path)
    monkeypatch.setattr(storage, "RECORDINGS_DIR", tmp_path)
    monkeypatch.setattr(transcription, "TRANSCRIPTS_DIR", tmp_path)
    monkeypatch.setattr(transcription, "_load_live_model", lambda: None)
    monkeypatch.setattr(
        transcription,
        "_transcribe_clip",
        lambda audio: [{"start": 0.0, "end": 1.0, "text": " hello "}],
    )
    monkeypatch.setattr(transcription, "get_token", lambda: None)
    return TestClient(app)


def _record(client, audio: np.ndarray, live: bool = True) -> str:
    rec = client.post(
        "/api/recordings/start",
        json={"capture_source": "browser-push", "live_transcription": live},
    ).json()
    with client.websocket_connect(
        f"/api/recordings/{rec['id']}/stream?track=mic"
    ) as ws:
        for i in range(0, len(audio), 4096):
            ws.send_bytes(audio[i : i + 4096].tobytes())
    return rec["id"]


def _wait(predicate):
    import time

    for _ in range(200):
        if (value := predicate()) is not None:
            return value
        time.sleep(0.05)
    raise AssertionError("timed out")


def _finished_job(client, rec_id):
    def poll():
        job = client.get(f"/api/recordings/{rec_id}/transcript/status").json()
        return None if job["status"] in ("queued", "running") else job

    return _wait(poll)


def test_text_is_available_while_recording_and_saved_on_stop(client):
    rec_id = _record(client, np.concatenate([_tone(4), _silence(1)]))

    def live_segments():
        body = client.get(f"/api/recordings/{rec_id}/live-transcript").json()
        return body["segments"] or None

    assert _wait(live_segments)[0]["text"] == "hello"

    client.post(f"/api/recordings/{rec_id}/stop")
    job = _finished_job(client, rec_id)
    # No Hugging Face token: the text is kept and the missing speakers are explained.
    assert job["status"] == "done"
    assert "Hugging Face token" in job["error"]
    saved = client.get(f"/api/recordings/{rec_id}/transcript").json()
    assert [s["text"] for s in saved["segments"]] == ["hello"]


def test_speakers_are_identified_on_stop(client, monkeypatch):
    def assign(audio, result):
        for seg in result["segments"]:
            seg["speaker"] = "SPEAKER_00"
        return result

    monkeypatch.setattr(transcription, "_assign_speakers", assign)
    rec_id = _record(client, _tone(2))
    client.post(f"/api/recordings/{rec_id}/stop")
    assert _finished_job(client, rec_id)["error"] is None
    saved = client.get(f"/api/recordings/{rec_id}/transcript").json()
    assert saved["segments"][0]["speaker"] == "Speaker 1"


def test_silent_recording_ends_without_a_transcript(client):
    rec_id = _record(client, _silence(2))
    client.post(f"/api/recordings/{rec_id}/stop")
    assert _finished_job(client, rec_id)["status"] == "not_started"


def test_live_failure_falls_back_to_the_whole_recording(client, monkeypatch):
    def broken(audio):
        raise RuntimeError("boom")

    monkeypatch.setattr(transcription, "_transcribe_clip", broken)
    monkeypatch.setattr(
        transcription,
        "_run_single_track_pipeline",
        lambda *a, **k: ([TranscriptSegment(start=0, end=1, text="full")], "en"),
    )
    rec_id = _record(client, _tone(2))
    client.post(f"/api/recordings/{rec_id}/stop")
    assert _finished_job(client, rec_id)["status"] == "done"
    saved = client.get(f"/api/recordings/{rec_id}/transcript").json()
    assert saved["segments"][0]["text"] == "full"


def test_setting_off_records_without_transcribing(client):
    rec_id = _record(client, _tone(2), live=False)
    assert client.get(f"/api/recordings/{rec_id}/live-transcript").status_code == 404
    client.post(f"/api/recordings/{rec_id}/stop")
    assert _finished_job(client, rec_id)["status"] == "not_started"


@pytest.mark.parametrize(
    ("offset_ms", "expected"), [(2000, [1.0, 3.0]), (-2000, [1.0, 3.0])]
)
def test_track_offset_shifts_the_later_track(offset_ms, expected):
    mic = [TranscriptSegment(start=1, end=2, text="something from the mic")]
    speaker = [TranscriptSegment(start=1, end=2, text="unrelated: 12345")]
    merged = transcription.merge_live_segments(mic, speaker, offset_ms)
    assert [s.start for s in merged] == expected
    assert merged[1].text == (speaker if offset_ms > 0 else mic)[0].text


def test_failed_model_load_reports_error():
    def load():
        raise RuntimeError("no model")

    live = LiveTranscriber(lambda audio: [], load)
    live.start()
    live.finish()
    assert live.snapshot([]).status == "failed"
    assert live.snapshot([]).error == "no model"

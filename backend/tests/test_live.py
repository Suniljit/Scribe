import importlib

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import recorder as recorder_module
from app import storage, transcription
from app.live import LiveTranscriber, TrackSplitter
from app.main import app
from app.models import TranscriptSegment
from app.voices import VoiceTracker, cut_speech, keep_live_labels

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


def _no_speaker_model(audio, result):
    raise RuntimeError("no speaker model")


def _no_embedder():
    raise RuntimeError("no voice model")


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
    monkeypatch.setattr(transcription, "_assign_speakers", _no_speaker_model)
    monkeypatch.setattr(transcription, "load_embedder", _no_embedder)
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
    # Speaker labelling failed: the text is kept and the missing speakers are explained.
    assert job["status"] == "done"
    assert "no speaker model" in job["error"]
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

    live = LiveTranscriber(lambda audio: [], load, _no_embedder)
    live.start()
    live.finish()
    assert live.snapshot([]).status == "failed"
    assert live.snapshot([]).error == "no model"


def _voice(angle: float) -> np.ndarray:
    return np.array([np.cos(angle), np.sin(angle)], dtype=np.float32)


ANNA, BEN = _voice(0), _voice(np.pi / 2)


def _labels(tracker: VoiceTracker, speech) -> list[str | None]:
    voices = [tracker.assign(embedding, seconds) for embedding, seconds in speech]
    return [voice.label if voice else None for voice in voices]


def test_new_voice_is_labelled_once_it_has_spoken_enough():
    tracker = VoiceTracker()
    first, second = tracker.assign(ANNA, 2), tracker.assign(BEN, 3)
    assert first is not None and first.label == "Speaker 1"
    assert second is not None and second.label is None
    # The label also reaches what Ben said before he had one.
    assert tracker.assign(BEN, 3) is second
    assert second.label == "Speaker 2"


def test_similar_speech_keeps_its_speaker():
    speech = [(ANNA, 6), (BEN, 6), (_voice(0.4), 3), (_voice(1.3), 3)]
    assert _labels(VoiceTracker(), speech) == [
        "Speaker 1",
        "Speaker 2",
        "Speaker 1",
        "Speaker 2",
    ]


def test_brief_speech_never_becomes_a_new_voice():
    tracker = VoiceTracker()
    assert tracker.assign(ANNA, 0.5) is None
    voice = tracker.assign(ANNA, 2)
    assert tracker.assign(BEN, 0.5) is voice


def test_unusable_voiceprint_gets_no_voice():
    assert VoiceTracker().assign(np.array([np.nan, 0.0]), 3) is None


def test_cut_speech_is_never_too_short_for_the_model():
    audio = np.zeros(16_000, dtype=np.float32)
    assert len(cut_speech(audio, 0.95, 1.0)) == 8000
    assert len(cut_speech(audio, 0.0, 0.1)) == 8000
    assert len(cut_speech(audio, 0.2, 0.9)) == 11_200


def test_live_labels_are_kept_when_the_final_pass_cannot_run(client, monkeypatch):
    monkeypatch.setattr(transcription, "load_embedder", lambda: lambda audio: ANNA)
    rec_id = _record(client, np.concatenate([_tone(4), _silence(1)]))

    def live():
        body = client.get(f"/api/recordings/{rec_id}/live-transcript").json()
        return body if body["segments"] else None

    body = _wait(live)
    assert body["labels_speakers"] is True
    assert body["segments"][0]["speaker"] == "Speaker 1"

    client.post(f"/api/recordings/{rec_id}/stop")
    assert "may be less accurate" in _finished_job(client, rec_id)["error"]
    saved = client.get(f"/api/recordings/{rec_id}/transcript").json()
    assert saved["segments"][0]["speaker"] == "Speaker 1"


def test_failed_labelling_does_not_stop_the_text(client, monkeypatch):
    def broken(audio):
        raise RuntimeError("boom")

    monkeypatch.setattr(transcription, "load_embedder", lambda: broken)
    rec_id = _record(client, _tone(2))
    client.post(f"/api/recordings/{rec_id}/stop")
    assert _finished_job(client, rec_id)["status"] == "done"
    saved = client.get(f"/api/recordings/{rec_id}/transcript").json()
    assert [(s["text"], s["speaker"]) for s in saved["segments"]] == [("hello", None)]


def test_a_voice_heard_on_both_tracks_is_one_speaker():
    live = LiveTranscriber(
        lambda audio: [{"start": 0.0, "end": 1.5, "text": "hi"}],
        lambda: None,
        lambda: lambda audio: ANNA,
    )
    live.start()
    for track in ("mic", "speaker"):
        live.feed(track, _tone(2), RATE)
    tracks = live.finish()
    assert [tracks[t][0].speaker for t in ("mic", "speaker")] == ["Speaker 1"] * 2


def test_renamed_speaker_keeps_the_name_for_later_lines():
    tracker = VoiceTracker()
    anna = tracker.assign(ANNA, 6)
    assert tracker.rename("Speaker 1", "Anna")
    assert tracker.assign(ANNA, 3) is anna
    assert anna is not None and anna.label == "Anna"
    assert tracker.names == {"Anna"}
    assert not tracker.rename("Speaker 1", "Someone")


def test_a_typed_name_is_not_given_to_a_new_voice():
    tracker = VoiceTracker()
    tracker.assign(ANNA, 6)
    tracker.rename("Speaker 1", "Speaker 2")
    assert _labels(tracker, [(BEN, 6)]) == ["Speaker 3"]


def _lines(*speakers: str | None, seconds: float = 5) -> list[TranscriptSegment]:
    return [
        TranscriptSegment(
            start=i * seconds, end=(i + 1) * seconds, speaker=speaker, text="hi"
        )
        for i, speaker in enumerate(speakers)
    ]


def _kept(final, live, names=frozenset()) -> list[str | None]:
    return [seg.speaker for seg in keep_live_labels(final, live, set(names))]


def test_live_labels_survive_a_final_pass_that_renumbers():
    live = _lines("Speaker 1", "Anna", "Anna", "Speaker 1")
    final = _lines(
        "mic:SPEAKER_01", "mic:SPEAKER_00", "mic:SPEAKER_00", "mic:SPEAKER_01"
    )
    assert _kept(final, live, {"Anna"}) == ["Speaker 1", "Anna", "Anna", "Speaker 1"]


def test_final_pass_can_move_a_line_to_another_speaker():
    live = _lines("Anna", "Anna", "Anna", "Ben", "Ben")
    final = _lines("SPEAKER_00", "SPEAKER_00", "SPEAKER_01", "SPEAKER_01", "SPEAKER_01")
    assert _kept(final, live, {"Anna", "Ben"}) == ["Anna", "Anna", "Ben", "Ben", "Ben"]


def test_speaker_only_the_final_pass_found_keeps_its_own_label():
    live = _lines("Anna", "Anna", "Anna")
    final = _lines("SPEAKER_00", "SPEAKER_00", "SPEAKER_01")
    assert _kept(final, live, {"Anna"}) == ["Anna", "Anna", "SPEAKER_01"]


def test_a_voice_on_both_tracks_keeps_one_name():
    live = _lines("Anna", "Anna")
    final = _lines("mic:SPEAKER_00", "speaker:SPEAKER_00")
    assert _kept(final, live, {"Anna"}) == ["Anna", "Anna"]


def test_typed_name_is_not_lost_when_the_final_pass_merges_people():
    live = _lines("Anna", "Anna", "Ben", "Speaker 3")
    final = _lines("SPEAKER_00", "SPEAKER_00", "SPEAKER_00", "SPEAKER_00")
    assert _kept(final, live, {"Anna", "Ben"}) == ["Anna", "Anna", "Ben", "Anna"]


def test_rename_during_a_recording_reaches_the_saved_transcript(client, monkeypatch):
    def assign(audio, result):
        for seg in result["segments"]:
            seg["speaker"] = "SPEAKER_07"
        return result

    monkeypatch.setattr(transcription, "load_embedder", lambda: lambda audio: ANNA)
    monkeypatch.setattr(transcription, "_assign_speakers", assign)
    rec_id = _record(client, np.concatenate([_tone(4), _silence(1)]))
    url = f"/api/recordings/{rec_id}/live-transcript"
    _wait(lambda: client.get(url).json()["segments"] or None)

    rename = {"old_label": "Speaker 1", "new_name": "Anna"}
    renamed = client.patch(f"{url}/speakers", json=rename)
    assert renamed.json()["segments"][0]["speaker"] == "Anna"
    assert client.patch(f"{url}/speakers", json=rename).status_code == 404

    client.post(f"/api/recordings/{rec_id}/stop")
    assert _finished_job(client, rec_id)["error"] is None
    saved = client.get(f"/api/recordings/{rec_id}/transcript").json()
    assert saved["segments"][0]["speaker"] == "Anna"

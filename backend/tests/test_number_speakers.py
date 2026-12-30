from app import transcription
from app.models import TranscriptionStatus, TranscriptResult, TranscriptSegment


def _segments(*speakers: str | None) -> list[TranscriptSegment]:
    return [
        TranscriptSegment(start=float(i), end=i + 1.0, speaker=speaker, text="hi")
        for i, speaker in enumerate(speakers)
    ]


def _numbered(*speakers: str | None) -> list[str | None]:
    return [seg.speaker for seg in transcription._number_speakers(_segments(*speakers))]


def test_numbers_both_tracks_in_one_sequence_by_first_appearance():
    assert _numbered(
        "speaker:SPEAKER_01", "mic:SPEAKER_00", "speaker:SPEAKER_00", "speaker:SPEAKER_01"
    ) == ["Speaker 1", "Speaker 2", "Speaker 3", "Speaker 1"]


def test_numbers_single_track_labels():
    assert _numbered("SPEAKER_01", "SPEAKER_00") == ["Speaker 1", "Speaker 2"]


def test_keeps_user_names_and_unknown_speakers():
    assert _numbered("Alice", None, "mic:SPEAKER_00") == ["Alice", None, "Speaker 1"]


def test_does_not_reuse_a_number_the_user_typed():
    assert _numbered("mic:SPEAKER_00", "Speaker 1", "speaker:SPEAKER_00") == [
        "Speaker 2",
        "Speaker 1",
        "Speaker 3",
    ]


def test_get_result_numbers_previously_saved_transcripts(tmp_path, monkeypatch):
    monkeypatch.setattr(transcription, "TRANSCRIPTS_DIR", tmp_path)
    saved = TranscriptResult(
        recording_id="rec1", segments=_segments("mic:SPEAKER_00", "speaker:SPEAKER_00")
    )
    transcription._transcript_path("rec1").write_text(saved.model_dump_json())

    result = transcription.get_result("rec1")

    assert result is not None
    assert [seg.speaker for seg in result.segments] == ["Speaker 1", "Speaker 2"]


def test_pipeline_saves_numbered_speakers(tmp_path, monkeypatch):
    monkeypatch.setattr(transcription, "TRANSCRIPTS_DIR", tmp_path)
    monkeypatch.setattr(transcription, "_jobs", {})
    monkeypatch.setattr(
        transcription,
        "_run_dual_track_pipeline",
        lambda *args: (_segments("mic:SPEAKER_00", "speaker:SPEAKER_00"), "en"),
    )

    transcription._run_pipeline("rec1", "mix.wav", "mic.wav", "speaker.wav", None, "large-v3")

    assert transcription.get_job("rec1").status == TranscriptionStatus.DONE
    saved = transcription._transcript_path("rec1").read_text()
    assert "SPEAKER_" not in saved
    assert "Speaker 2" in saved

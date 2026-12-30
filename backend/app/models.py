from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class AudioDevice(BaseModel):
    index: int
    name: str
    max_input_channels: int
    max_output_channels: int
    default_samplerate: float
    is_likely_loopback: bool


class StartRecordingRequest(BaseModel):
    mic_device_index: int | None = None
    speaker_device_index: int | None = None
    capture_source: Literal["coreaudio", "browser-push"] = "coreaudio"
    name: str | None = None
    live_transcription: bool = False

    @model_validator(mode="after")
    def _require_mic_device_for_coreaudio(self) -> "StartRecordingRequest":
        if self.capture_source == "coreaudio" and self.mic_device_index is None:
            raise ValueError(
                "mic_device_index is required for capture_source='coreaudio'"
            )
        return self


class RenameRecordingRequest(BaseModel):
    name: str = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def _strip_and_validate(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("name must not be blank")
        return v


class ManualNote(BaseModel):
    text: str


class TrackOffsetRequest(BaseModel):
    offset_ms: float


class RecordingStatus(str, Enum):
    RECORDING = "recording"
    STOPPED = "stopped"


class RecordingMeta(BaseModel):
    id: str
    name: str
    created_at: str
    status: RecordingStatus
    duration_seconds: float | None = None
    mic_device_index: int | None = None
    speaker_device_index: int | None = None
    capture_source: Literal["coreaudio", "browser-push"] = "coreaudio"
    audio_path: str | None = None
    mic_audio_path: str | None = None
    speaker_audio_path: str | None = None
    drift_offsets: list[tuple[float, float]] | None = None
    bleed_detected: bool = False
    live_transcription: bool = False


class TranscriptionStatus(str, Enum):
    NOT_STARTED = "not_started"
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class TranscriptSegment(BaseModel):
    start: float
    end: float
    speaker: str | None = None
    text: str
    avg_logprob: float | None = None


class TranscribeRequest(BaseModel):
    # None means the backend's default (config.TRANSCRIPTION_MODEL).
    model: Literal["parakeet", "large-v3-turbo", "large-v3"] | None = None


class TranscriptJob(BaseModel):
    recording_id: str
    status: TranscriptionStatus
    progress: str = ""
    error: str | None = None


class LiveTranscript(BaseModel):
    """The transcript so far of a recording in progress."""

    status: Literal["loading", "listening", "failed"]
    error: str | None = None
    # Speakers are only identified once the recording stops.
    segments: list[TranscriptSegment]


class TranscriptResult(BaseModel):
    recording_id: str
    language: str | None = None
    segments: list[TranscriptSegment]


class SpeakerRenameRequest(BaseModel):
    old_label: str
    new_name: str


class SummaryStatus(str, Enum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    # Not run automatically, for the reason in `error`.
    SKIPPED = "skipped"


class SummaryJob(BaseModel):
    status: SummaryStatus
    error: str | None = None
    # Tells one attempt from the next, so the UI announces each only once.
    started_at: str = ""
    # Can be true for any status, when an earlier attempt worked.
    has_summary: bool = False


class SummaryTodo(BaseModel):
    task: str
    owner: str | None = None
    due: str | None = None


class SummarySection(BaseModel):
    title: str
    kind: Literal["text", "list", "todos"]
    always_show: bool = False
    text: str = ""
    items: list[str] = []
    todos: list[SummaryTodo] = []


class SummaryResult(BaseModel):
    template_id: str
    template_name: str
    provider: str
    model: str
    created_at: str
    # Of the transcript and the user's notes.
    source_fingerprint: str
    # Of the transcript alone, and who spoke each of its lines at the time. They
    # show which speakers were renamed since. Older summaries have neither.
    transcript_fingerprint: str | None = None
    source_speakers: list[str | None] = []
    # Share of the transcript's text that cleaning removed, 0 to 1.
    trimmed: float
    sections: list[SummarySection]
    # The transcript or the user's notes changed after this was written.
    outdated: bool = False


class SummarizeRequest(BaseModel):
    template_id: str


class TodoStatus(str, Enum):
    OPEN = "open"
    DONE = "done"
    DELETED = "deleted"
    # Was open, but a newer summary of the meeting no longer lists it.
    REPLACED = "replaced"


class Todo(BaseModel):
    id: str
    recording_id: str
    task: str
    owner: str | None = None
    due: str | None = None
    status: TodoStatus = TodoStatus.OPEN
    # When the status last changed. None for one that has always been open.
    changed_at: str | None = None
    # Its place among the to-dos of the meeting's current summary, or None when
    # that summary doesn't list it.
    position: int | None = None


class UpdateTodosRequest(BaseModel):
    ids: list[str] = Field(min_length=1)
    status: Literal[TodoStatus.OPEN, TodoStatus.DONE, TodoStatus.DELETED]

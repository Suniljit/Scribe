from datetime import date, datetime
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


class Mark(BaseModel):
    # Seconds from the start of the audio.
    at: float
    marks: list[float]


class TrackOffsetRequest(BaseModel):
    offset_ms: float


class RecordingStatus(str, Enum):
    RECORDING = "recording"
    # Cut off by a crash or quit, and being finished from the audio on disk.
    RECOVERING = "recovering"
    STOPPED = "stopped"


def default_name(created_at: str) -> str:
    # Stored in UTC; the backend runs on the user's computer, so this is their time.
    when = datetime.fromisoformat(created_at).astimezone()
    return f"Recording {when.day} {when:%b %Y, %H:%M}"


class RecordingMeta(BaseModel):
    id: str
    name: str
    # Who chose the name. A name the user typed is never replaced.
    named_by: Literal["default", "summary", "user"] | None = None
    created_at: str
    status: RecordingStatus
    duration_seconds: float | None = None
    mic_device_index: int | None = None
    speaker_device_index: int | None = None
    capture_source: Literal["coreaudio", "browser-push"] = "coreaudio"
    audio_path: str | None = None
    mic_audio_path: str | None = None
    speaker_audio_path: str | None = None
    speaker_start_offset_ms: float = 0.0
    drift_offsets: list[tuple[float, float]] | None = None
    # Ended without being stopped, so the end of the meeting may be missing.
    interrupted: bool = False
    bleed_detected: bool = False
    live_transcription: bool = False
    # When the recording in progress was paused, or `None` while it is running,
    # and the length of its earlier pauses. Only the recording timer needs them.
    paused_at: str | None = None
    paused_seconds: float = 0.0
    # Moments the user flagged, in seconds from the start of the audio.
    marks: list[float] = []
    # When the audio was deleted to save space. The rest of the meeting is kept.
    audio_deleted_at: str | None = None
    # When the start or end of the meeting was last cut off.
    trimmed_at: str | None = None
    # Restored from a backup that was made without the audio, so a backup with it
    # can still fill it in. `audio_deleted_at` is set too.
    audio_left_out: bool = False
    # Set for a meeting brought in from a backup.
    restored_at: str | None = None
    # Set for a meeting made from a file, whose `created_at` can be long before.
    imported_at: str | None = None
    # Set when a meeting ends or is imported, until the user closes its
    # "Finish up" strip. Meetings from before the strip existed never show it.
    needs_finish_up: bool = False

    @model_validator(mode="after")
    def _tell_default_names_apart(self) -> "RecordingMeta":
        """Recordings made before `named_by` existed have default names in UTC."""
        if self.named_by is None:
            created = datetime.fromisoformat(self.created_at)
            if self.name == created.strftime("Recording %Y-%m-%d %H:%M:%S"):
                self.name = default_name(self.created_at)
                self.named_by = "default"
            else:
                self.named_by = "user"
        return self


class RecordingListItem(RecordingMeta):
    # The opening text of the meeting's summary.
    overview: str | None = None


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


class TrimRequest(BaseModel):
    # The first and last transcript lines to keep.
    first_line: int = Field(ge=0)
    last_line: int = Field(ge=0)


class ConfirmTrimRequest(TrimRequest):
    # From the plan the user agreed to.
    version: str


class TranscriptJob(BaseModel):
    recording_id: str
    status: TranscriptionStatus
    progress: str = ""
    error: str | None = None


class LiveTranscript(BaseModel):
    """The transcript so far of a recording in progress."""

    status: Literal["loading", "listening", "failed"]
    error: str | None = None
    # False when segments have no speakers until the recording stops.
    labels_speakers: bool
    segments: list[TranscriptSegment]


class Recap(BaseModel):
    """What was just said in a meeting that is still being recorded."""

    # What is being talked about at the end of it.
    now: str
    points: list[str]
    # The stretch of the recording it covers, in seconds.
    start: float
    end: float


class TranscriptResult(BaseModel):
    recording_id: str
    language: str | None = None
    segments: list[TranscriptSegment]
    # The user corrected words or moved lines, which transcribing again undoes.
    edited: bool = False


class SpeakerRenameRequest(BaseModel):
    old_label: str
    new_name: str


class MovedLine(BaseModel):
    index: int
    # The line as the user saw it.
    expected: TranscriptSegment


class LinesMoveRequest(BaseModel):
    lines: list[MovedLine] = Field(min_length=1)
    speaker: str = Field(min_length=1)


class ReplaceWordsRequest(BaseModel):
    """A misheard word or phrase, and what was said."""

    find: str = Field(min_length=1)
    replace: str = Field(min_length=1)

    @field_validator("find", "replace")
    @classmethod
    def _trim(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must not be blank")
        return value


class LineEditRequest(BaseModel):
    """A correction to one line. What isn't given stays as it is."""

    # The line as the user saw it, so a transcript that changed meanwhile can't
    # have the correction land on another line.
    expected: TranscriptSegment
    text: str | None = None
    speaker: str | None = None

    @field_validator("text", "speaker")
    @classmethod
    def _not_blank(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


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
    # The user corrected the transcript after this was written.
    transcript_edited: bool = False
    # Share of the transcript's text that cleaning removed, 0 to 1.
    trimmed: float
    # The user changed some of it, which writing it again would undo.
    edited: bool = False
    # A name for the meeting, or "" if the model gave none that's usable.
    title: str = ""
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
    # The day `due` means, as YYYY-MM-DD, worked out from the meeting's date.
    due_date: str | None = None
    status: TodoStatus = TodoStatus.OPEN
    # When the status last changed. None for one that has always been open.
    changed_at: str | None = None
    # Its place among the to-dos of the meeting's current summary, or None when
    # that summary doesn't list it.
    position: int | None = None
    # The user added or reworded it, so a new summary leaving it out doesn't
    # take it off the list.
    by_user: bool = False
    # The user picked the owner, so a new summary doesn't change it.
    owner_chosen: bool = False
    # For a chosen "Speaker N": when their first line starts. Transcribing again
    # can give the number to someone else.
    owner_heard: float | None = None
    # The user set the due date, so a new summary doesn't change it.
    due_chosen: bool = False


class TodoDueRequest(BaseModel):
    # None for no due date.
    due: date | None = None


class TodoOwnerRequest(BaseModel):
    # None for nobody.
    owner: str | None = Field(default=None, max_length=200)


class PeopleSpeaker(BaseModel):
    label: str
    # Something they said, to tell who they are.
    line: str


class People(BaseModel):
    """Who can own a to-do of a meeting."""

    speakers: list[PeopleSpeaker]
    # Names used elsewhere in the meeting's project.
    names: list[str]


class EditSectionRequest(BaseModel):
    """One section of a summary as the user left it."""

    # The section as the user saw it, so a summary that changed meanwhile isn't
    # overwritten. None for a section the summary doesn't have yet.
    expected: SummarySection | None = None
    section: SummarySection
    # For each to-do of `section`, its place among those of `expected`, or None
    # for a new one.
    todo_origins: list[int | None] = []


class SourceLine(BaseModel):
    # Its place in the transcript.
    line: int
    start: float
    end: float
    speaker: str | None = None
    text: str


class UpdateTodosRequest(BaseModel):
    ids: list[str] = Field(min_length=1)
    status: Literal[TodoStatus.OPEN, TodoStatus.DONE, TodoStatus.DELETED]


class SavedVoice(BaseModel):
    """A person whose voice is remembered."""

    name: str
    meetings: int
    # When the latest of those meetings was recorded.
    last_heard_at: str

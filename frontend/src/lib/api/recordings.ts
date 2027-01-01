import { API_BASE, request } from "./http";

export interface AudioDevice {
  index: number;
  name: string;
  max_input_channels: number;
  max_output_channels: number;
  default_samplerate: number;
  is_likely_loopback: boolean;
}

/** "recovering": cut off by a crash or quit, and being restored at launch. */
export type RecordingStatus = "recording" | "recovering" | "stopped";
export type CaptureSource = "coreaudio" | "browser-push";

export interface RecordingMeta {
  id: string;
  name: string;
  created_at: string;
  status: RecordingStatus;
  duration_seconds: number | null;
  mic_device_index: number | null;
  speaker_device_index: number | null;
  capture_source: CaptureSource;
  audio_path: string | null;
  bleed_detected: boolean;
  /** Ended without being stopped, so the end may be missing. */
  interrupted: boolean;
  live_transcription: boolean;
  /** When the recording in progress was paused, or `null` while it is running. */
  paused_at: string | null;
  /** The length of its earlier pauses. */
  paused_seconds: number;
  /** Moments the user flagged, in seconds from the start of the audio. */
  marks: number[];
  /** When the audio was deleted to save space. The rest of the meeting is kept. */
  audio_deleted_at: string | null;
  /** When the start or end of the meeting was last cut off. */
  trimmed_at: string | null;
  /** Restored from a backup that didn't include the audio. */
  audio_left_out: boolean;
  /** The meeting's "Finish up" strip is still to be closed. */
  needs_finish_up: boolean;
}

export interface RecordingListItem extends RecordingMeta {
  /** The opening text of the meeting's summary. */
  overview: string | null;
}

/** What keeping a range of transcript lines would remove. */
export interface TrimPlan {
  first_line: number;
  last_line: number;
  /** The part that is kept, in seconds. */
  start: number;
  end: number;
  total: number;
  removed_lines: number[];
  removed_marks: number;
  has_summary: boolean;
  todos: number;
  version: string;
}

export const recordingsApi = {
  listDevices: () => request<AudioDevice[]>("/api/devices"),

  addMark: (id: string) => request<{ at: number; marks: number[] }>(`/api/recordings/${id}/marks`, { method: "POST" }),
  deleteMark: (id: string, at: number) =>
    request<RecordingMeta>(`/api/recordings/${id}/marks?at=${at}`, { method: "DELETE" }),

  listRecordings: () => request<RecordingListItem[]>("/api/recordings"),
  startRecording: (micDeviceIndex: number, speakerDeviceIndex: number | null, liveTranscription: boolean, name?: string) =>
    request<RecordingMeta>("/api/recordings/start", {
      method: "POST",
      body: JSON.stringify({
        mic_device_index: micDeviceIndex,
        speaker_device_index: speakerDeviceIndex,
        capture_source: "coreaudio",
        live_transcription: liveTranscription,
        name,
      }),
    }),

  startBrowserRecording: (liveTranscription: boolean, name?: string) =>
    request<RecordingMeta>("/api/recordings/start", {
      method: "POST",
      body: JSON.stringify({ capture_source: "browser-push", live_transcription: liveTranscription, name }),
    }),

  pauseRecording: (id: string) => request<RecordingMeta>(`/api/recordings/${id}/pause`, { method: "POST" }),
  resumeRecording: (id: string) => request<RecordingMeta>(`/api/recordings/${id}/resume`, { method: "POST" }),

  stopRecording: (id: string) => request<RecordingMeta>(`/api/recordings/${id}/stop`, { method: "POST" }),

  setTrackStartOffset: (id: string, offsetMs: number) =>
    request<RecordingMeta>(`/api/recordings/${id}/track-offset`, {
      method: "POST",
      body: JSON.stringify({ offset_ms: offsetMs }),
    }),

  deleteRecording: (id: string) =>
    request<{ deleted: string }>(`/api/recordings/${id}`, { method: "DELETE" }),

  /** Makes a meeting from an audio or video file and starts transcribing it. */
  importFile: (file: File) =>
    request<RecordingMeta>(
      `/api/recordings/import?filename=${encodeURIComponent(file.name)}&modified_ms=${file.lastModified}`,
      { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file },
    ),
  deleteAudio: (id: string) => request<RecordingMeta>(`/api/recordings/${id}/audio`, { method: "DELETE" }),

  planTrim: (id: string, firstLine: number, lastLine: number) =>
    request<TrimPlan>(`/api/recordings/${id}/trim/plan`, {
      method: "POST",
      body: JSON.stringify({ first_line: firstLine, last_line: lastLine }),
    }),

  trim: (id: string, plan: TrimPlan) =>
    request<RecordingMeta>(`/api/recordings/${id}/trim`, {
      method: "POST",
      body: JSON.stringify({ first_line: plan.first_line, last_line: plan.last_line, version: plan.version }),
    }),

  renameRecording: (id: string, name: string) =>
    request<RecordingMeta>(`/api/recordings/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ name }),
    }),
  /** `trimmedAt` changes the address once part is cut, so the old audio isn't played again. */
  audioUrl: (id: string, trimmedAt?: string | null) =>
    `${API_BASE}/api/recordings/${id}/audio${trimmedAt ? `?v=${encodeURIComponent(trimmedAt)}` : ""}`,
  closeFinishUp: (id: string) => request<RecordingMeta>(`/api/recordings/${id}/finish-up`, { method: "DELETE" }),
};

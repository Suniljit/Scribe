import { request, send } from "./http";

export type TranscriptionStatus = "not_started" | "queued" | "running" | "done" | "failed";


export interface TranscriptJob {
  recording_id: string;
  status: TranscriptionStatus;
  progress: string;
  error: string | null;
}

export interface TranscriptSegment {
  start: number;
  end: number;
  speaker: string | null;
  text: string;
}

export interface TranscriptResult {
  recording_id: string;
  language: string | null;
  segments: TranscriptSegment[];
  /** The user corrected words or moved lines. */
  edited?: boolean;
}

/** The transcript so far of a recording in progress. */
export interface LiveTranscript {
  status: "loading" | "listening" | "failed";
  error: string | null;
  /** False when segments have no speakers until the recording stops. */
  labels_speakers: boolean;
  segments: TranscriptSegment[];
}

export interface Recap {
  /** What is being talked about at the end of it. */
  now: string;
  points: string[];
  /** The stretch of the recording it covers, in seconds. */
  start: number;
  end: number;
}

export type TranscriptFormat = "txt" | "docx" | "srt" | "vtt";

export const transcriptsApi = {
  exportTranscript: (id: string, format: TranscriptFormat) =>
    send(`/api/recordings/${id}/transcript/download?format=${format}`),
  startTranscription: (id: string) => request<TranscriptJob>(`/api/recordings/${id}/transcript`, { method: "POST" }),

  getTranscriptStatus: (id: string) => request<TranscriptJob>(`/api/recordings/${id}/transcript/status`),

  getRecap: (id: string) =>
    request<Recap>(`/api/recordings/${id}/recap`, { method: "POST" }),

  renameLiveSpeaker: (id: string, oldLabel: string, newName: string) =>
    request<LiveTranscript>(`/api/recordings/${id}/live-transcript/speakers`, {
      method: "PATCH",
      body: JSON.stringify({ old_label: oldLabel, new_name: newName }),
    }),

  getLiveTranscript: (id: string) => request<LiveTranscript>(`/api/recordings/${id}/live-transcript`),

  getTranscript: (id: string) => request<TranscriptResult>(`/api/recordings/${id}/transcript`),
  editLine: (id: string, index: number, expected: TranscriptSegment, changes: { text?: string; speaker?: string }) =>
    request<TranscriptResult>(`/api/recordings/${id}/transcript/lines/${index}`, {
      method: "PATCH",
      body: JSON.stringify({ expected, ...changes }),
    }),

  moveLines: (id: string, lines: { index: number; expected: TranscriptSegment }[], speaker: string) =>
    request<TranscriptResult>(`/api/recordings/${id}/transcript/lines`, {
      method: "PATCH",
      body: JSON.stringify({ lines, speaker }),
    }),

  /** Corrects a word or phrase on every line. */
  replaceWords: (id: string, find: string, replace: string) =>
    request<TranscriptResult>(`/api/recordings/${id}/transcript/words`, {
      method: "PATCH",
      body: JSON.stringify({ find, replace }),
    }),

  renameSpeaker: (id: string, oldLabel: string, newName: string) =>
    request<TranscriptResult>(`/api/recordings/${id}/transcript/speakers`, {
      method: "PATCH",
      body: JSON.stringify({ old_label: oldLabel, new_name: newName }),
    }),
};

import { request } from "./http";

export interface SearchTextPart {
  text: string;
  match: boolean;
}

export interface SearchMatch {
  source: "transcript" | "summary" | "notes";
  parts: SearchTextPart[];
  /** Of a summary match. */
  section: string | null;
  /** Of a transcript match. `line` is its position in the transcript. */
  speaker: string | null;
  line: number | null;
  start: number | null;
}

export interface MeetingMatches {
  recording_id: string;
  name: SearchTextPart[];
  matches: SearchMatch[];
  /** Can be more than were sent. */
  total: number;
}

export const meetingsApi = {
  search: (query: string, signal: AbortSignal) =>
    request<MeetingMatches[]>(`/api/search?q=${encodeURIComponent(query)}`, { signal }),
  getManualNote: (id: string) => request<{ text: string }>(`/api/recordings/${id}/notes`),

  saveManualNote: (id: string, text: string, keepalive = false) =>
    request<{ text: string }>(`/api/recordings/${id}/notes`, {
      method: "PUT",
      body: JSON.stringify({ text }),
      keepalive,
    }),
};

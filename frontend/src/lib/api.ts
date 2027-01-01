import type { Assignments, Project } from "@/lib/projects";

export const API_BASE = import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8001";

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

export interface SummaryJob {
  status: "running" | "done" | "failed" | "skipped";
  /** Why it failed, or why it wasn't run automatically. */
  error: string | null;
  started_at: string;
  has_summary: boolean;
}

export interface SummarySection {
  title: string;
  kind: "text" | "list" | "todos";
  always_show: boolean;
  text: string;
  items: string[];
  todos: { task: string; owner: string | null; due: string | null }[];
}

export interface Todo {
  id: string;
  recording_id: string;
  task: string;
  owner: string | null;
  due: string | null;
  /** "replaced" was open, but a newer summary of the meeting leaves it out. */
  status: "open" | "done" | "deleted" | "replaced";
  changed_at: string | null;
  /** Its place among the to-dos of the meeting's current summary, if it's there. */
  position: number | null;
}

export interface BackupContents {
  meetings: number;
  audio_size: number;
  voices: number;
}

export interface BackupResult {
  path: string;
  size: number;
  meetings: number;
  /** Still recording, or unreadable. */
  left_out: number;
}

export interface RestoreResult {
  added: number;
  already_here: number;
  audio_added: number;
  unreadable: number;
}

export interface TodoPeople {
  /** The meeting's speakers, each with something they said. */
  speakers: { label: string; line: string }[];
  /** Names used elsewhere in its project. */
  names: string[];
}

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

/** Where a key comes from: Settings, or an environment variable. */
export type KeySource = "saved" | "environment";

export type SummaryProvider = "local" | "openai" | "anthropic" | "openrouter";

export interface SummaryResult {
  template_id: string;
  template_name: string;
  /** "imported" was pasted in from another AI tool, and has no model. */
  provider: SummaryProvider | "imported";
  model: string;
  created_at: string;
  sections: SummarySection[];
  outdated: boolean;
  /** The user changed some of it, which writing it again would undo. */
  edited: boolean;
}

/** A line of the transcript that a line of the summary seems to come from. */
export interface SourceLine {
  /** Its place in the transcript. */
  line: number;
  start: number;
  end: number;
  speaker: string | null;
  text: string;
}

export interface TemplateSection {
  title: string;
  kind: "text" | "list" | "todos";
  /** Tells the model what to write under the heading. */
  guidance: string;
  always_show: boolean;
}

export interface SummaryTemplateInput {
  name: string;
  description: string;
  sections: TemplateSection[];
}

export interface SummaryTemplate extends SummaryTemplateInput {
  id: string;
  builtin: boolean;
  /** A built-in one the user changed, which can be put back. */
  changed: boolean;
}

export interface SummarySettings {
  provider: SummaryProvider;
  auto: boolean;
  template_id: string;
  providers: Record<SummaryProvider, { model: string; default_model: string; key_source: KeySource | null }>;
}

export interface ModelChoice {
  id: string;
  name: string;
}

export interface SummarySettingsPatch {
  provider?: SummaryProvider;
  auto?: boolean;
  template_id?: string;
  /** The provider `model` and `api_key` belong to. */
  target?: SummaryProvider;
  model?: string;
  api_key?: string;
}

export interface LocalModelStatus {
  /** False on a Mac without Apple Silicon. */
  supported: boolean;
  model_ready: boolean;
  download: { active: boolean; percent: number; error: string | null } | null;
}

export interface SetupModels {
  models: { label: string; size: string; ready: boolean }[];
  download: { active: boolean; percent: number; error: string | null } | null;
}

/** What Scribe takes up on disk, in bytes. */
export interface StorageUsage {
  /** Only models that are on this computer. */
  models: { id: string; name: string; detail: string; size: number }[];
  audio: { size: number; recordings: number; deletable_size: number; deletable_recordings: number };
  /** Transcripts, summaries, notes and saved voices. */
  other_size: number;
}

/** Everything the page stores that isn't about one meeting. */
export interface Library {
  projects: Project[];
  assignments: Assignments;
  /** Only what the user changed, by option. See `Settings` for the options. */
  preferences: Record<string, unknown>;
}

export interface AppInfo {
  /** Null when running from the repo. */
  version: string | null;
  data_dir: string;
  /** Meetings left out of the list because their details can't be read. */
  unreadable_recordings: string[];
}

export interface AppUpdate {
  version: string;
  url: string;
}

export interface SavedVoice {
  name: string;
  meetings: number;
  last_heard_at: string;
}

export interface Recap {
  /** What is being talked about at the end of it. */
  now: string;
  points: string[];
  /** The stretch of the recording it covers, in seconds. */
  start: number;
  end: number;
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

/** "clean" is the shortened text that summaries are made from. */
export type TranscriptFormat = "txt" | "clean" | "docx" | "srt" | "vtt";
export type SummaryFormat = "docx" | "md" | "txt";

async function send(path: string, init?: RequestInit): Promise<Response> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(detail.detail ?? `Request failed: ${res.status}`);
  }
  return res;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  return (await send(path, init)).json();
}

export const api = {
  getLibrary: () => request<Library>("/api/library"),

  saveProjects: (projects: Project[], assignments: Assignments) =>
    request<unknown>("/api/library/projects", { method: "PUT", body: JSON.stringify({ projects, assignments }) }),

  savePreferences: (changes: Record<string, unknown>) =>
    request<unknown>("/api/library/preferences", { method: "PATCH", body: JSON.stringify(changes) }),

  getAppInfo: () => request<AppInfo>("/api/app"),

  findUpdate: () => request<AppUpdate | null>("/api/app/update"),

  getVocabulary: () => request<{ terms: string[] }>("/api/vocabulary"),

  saveVocabulary: (terms: string[]) =>
    request<{ terms: string[] }>("/api/vocabulary", { method: "PUT", body: JSON.stringify({ terms }) }),

  getStorage: () => request<StorageUsage>("/api/storage"),

  removeModel: (id: string) => request<StorageUsage>(`/api/storage/models/${id}`, { method: "DELETE" }),

  deleteAllAudio: () => request<StorageUsage>("/api/storage/audio", { method: "DELETE" }),

  getSetupModels: () => request<SetupModels>("/api/setup/models"),

  downloadSetupModels: () => request<SetupModels>("/api/setup/models/download", { method: "POST" }),

  listVoices: () => request<SavedVoice[]>("/api/voices"),

  deleteVoice: (name: string) =>
    request<SavedVoice[]>(`/api/voices?name=${encodeURIComponent(name)}`, { method: "DELETE" }),

  getSpeakerSuggestions: (id: string) =>
    request<Record<string, string>>(`/api/recordings/${id}/speaker-suggestions`),

  listDevices: () => request<AudioDevice[]>("/api/devices"),

  addMark: (id: string) => request<{ at: number; marks: number[] }>(`/api/recordings/${id}/marks`, { method: "POST" }),
  deleteMark: (id: string, at: number) =>
    request<RecordingMeta>(`/api/recordings/${id}/marks?at=${at}`, { method: "DELETE" }),

  listRecordings: () => request<RecordingListItem[]>("/api/recordings"),

  search: (query: string, signal: AbortSignal) =>
    request<MeetingMatches[]>(`/api/search?q=${encodeURIComponent(query)}`, { signal }),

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

  getBackupContents: () => request<BackupContents>("/api/backup"),

  /** Writes a backup file to the Downloads folder. */
  backUp: (audio: boolean, voices: boolean) =>
    request<BackupResult>("/api/backup", { method: "POST", body: JSON.stringify({ audio, voices }) }),

  restoreBackup: (file: File) =>
    request<RestoreResult>("/api/backup/restore", {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: file,
    }),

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

  getManualNote: (id: string) => request<{ text: string }>(`/api/recordings/${id}/notes`),

  saveManualNote: (id: string, text: string, keepalive = false) =>
    request<{ text: string }>(`/api/recordings/${id}/notes`, {
      method: "PUT",
      body: JSON.stringify({ text }),
      keepalive,
    }),

  /** `trimmedAt` changes the address once part is cut, so the old audio isn't played again. */
  audioUrl: (id: string, trimmedAt?: string | null) =>
    `${API_BASE}/api/recordings/${id}/audio${trimmedAt ? `?v=${encodeURIComponent(trimmedAt)}` : ""}`,

  exportTranscript: (id: string, format: TranscriptFormat) =>
    send(`/api/recordings/${id}/transcript/download?format=${format}`),

  exportSummary: (id: string, format: SummaryFormat) => send(`/api/recordings/${id}/summary/download?format=${format}`),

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

  listSummaryTemplates: () => request<SummaryTemplate[]>("/api/summary/templates"),

  createSummaryTemplate: (template: SummaryTemplateInput) =>
    request<SummaryTemplate>("/api/summary/templates", { method: "POST", body: JSON.stringify(template) }),

  updateSummaryTemplate: (id: string, template: SummaryTemplateInput) =>
    request<SummaryTemplate>(`/api/summary/templates/${id}`, { method: "PUT", body: JSON.stringify(template) }),

  /** Deletes a template the user made, or puts a built-in one back. Returns the ones left. */
  deleteSummaryTemplate: (id: string) =>
    request<SummaryTemplate[]>(`/api/summary/templates/${id}`, { method: "DELETE" }),

  getSummarySettings: () => request<SummarySettings>("/api/summary/settings"),

  listSummaryModels: (provider: SummaryProvider) =>
    request<ModelChoice[]>(`/api/summary/models?provider=${provider}`),

  updateSummarySettings: (patch: SummarySettingsPatch) =>
    request<SummarySettings>("/api/summary/settings", { method: "PATCH", body: JSON.stringify(patch) }),

  getLocalModelStatus: () => request<LocalModelStatus>("/api/summary/local"),

  downloadLocalModel: () => request<LocalModelStatus>("/api/summary/local/download", { method: "POST" }),

  listSummaryJobs: () => request<Record<string, SummaryJob>>("/api/summary/jobs"),

  startSummary: (id: string, templateId: string) =>
    request<SummaryJob>(`/api/recordings/${id}/summary`, {
      method: "POST",
      body: JSON.stringify({ template_id: templateId }),
    }),

  getSummary: (id: string) => request<SummaryResult>(`/api/recordings/${id}/summary`),

  /** Saves one section as the user left it. `expected` is what they started from. */
  editSummarySection: (
    id: string,
    body: { expected: SummarySection | null; section: SummarySection; todo_origins: (number | null)[] },
  ) =>
    request<SummaryResult>(`/api/recordings/${id}/summary/sections/${encodeURIComponent(body.section.title)}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),

  getSummarySources: (id: string, text: string) =>
    request<SourceLine[][]>(`/api/recordings/${id}/summary/sources?text=${encodeURIComponent(text)}`),

  /** Everything to paste into another AI tool, so it writes the summary. */
  getSummaryPrompt: (id: string, templateId: string) =>
    send(`/api/recordings/${id}/summary/prompt?template_id=${encodeURIComponent(templateId)}`),

  importSummary: (id: string, templateId: string, text: string) =>
    request<SummaryResult>(`/api/recordings/${id}/summary`, {
      method: "PUT",
      body: JSON.stringify({ template_id: templateId, text }),
    }),

  closeFinishUp: (id: string) => request<RecordingMeta>(`/api/recordings/${id}/finish-up`, { method: "DELETE" }),
  listTodos: () => request<Todo[]>("/api/todos"),

  getTodoPeople: (recordingId: string) => request<TodoPeople>(`/api/todos/people/${recordingId}`),

  setTodoOwner: (todoId: string, owner: string | null) =>
    request<Todo>(`/api/todos/${todoId}/owner`, { method: "PATCH", body: JSON.stringify({ owner }) }),

  /** Returns the to-dos that changed. */
  updateTodos: (ids: string[], status: "open" | "done" | "deleted") =>
    request<Todo[]>("/api/todos", { method: "PATCH", body: JSON.stringify({ ids, status }) }),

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

  renameSpeaker: (id: string, oldLabel: string, newName: string) =>
    request<TranscriptResult>(`/api/recordings/${id}/transcript/speakers`, {
      method: "PATCH",
      body: JSON.stringify({ old_label: oldLabel, new_name: newName }),
    }),
};

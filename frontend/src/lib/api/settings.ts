import { request } from "./http";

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

export interface SavedVoice {
  name: string;
  meetings: number;
  last_heard_at: string;
}

export const settingsApi = {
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
};

import { useCallback, useState } from "react";
import { api, type TranscriptionModel } from "@/lib/api";
import { getLibrary, save } from "@/lib/library";

export type ModelLocation = "local" | "cloud";
export type TranscriptionQuality = "fast" | "large";

export interface Settings {
  chatModel: ModelLocation;
  transcriptionQuality: TranscriptionQuality;
  liveTranscription: boolean;
  defaultMicIndex: number | null;
  defaultSpeakerIndex: number | null;
  callPrompt: boolean;
  /** An Electron accelerator, or "" for no shortcut. */
  markShortcut: string;
  /** Set once the first launch guide is finished or closed. */
  setupGuideDone: boolean;
  /** Audio older than this many days is deleted (backend/app/audio_files.py). 0 keeps it. */
  audioRetentionDays: number;
}

export const TRANSCRIPTION_OPTIONS: Record<TranscriptionQuality, { label: string; model?: TranscriptionModel }> = {
  fast: { label: "Fast (recommended)" },
  large: { label: "Whisper large-v3 (slow)", model: "large-v3" },
};

/** Keys that mark a moment from any app while recording (electron/src/mark-moment.js). */
export const MARK_SHORTCUTS: Record<string, string> = {
  "Control+Alt+M": "Control + Option + M",
  "Control+Alt+K": "Control + Option + K",
  "Command+Alt+Shift+M": "Command + Option + Shift + M",
  "": "No shortcut",
};

export const AUDIO_RETENTION_OPTIONS: Record<number, string> = {
  0: "Never",
  7: "After 7 days (suggested)",
  14: "After 14 days",
  30: "After 30 days",
  90: "After 90 days",
};

const DEFAULTS: Settings = {
  chatModel: "cloud",
  transcriptionQuality: "fast",
  liveTranscription: true,
  defaultMicIndex: null,
  defaultSpeakerIndex: null,
  callPrompt: true,
  markShortcut: "Control+Alt+M",
  setupGuideDone: false,
  audioRetentionDays: 0,
};

export function useSettings() {
  const [settings, setSettings] = useState<Settings>(() => ({ ...DEFAULTS, ...getLibrary().preferences }));

  const update = useCallback((patch: Partial<Settings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
    save(() => api.savePreferences(patch));
  }, []);

  return { settings, update };
}

import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { getLibrary, save } from "@/lib/library";

export type ModelLocation = "local" | "cloud";

export interface Settings {
  chatModel: ModelLocation;
  liveTranscription: boolean;
  defaultMicIndex: number | null;
  defaultSpeakerIndex: number | null;
  callPrompt: boolean;
  /** Minutes of silence before "Still recording?" is asked. 0 never asks. */
  quietReminderMinutes: number;
  /** An Electron accelerator, or "" for no shortcut. */
  markShortcut: string;
  /** Like `markShortcut`, for the small notes box. */
  noteShortcut: string;
  /** Set once the first launch guide is finished or closed. */
  setupGuideDone: boolean;
  /** Audio older than this many days is deleted (backend/app/audio_files.py). 0 keeps it. */
  audioRetentionDays: number;
  /** Entries of "Needs attention" on Home that the user closed (lib/attention.ts). */
  dismissedAttention: string[];
}

/** Keys that mark a moment from any app while recording (electron/src/mark-moment.js). */
export const MARK_SHORTCUTS: Record<string, string> = {
  "Control+Alt+M": "Control + Option + M",
  "Control+Alt+K": "Control + Option + K",
  "Command+Alt+Shift+M": "Command + Option + Shift + M",
  "": "No shortcut",
};

/** Keys that open the small notes box from any app while recording (electron/src/note-window.js). */
export const NOTE_SHORTCUTS: Record<string, string> = {
  "Control+Alt+N": "Control + Option + N",
  "Control+Alt+J": "Control + Option + J",
  "Command+Alt+Shift+N": "Command + Option + Shift + N",
  "": "No shortcut",
};

export const QUIET_REMINDER_OPTIONS: Record<number, string> = {
  0: "Never",
  5: "After 5 minutes",
  10: "After 10 minutes",
  15: "After 15 minutes",
  30: "After 30 minutes",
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
  liveTranscription: true,
  defaultMicIndex: null,
  defaultSpeakerIndex: null,
  callPrompt: true,
  quietReminderMinutes: 10,
  markShortcut: "Control+Alt+M",
  noteShortcut: "Control+Alt+N",
  setupGuideDone: false,
  audioRetentionDays: 0,
  dismissedAttention: [],
};

export function useSettings() {
  const [settings, setSettings] = useState<Settings>(() => ({ ...DEFAULTS, ...getLibrary().preferences }));

  const update = useCallback((patch: Partial<Settings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
    save(() => api.savePreferences(patch));
  }, []);

  return { settings, update };
}

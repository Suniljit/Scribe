import { useCallback, useEffect, useState } from "react";
import type { TranscriptionModel } from "@/lib/api";

export type ModelLocation = "local" | "cloud";
export type TranscriptionQuality = "fast" | "large";

export interface Settings {
  notesModel: ModelLocation;
  chatModel: ModelLocation;
  transcriptionQuality: TranscriptionQuality;
  liveTranscription: boolean;
  defaultMicIndex: number | null;
  defaultSpeakerIndex: number | null;
}

export const TRANSCRIPTION_OPTIONS: Record<TranscriptionQuality, { label: string; model?: TranscriptionModel }> = {
  fast: { label: "Fast (recommended)" },
  large: { label: "Whisper large-v3 (slow)", model: "large-v3" },
};

const SETTINGS_KEY = "scribe-settings";

const DEFAULTS: Settings = {
  notesModel: "cloud",
  chatModel: "cloud",
  transcriptionQuality: "fast",
  liveTranscription: true,
  defaultMicIndex: null,
  defaultSpeakerIndex: null,
};

function load(): Settings {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY);
    return raw ? { ...DEFAULTS, ...JSON.parse(raw) } : DEFAULTS;
  } catch {
    return DEFAULTS;
  }
}

export function useSettings() {
  const [settings, setSettings] = useState<Settings>(load);

  useEffect(() => {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  }, [settings]);

  const update = useCallback((patch: Partial<Settings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
  }, []);

  return { settings, update };
}

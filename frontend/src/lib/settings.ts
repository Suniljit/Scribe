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
  /** Set once the first launch guide is finished or closed. */
  setupGuideDone: boolean;
}

export const TRANSCRIPTION_OPTIONS: Record<TranscriptionQuality, { label: string; model?: TranscriptionModel }> = {
  fast: { label: "Fast (recommended)" },
  large: { label: "Whisper large-v3 (slow)", model: "large-v3" },
};

const DEFAULTS: Settings = {
  chatModel: "cloud",
  transcriptionQuality: "fast",
  liveTranscription: true,
  defaultMicIndex: null,
  defaultSpeakerIndex: null,
  callPrompt: true,
  setupGuideDone: false,
};

export function useSettings() {
  const [settings, setSettings] = useState<Settings>(() => ({ ...DEFAULTS, ...getLibrary().preferences }));

  const update = useCallback((patch: Partial<Settings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
    save(() => api.savePreferences(patch));
  }, []);

  return { settings, update };
}

import { useCallback, useEffect, useState } from "react";
import type { TrackLevels } from "@/lib/capture";

const CHECK_MS = 1000;

/** How many minutes the recording has been silent on every track, once that
 * reaches `afterMinutes`, so the user can be asked whether they forgot to stop
 * it. `null` otherwise, including while paused. `keepRecording` starts the
 * count again. Nothing is stopped here. */
export function useQuietReminder(levels: TrackLevels | null, paused: boolean, afterMinutes: number) {
  const [quietMinutes, setQuietMinutes] = useState<number | null>(null);
  const [keptAt, setKeptAt] = useState(0);

  useEffect(() => {
    setQuietMinutes(null);
    if (!levels || paused || afterMinutes === 0) return;
    const check = () => {
      const activeAt = Math.max(levels.mic.lastActiveAt, levels.speaker?.lastActiveAt ?? 0, keptAt);
      const minutes = Math.floor((Date.now() - activeAt) / 60_000);
      setQuietMinutes(minutes >= afterMinutes ? minutes : null);
    };
    const interval = setInterval(check, CHECK_MS);
    return () => clearInterval(interval);
  }, [levels, paused, afterMinutes, keptAt]);

  const keepRecording = useCallback(() => {
    setKeptAt(Date.now());
    setQuietMinutes(null);
  }, []);

  return { quietMinutes, keepRecording };
}

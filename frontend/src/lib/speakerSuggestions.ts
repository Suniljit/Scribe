import { useEffect, useState } from "react";
import { api, type TranscriptResult } from "@/lib/api";

/** Saved names that sound like the speakers who only have a number, by label. */
export type SpeakerSuggestions = Record<string, string>;

const NONE: SpeakerSuggestions = {};

export function useSpeakerSuggestions(transcript: TranscriptResult | null, busy: boolean): SpeakerSuggestions {
  const [found, setFound] = useState<{ for: TranscriptResult; names: SpeakerSuggestions } | null>(null);

  useEffect(() => {
    // While it's being transcribed again, the speakers are about to change.
    if (!transcript || busy) return;
    let stale = false;
    api
      .getSpeakerSuggestions(transcript.recording_id)
      .then((names) => {
        if (!stale) setFound({ for: transcript, names });
      })
      // A suggestion is a convenience: the speakers can still be named by hand.
      .catch(() => {});
    return () => {
      stale = true;
    };
  }, [transcript, busy]);

  // Suggestions for an earlier version of the transcript may no longer fit.
  return found && found.for === transcript ? found.names : NONE;
}

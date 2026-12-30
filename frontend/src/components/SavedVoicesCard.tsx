import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api, type SavedVoice } from "@/lib/api";
import { formatDay } from "@/lib/dates";

/** The people whose voices are remembered, to delete those no longer needed. */
export function SavedVoicesCard() {
  const [voices, setVoices] = useState<SavedVoice[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listVoices()
      .then(setVoices)
      .catch(() => setError("Couldn't load the saved voices."));
  }, []);

  const remove = async (name: string) => {
    if (!window.confirm(`Delete ${name}'s saved voice? Past transcripts keep the name.`)) return;
    setError(null);
    try {
      setVoices(await api.deleteVoice(name));
    } catch {
      setError(`Couldn't delete ${name}'s voice. Try again.`);
    }
  };

  return (
    <div className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <p className="mb-1 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Saved voices</p>
      <p className="text-xs text-muted-foreground">
        When you name a speaker, Scribe remembers their voice and suggests the name in later meetings. Voices are stored
        only on this computer.
      </p>
      {voices?.length === 0 && <p className="py-2 text-sm text-muted-foreground">No voices saved yet.</p>}
      {!!voices?.length && (
        <ul className="mt-2 flex max-h-72 flex-col divide-y divide-hairline overflow-y-auto">
          {voices.map((voice) => (
            <li key={voice.name} className="flex items-center justify-between gap-4 py-2">
              <span className="min-w-0">
                <span className="block truncate text-sm">{voice.name}</span>
                <span className="block text-xs text-muted-foreground">
                  {voice.meetings === 1 ? "1 meeting" : `${voice.meetings} meetings`} · Last heard{" "}
                  {formatDay(voice.last_heard_at)}
                </span>
              </span>
              <Button
                variant="ghost"
                size="icon-sm"
                aria-label={`Delete ${voice.name}'s saved voice`}
                onClick={() => void remove(voice.name)}
              >
                <Trash2 />
              </Button>
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

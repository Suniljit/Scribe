import { useState, type FormEvent } from "react";
import { Pause, Play } from "lucide-react";
import type { Clip } from "@/components/AudioPlayer";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import type { UnnamedSpeaker } from "@/lib/unnamedSpeakers";
import { formatTime } from "@/lib/utils";

interface Props {
  speakers: UnnamedSpeaker[];
  hasAudio: boolean;
  /** Saved names that sound like a speaker, by that speaker's label. */
  suggestions: Record<string, string>;
  playingClip: Clip | null;
  onPlayClip: (clip: Clip) => void;
  onPauseClip: () => void;
  /** Saves the names, by current label. Rejects if they couldn't be saved. */
  onSave: (names: Record<string, string>) => Promise<void>;
  /** Missing when the names are all that's wanted, with no summary to follow. */
  onSummarize?: () => void;
  onClose: () => void;
}

/** Asks who the speakers are, for example before a summary is written. Mounted while open. */
export function NameSpeakersDialog({
  speakers,
  hasAudio,
  suggestions,
  playingClip,
  onPlayClip,
  onPauseClip,
  onSave,
  onSummarize,
  onClose,
}: Props) {
  const [names, setNames] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const entered = Object.fromEntries(
    speakers.map(({ label }) => [label, (names[label] ?? "").trim()]).filter(([label, name]) => name && name !== label),
  );
  const hasNames = Object.keys(entered).length > 0;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!hasNames || saving) return;
    setSaving(true);
    setError(null);
    try {
      await onSave(entered);
      (onSummarize ?? onClose)();
    } catch {
      setError("Couldn't save the names. Try again.");
      setSaving(false);
    }
  };

  return (
    <Dialog open onOpenChange={(open) => !open && !saving && onClose()}>
      <DialogContent className="sm:max-w-lg">
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Who was speaking?</DialogTitle>
            <DialogDescription>
              {onSummarize && "The summary will use the names you add. "}Leave a name blank to keep its label.
            </DialogDescription>
          </DialogHeader>
          <ul className="-mx-4 flex max-h-[55vh] flex-col divide-y divide-hairline overflow-y-auto px-4">
            {speakers.map(({ label, sample }) => {
              const isPlaying = playingClip?.start === sample.start && playingClip.end === sample.end;
              return (
                <li key={label} className="flex flex-col gap-2 py-3 first:pt-1 last:pb-1">
                  <div className="flex items-center justify-between gap-3">
                    <span className="shrink-0 font-semibold">{label}</span>
                    <Input
                      aria-label={`Name for ${label}`}
                      placeholder="Name"
                      value={names[label] ?? ""}
                      disabled={saving}
                      onChange={(e) => setNames((prev) => ({ ...prev, [label]: e.target.value }))}
                      className="w-56"
                    />
                  </div>
                  {suggestions[label] && names[label] !== suggestions[label] && (
                    <div className="flex items-center justify-end gap-2 text-xs text-muted-foreground">
                      Sounds like {suggestions[label]}
                      <Button
                        type="button"
                        variant="outline"
                        size="xs"
                        disabled={saving}
                        aria-label={`Name ${label} ${suggestions[label]}`}
                        onClick={() => setNames((prev) => ({ ...prev, [label]: suggestions[label] }))}
                      >
                        Use name
                      </Button>
                    </div>
                  )}
                  <div className="flex items-start gap-2">
                    {hasAudio && (
                      <Button
                        type="button"
                        variant="outline"
                        size="xs"
                        className="tabular-nums"
                        aria-label={`${isPlaying ? "Pause" : "Play"} ${label} at ${formatTime(sample.start)}`}
                        onClick={() => (isPlaying ? onPauseClip() : onPlayClip({ start: sample.start, end: sample.end }))}
                      >
                        {isPlaying ? <Pause /> : <Play />}
                        {formatTime(sample.start)}
                      </Button>
                    )}
                    <p className="line-clamp-3 min-w-0 flex-1 leading-6 text-muted-foreground">{sample.text}</p>
                  </div>
                </li>
              );
            })}
          </ul>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            <Button type="button" variant="outline" disabled={saving} onClick={onSummarize ?? onClose}>
              {onSummarize ? "Skip and summarize" : "Cancel"}
            </Button>
            <Button
              type="submit"
              disabled={!hasNames || saving}
              className="bg-brand text-brand-foreground hover:bg-brand/90"
            >
              {onSummarize ? "Save names and summarize" : "Save names"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

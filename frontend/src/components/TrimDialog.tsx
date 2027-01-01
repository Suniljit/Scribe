import { useEffect, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";
import type { Clip } from "@/components/AudioPlayer";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api, type TranscriptSegment, type TrimPlan } from "@/lib/api";
import { cn, formatTime } from "@/lib/utils";

interface Props {
  recordingId: string;
  segments: TranscriptSegment[];
  hasAudio: boolean;
  playingClip: Clip | null;
  onPlayClip: (clip: Clip) => void;
  onPauseClip: () => void;
  /** Rejects if nothing was cut. */
  onTrim: (plan: TrimPlan) => Promise<void>;
  onClose: () => void;
}

const count = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** What goes, in one sentence. */
function describe(plan: TrimPlan) {
  const parts = [];
  if (plan.start > 0) parts.push(`the first ${formatTime(plan.start)}`);
  if (plan.end < plan.total) parts.push(`the last ${formatTime(plan.total - plan.end)}`);
  return `Cuts ${parts.join(" and ")} (${count(plan.removed_lines.length, "line")}).`;
}

/** What goes along with it. */
function alsoDeleted(plan: TrimPlan) {
  const parts = [];
  if (plan.has_summary) parts.push("the summary, with any edits to it");
  if (plan.todos) parts.push(count(plan.todos, "to-do"));
  if (plan.removed_marks) parts.push(count(plan.removed_marks, "marked moment"));
  if (parts.length === 0) return "";
  const last = parts.pop();
  return ` Also deleted: ${parts.length ? `${parts.join(", ")} and ${last}` : last}.`;
}

/** Cuts the start or end off a meeting, such as private chat. Mounted while open. */
export function TrimDialog({
  recordingId,
  segments,
  hasAudio,
  playingClip,
  onPlayClip,
  onPauseClip,
  onTrim,
  onClose,
}: Props) {
  // The first and last lines to keep.
  const [first, setFirst] = useState(0);
  const [last, setLast] = useState(segments.length - 1);
  const [loaded, setLoaded] = useState<TrimPlan | null>(null);
  const [cutting, setCutting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const listRef = useRef<HTMLUListElement>(null);

  const chosen = first > 0 || last < segments.length - 1;
  // Not the plan of an earlier choice, while the new one loads.
  const plan = chosen && loaded?.first_line === first && loaded.last_line === last ? loaded : null;
  const removed = new Set(plan?.removed_lines);

  useEffect(() => {
    setError(null);
    if (!chosen) return;
    let current = true;
    api
      .planTrim(recordingId, first, last)
      .then((next) => current && setLoaded(next))
      .catch((e: Error) => current && setError(e.message));
    return () => {
      current = false;
    };
  }, [recordingId, first, last, chosen]);

  const cut = async () => {
    if (!plan || cutting) return;
    setCutting(true);
    setError(null);
    onPauseClip();
    try {
      await onTrim(plan);
      onClose();
    } catch (e) {
      setError((e as Error).message);
      setCutting(false);
    }
  };

  const scrollTo = (top: boolean) => {
    const list = listRef.current;
    list?.scrollTo({ top: top ? 0 : list.scrollHeight });
  };

  return (
    <Dialog open onOpenChange={(open) => !open && !cutting && onClose()}>
      <DialogContent className="sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Cut the start or end</DialogTitle>
          <DialogDescription>
            Choose the first and last lines to keep, for example to remove private chat. Everything before and after
            them is cut from the {hasAudio ? "audio and the transcript" : "transcript"}.
          </DialogDescription>
        </DialogHeader>
        <div className="flex gap-2">
          <Button variant="ghost" size="xs" onClick={() => scrollTo(true)}>
            Go to start
          </Button>
          <Button variant="ghost" size="xs" onClick={() => scrollTo(false)}>
            Go to end
          </Button>
        </div>
        <ul ref={listRef} className="-mx-4 flex max-h-[45vh] flex-col divide-y divide-hairline overflow-y-auto px-4">
          {segments.map((line, i) => {
            const isPlaying = playingClip?.start === line.start && playingClip.end === line.end;
            const time = formatTime(line.start);
            return (
              <li key={i} className="flex items-start gap-2 py-2">
                {hasAudio ? (
                  <Button
                    variant="outline"
                    size="xs"
                    className="w-16 shrink-0 tabular-nums"
                    aria-label={`${isPlaying ? "Pause" : "Play"} the line at ${time}`}
                    onClick={() => (isPlaying ? onPauseClip() : onPlayClip({ start: line.start, end: line.end }))}
                  >
                    {isPlaying ? <Pause /> : <Play />}
                    {time}
                  </Button>
                ) : (
                  <span className="w-16 shrink-0 text-xs leading-6 tabular-nums text-muted-foreground">{time}</span>
                )}
                <p className={cn("min-w-0 flex-1 leading-6", removed.has(i) && "text-muted-foreground line-through opacity-60")}>
                  {line.speaker && <span className="font-semibold">{line.speaker}: </span>}
                  {line.text}
                </p>
                <Button
                  variant={first === i && i > 0 ? "default" : "ghost"}
                  size="xs"
                  aria-pressed={first === i && i > 0}
                  aria-label={`Start at the line at ${time}`}
                  disabled={cutting}
                  onClick={() => {
                    setFirst(i);
                    if (last < i) setLast(segments.length - 1);
                  }}
                >
                  Start here
                </Button>
                <Button
                  variant={last === i && i < segments.length - 1 ? "default" : "ghost"}
                  size="xs"
                  aria-pressed={last === i && i < segments.length - 1}
                  aria-label={`End with the line at ${time}`}
                  disabled={cutting}
                  onClick={() => {
                    setLast(i);
                    if (first > i) setFirst(0);
                  }}
                >
                  End here
                </Button>
              </li>
            );
          })}
        </ul>
        <div className="grid gap-1" aria-live="polite">
          {plan && (
            <p className="font-semibold">
              {describe(plan)}
              <span className="font-normal">{alsoDeleted(plan)}</span>
            </p>
          )}
          <p className="text-muted-foreground">
            This can't be undone. Your notes are kept. Backups and exports you've already made, and text sent to an AI
            service, aren't affected.
          </p>
          {error && (
            <p role="alert" className="text-destructive">
              {error}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button variant="outline" disabled={cutting} onClick={onClose}>
            Cancel
          </Button>
          <Button variant="destructive" disabled={!plan || cutting} onClick={() => void cut()}>
            {cutting ? "Cutting…" : "Cut for good"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

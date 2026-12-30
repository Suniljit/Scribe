import { Flag, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { formatTime } from "@/lib/utils";

// People mark something after hearing it, so start a little before.
const LEAD_SECONDS = 15;

export function MarkedMoments({
  marks,
  onPlay,
  onDelete,
}: {
  marks: number[];
  /** Missing when there is no audio to play. */
  onPlay?: (time: number) => void;
  onDelete: (at: number) => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="text-xs font-semibold text-muted-foreground">Marked moments</span>
      {marks.map((at) => (
        <span key={at} className="flex items-center rounded-lg bg-card ring-1 ring-foreground/10">
          <Button
            variant="ghost"
            size="sm"
            className="tabular-nums"
            disabled={!onPlay}
            title={onPlay && `Play from ${LEAD_SECONDS} seconds before`}
            aria-label={`Play the moment marked at ${formatTime(at)}`}
            onClick={() => onPlay?.(Math.max(0, at - LEAD_SECONDS))}
          >
            <Flag className="text-amber-600 dark:text-amber-400" />
            {formatTime(at)}
          </Button>
          <Button
            variant="ghost"
            size="icon-xs"
            title="Remove this mark"
            aria-label={`Remove the mark at ${formatTime(at)}`}
            onClick={() => onDelete(at)}
          >
            <X />
          </Button>
        </span>
      ))}
    </div>
  );
}

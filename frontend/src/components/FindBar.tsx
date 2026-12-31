import { useEffect, type Ref, type RefObject } from "react";
import { ChevronDown, ChevronUp, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";

interface Props {
  ref: Ref<HTMLInputElement>;
  query: string;
  count: number;
  current: number;
  /** The audio player is pinned to the top of the page, so this goes under it. */
  belowPlayer: boolean;
  onChange: (query: string) => void;
  onStep: (by: 1 | -1) => void;
  onClose: () => void;
  onOpened: () => void;
}

/** The find box above a transcript. Stays on screen while moving between matches. */
export function FindBar({ ref, query, count, current, belowPlayer, onChange, onStep, onClose, onOpened }: Props) {
  useEffect(() => {
    (ref as RefObject<HTMLInputElement | null>).current?.focus();
    onOpened();
  }, [ref, onOpened]);

  return (
    <div
      role="search"
      className={cn("sticky z-[5] mb-3 flex items-center gap-1 rounded-lg border bg-card p-1.5 shadow-sm", belowPlayer ? "top-6" : "-top-6")}
    >
      <Input
        ref={ref}
        aria-label="Find in transcript"
        placeholder="Find in transcript"
        value={query}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Escape") onClose();
          if (e.key === "Enter" && !e.nativeEvent.isComposing) {
            e.preventDefault();
            onStep(e.shiftKey ? -1 : 1);
          }
        }}
        className="min-w-0 flex-1"
      />
      <span role="status" className="shrink-0 px-1 text-xs tabular-nums text-muted-foreground">
        {query && (count > 0 ? `${current + 1} of ${count}` : "No matches")}
      </span>
      <Button variant="ghost" size="icon-sm" aria-label="Previous match" title="Previous match (Shift + Return)" disabled={count === 0} onClick={() => onStep(-1)}>
        <ChevronUp />
      </Button>
      <Button variant="ghost" size="icon-sm" aria-label="Next match" title="Next match (Return)" disabled={count === 0} onClick={() => onStep(1)}>
        <ChevronDown />
      </Button>
      <Button variant="ghost" size="icon-sm" aria-label="Close find" title="Close (Esc)" onClick={onClose}>
        <X />
      </Button>
    </div>
  );
}

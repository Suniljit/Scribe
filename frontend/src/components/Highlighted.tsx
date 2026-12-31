import { splitOnMatches } from "@/lib/transcriptFind";
import { cn } from "@/lib/utils";

export function Highlighted({ text, query, active }: { text: string; query: string; active: number | null }) {
  return splitOnMatches(text, query).map((part, i) => {
    if (i % 2 === 0) return part;
    const isActive = (i - 1) / 2 === active;
    return (
      <mark
        key={i}
        data-find-active={isActive || undefined}
        // Room for the audio player and the find box above it.
        className={cn("scroll-mt-32 rounded-sm text-foreground", isActive ? "bg-amber-400 dark:bg-amber-600" : "bg-amber-200/70 dark:bg-amber-900/70")}
      >
        {part}
      </mark>
    );
  });
}

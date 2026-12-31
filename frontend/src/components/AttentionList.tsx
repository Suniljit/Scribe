import { useState } from "react";
import { CircleAlert, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Attention } from "@/lib/attention";
import { formatDay, formatTimeOfDay } from "@/lib/dates";

const SHOWN = 3;

interface Props {
  items: Attention[];
  onOpen: (item: Attention) => void;
  onDismiss: (item: Attention) => void;
}

export function AttentionList({ items, onOpen, onDismiss }: Props) {
  const [all, setAll] = useState(false);
  if (items.length === 0) return null;
  return (
    <section aria-label="Needs attention" className="flex flex-col gap-2">
      <h2 className="text-xl font-bold">Needs attention</h2>
      <div className="flex flex-col rounded-2xl bg-card ring-1 ring-foreground/10">
        {(all ? items : items.slice(0, SHOWN)).map((item) => (
          <div key={item.key} className="flex items-center gap-3 border-b border-hairline px-4 py-2.5 last:border-b-0">
            <CircleAlert className="size-4 shrink-0 text-destructive" />
            <button onClick={() => onOpen(item)} className="min-w-0 flex-1 text-left">
              <p className="truncate text-sm font-semibold">{item.problem}</p>
              <p className="truncate text-xs text-muted-foreground">
                {item.meeting.name} · {formatDay(item.meeting.created_at)}, {formatTimeOfDay(item.meeting.created_at)}
              </p>
            </button>
            <Button
              variant="ghost"
              size="icon-sm"
              title="Dismiss"
              aria-label={`Dismiss: ${item.problem}, ${item.meeting.name}`}
              onClick={() => onDismiss(item)}
            >
              <X />
            </Button>
          </div>
        ))}
      </div>
      {items.length > SHOWN && (
        <Button variant="ghost" size="sm" className="self-start" onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show all ${items.length}`}
        </Button>
      )}
    </section>
  );
}

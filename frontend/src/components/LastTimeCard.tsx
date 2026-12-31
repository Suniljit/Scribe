import { useEffect, useState } from "react";
import { ChevronDown, ChevronRight, History } from "lucide-react";
import { Button } from "@/components/ui/button";
import { OpenTodoList } from "@/components/OpenTodoList";
import { api, type SummaryResult, type SummarySection, type Todo } from "@/lib/api";
import { formatDay, formatTimeOfDay } from "@/lib/dates";
import { isUnnamed } from "@/lib/owners";
import type { LastTime } from "@/lib/lastTime";

const TODOS_SHOWN = 5;

interface Props {
  lastTime: LastTime;
  hasSummary: boolean;
  defaultOpen: boolean;
  onSetStatus: (ids: string[], status: "open" | "done") => Promise<void>;
  onOpenMeeting: (id: string) => void;
  onOpenTodo: (todo: Todo) => void;
}

const hasText = (s: SummarySection) => s.kind !== "todos" && !!(s.text || s.items.length);

function SectionText({ section }: { section: SummarySection }) {
  return (
    <>
      {section.text && <p className="whitespace-pre-line">{section.text}</p>}
      {section.items.length > 0 && (
        <ul className="flex list-disc flex-col gap-1 pl-4 marker:text-muted-foreground">
          {section.items.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ul>
      )}
    </>
  );
}

/** The previous meeting of a project: its summary, and what is still to do. */
export function LastTimeCard({ lastTime, hasSummary, defaultOpen, onSetStatus, onOpenMeeting, onOpenTodo }: Props) {
  const { meeting, todos, earlierNames } = lastTime;
  const [open, setOpen] = useState(defaultOpen);
  const [whole, setWhole] = useState(false);
  // Kept with its meeting, so that another one's is never shown for this one.
  const [loaded, setLoaded] = useState<{ id: string; summary: SummaryResult } | null>(null);

  useEffect(() => {
    if (!open || !hasSummary) return;
    let cancelled = false;
    api
      .getSummary(meeting.id)
      .then((summary) => {
        if (!cancelled) setLoaded({ id: meeting.id, summary });
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [meeting.id, hasSummary, open]);

  const sections = loaded?.id === meeting.id ? loaded.summary.sections.filter(hasText) : [];
  const [first, ...rest] = sections;
  const Chevron = open ? ChevronDown : ChevronRight;

  return (
    <section aria-label="Last time" className="rounded-2xl bg-card ring-1 ring-foreground/10">
      <button
        onClick={() => setOpen(!open)}
        aria-expanded={open}
        className="flex w-full items-center gap-2 px-4 py-3 text-left text-sm"
      >
        <History className="size-4 shrink-0 text-brand" />
        <span className="font-bold whitespace-nowrap">Last time</span>
        <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">
          {meeting.name} · {formatDay(meeting.created_at)}, {formatTimeOfDay(meeting.created_at)}
        </span>
        {todos.length > 0 && (
          <span className="text-xs whitespace-nowrap text-muted-foreground">
            {todos.length} open to-do{todos.length === 1 ? "" : "s"}
          </span>
        )}
        <Chevron className="size-4 shrink-0 text-muted-foreground" />
      </button>

      {open && (
        // Scrolls on its own, so it can't push the current meeting off the page.
        <div className="flex max-h-96 flex-col gap-3 overflow-y-auto border-t border-hairline px-4 py-3">
          <div className="flex flex-col gap-2 text-sm leading-relaxed">
            {first ? (
              <SectionText section={first} />
            ) : (
              !hasSummary && <p className="text-muted-foreground">That meeting has no summary yet.</p>
            )}
            {whole &&
              rest.map((section) => (
                <div key={section.title} className="flex flex-col gap-1">
                  <h3 className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">{section.title}</h3>
                  <SectionText section={section} />
                </div>
              ))}
          </div>

          <div className="-ml-2.5 flex flex-wrap gap-1">
            {rest.length > 0 && (
              <Button variant="ghost" size="sm" onClick={() => setWhole(!whole)}>
                {whole ? "Show less" : `Show ${rest.map((s) => s.title.toLowerCase()).join(", ")}`}
              </Button>
            )}
            <Button variant="ghost" size="sm" className="text-brand" onClick={() => onOpenMeeting(meeting.id)}>
              Open meeting
            </Button>
          </div>

          <div>
            <h3 className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">Still open</h3>
            {todos.length === 0 && <p className="py-1 text-sm text-muted-foreground">No open to-dos.</p>}
            {/* Stays when empty, for the last one's Undo. */}
            <OpenTodoList
              todos={todos}
              limit={TODOS_SHOWN}
              // "Speaker 1" only means something with the meeting it is from.
              meetingName={(todo) =>
                earlierNames.get(todo.recording_id) ?? (isUnnamed(todo.owner) ? meeting.name : undefined)
              }
              onSetStatus={onSetStatus}
              onOpen={onOpenTodo}
            />
          </div>
        </div>
      )}
    </section>
  );
}

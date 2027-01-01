import { useState } from "react";
import { Check, ChevronLeft, ChevronRight, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState, Spinner } from "@/components/common";
import { OpenTodoList } from "@/components/OpenTodoList";
import { formatDay } from "@/lib/dates";
import { decisionsOf, recapText, useSummaries, weekOf } from "@/lib/weeklyRecap";
import type { RecordingListItem, SummaryJob, Todo } from "@/lib/api";
import type { Project } from "@/lib/projects";

const TODOS_SHOWN = 8;
const EARLIER_SHOWN = 5;

interface Props {
  /** Weeks from this one: 0 or less. */
  week: number;
  onWeekChange: (week: number) => void;
  /** Newest first. */
  meetings: RecordingListItem[];
  projects: Project[];
  /** Meeting id to project id. */
  assignments: Record<string, string>;
  summaryJobs: Record<string, SummaryJob>;
  /** Every to-do, of any status. Null while loading. */
  todos: Todo[] | null;
  onSetTodoStatus: (ids: string[], status: "open" | "done") => Promise<void>;
  onOpenMeeting: (id: string) => void;
  onOpenTodo: (todo: Todo) => void;
}

const count = (n: number, what: string) => `${n} ${what}${n === 1 ? "" : "s"}`;

const shortDate = (date: Date) =>
  date.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: date.getFullYear() === new Date().getFullYear() ? undefined : "numeric",
  });

function Heading({ children }: { children: React.ReactNode }) {
  return <h3 className="text-[11px] font-bold uppercase tracking-wide text-muted-foreground">{children}</h3>;
}

/** A week across all meetings: what was decided, and what is still to do. */
export function RecapScreen({
  week,
  onWeekChange,
  meetings,
  projects,
  assignments,
  summaryJobs,
  todos,
  onSetTodoStatus,
  onOpenMeeting,
  onOpenTodo,
}: Props) {
  const { start, end } = weekOf(week);
  const lastDay = new Date(end.getFullYear(), end.getMonth(), end.getDate() - 1);
  const finished = meetings.filter((m) => m.status === "stopped");
  const inWeek = finished.filter((m) => new Date(m.created_at) >= start && new Date(m.created_at) < end);
  const loaded = useSummaries(inWeek, summaryJobs);
  const [copied, setCopied] = useState<"done" | "failed" | null>(null);

  // Oldest first, as the week went.
  const ordered = [...inWeek].reverse();
  const unsummarized = ordered.filter((m) => !summaryJobs[m.id]?.has_summary);
  const meetingName = (id: string) => meetings.find((m) => m.id === id)?.name;

  // Done ones are kept in, so that a section stays for the last one's Undo.
  const todosOf = (list: RecordingListItem[]) =>
    list.flatMap((m) => (todos ?? []).filter((t) => t.recording_id === m.id && (t.status === "open" || t.status === "done")));
  const stillOpen = (list: Todo[]) => list.filter((t) => t.status === "open");

  const projectOf = (m: RecordingListItem) => projects.find((p) => p.id === assignments[m.id])?.id ?? null;
  const groups = [...projects, { id: null, name: "Unassigned" }]
    .map((project) => {
      const own = ordered.filter((m) => projectOf(m) === project.id);
      return {
        ...project,
        decided: own.flatMap((meeting) => {
          const summary = loaded?.summaries.get(meeting.id);
          const decisions = summary ? decisionsOf(summary) : [];
          return decisions.length > 0 ? [{ meeting, decisions }] : [];
        }),
        todos: todosOf(own),
      };
    })
    .filter((g) => g.decided.length > 0 || g.todos.length > 0);

  // Left over from meetings before this week.
  const earlier = todosOf(finished.filter((m) => new Date(m.created_at) < start));

  const decisionCount = groups.reduce((n, g) => n + g.decided.reduce((m, d) => m + d.decisions.length, 0), 0);
  const openCount = groups.reduce((n, g) => n + stillOpen(g.todos).length, 0);
  const ready = loaded !== null && todos !== null;

  const copy = async () => {
    const text = recapText(
      `Weekly recap, ${shortDate(start)} to ${shortDate(lastDay)}`,
      groups.map((g) => ({ name: g.name, decisions: g.decided.flatMap((d) => d.decisions), todos: stillOpen(g.todos) })),
      stillOpen(earlier),
    );
    try {
      await navigator.clipboard.writeText(text);
      setCopied("done");
    } catch {
      setCopied("failed");
    }
    setTimeout(() => setCopied(null), 2000);
  };

  const todoList = (list: Todo[], limit: number) => (
    <OpenTodoList
      todos={stillOpen(list)}
      limit={limit}
      meetingName={(todo) => meetingName(todo.recording_id)}
      onSetStatus={onSetTodoStatus}
      onOpen={onOpenTodo}
    />
  );

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">Weekly recap</h1>
          <p className="text-sm text-muted-foreground">
            {shortDate(start)} to {shortDate(lastDay)}
            {ready &&
              inWeek.length > 0 &&
              ` · ${count(inWeek.length, "meeting")} · ${count(decisionCount, "decision")} · ${count(openCount, "open to-do")}`}
          </p>
        </div>
        <div className="flex items-center gap-1">
          <Button
            variant="outline"
            size="sm"
            className="mr-2"
            disabled={!ready || (groups.length === 0 && stillOpen(earlier).length === 0)}
            onClick={() => void copy()}
          >
            {copied === "done" ? <Check /> : <Copy />}
            {copied === "done" ? "Copied" : copied === "failed" ? "Couldn't copy" : "Copy"}
          </Button>
          <Button variant="outline" size="icon-sm" aria-label="Previous week" onClick={() => onWeekChange(week - 1)}>
            <ChevronLeft />
          </Button>
          <Button variant="outline" size="sm" disabled={week === 0} onClick={() => onWeekChange(0)}>
            This week
          </Button>
          <Button
            variant="outline"
            size="icon-sm"
            aria-label="Next week"
            disabled={week === 0}
            onClick={() => onWeekChange(week + 1)}
          >
            <ChevronRight />
          </Button>
        </div>
      </div>

      {!ready ? (
        <div role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner />
          Reading the week's summaries…
        </div>
      ) : (
        <>
          {loaded.failed > 0 && (
            <p role="alert" className="text-sm text-destructive">
              Couldn't read {loaded.failed === 1 ? "a summary" : `${loaded.failed} summaries`}, so decisions may be
              missing.
            </p>
          )}

          {inWeek.length === 0 ? (
            <EmptyState title="No meetings this week" description="Use the arrows to look at another week." />
          ) : (
            groups.length === 0 && (
              <EmptyState
                title="No decisions or to-dos"
                description="They are collected from the summaries of the week's meetings."
              />
            )
          )}

          {groups.map((group) => (
            <section
              key={group.id ?? "unassigned"}
              aria-label={group.name}
              className="flex flex-col gap-3 rounded-2xl bg-card p-4 ring-1 ring-foreground/10"
            >
              <h2 className="text-sm font-bold">{group.name}</h2>
              {group.decided.length > 0 && (
                <div className="flex flex-col gap-2">
                  <Heading>Decisions</Heading>
                  {group.decided.map(({ meeting, decisions }) => (
                    <div key={meeting.id} className="text-sm leading-relaxed">
                      <ul className="flex list-disc flex-col gap-1 pl-4 marker:text-muted-foreground">
                        {decisions.map((decision, i) => (
                          <li key={i}>{decision}</li>
                        ))}
                      </ul>
                      <button
                        onClick={() => onOpenMeeting(meeting.id)}
                        className="pl-4 text-left text-xs text-muted-foreground hover:text-foreground hover:underline"
                      >
                        {meeting.name} · {formatDay(meeting.created_at)}
                      </button>
                    </div>
                  ))}
                </div>
              )}
              {group.todos.length > 0 && (
                <div>
                  <Heading>Open to-dos</Heading>
                  {stillOpen(group.todos).length === 0 && (
                    <p className="py-1 text-sm text-muted-foreground">All done.</p>
                  )}
                  {todoList(group.todos, TODOS_SHOWN)}
                </div>
              )}
            </section>
          ))}

          {earlier.length > 0 && (
            <section
              key={week}
              aria-label="Still open from earlier"
              className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10"
            >
              <h2 className="text-sm font-bold">Still open from earlier</h2>
              {stillOpen(earlier).length === 0 && <p className="py-1 text-sm text-muted-foreground">All done.</p>}
              {/* Newest first. */}
              {todoList(earlier, EARLIER_SHOWN)}
            </section>
          )}

          {unsummarized.length > 0 && (
            <p className="text-xs text-muted-foreground">
              Not in this recap, with no summary yet:{" "}
              {unsummarized.map((m, i) => (
                <span key={m.id}>
                  {i > 0 && ", "}
                  <button onClick={() => onOpenMeeting(m.id)} className="underline hover:text-foreground">
                    {m.name}
                  </button>
                </span>
              ))}
            </p>
          )}
        </>
      )}
    </div>
  );
}

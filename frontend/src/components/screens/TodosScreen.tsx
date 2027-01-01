import { useEffect, useMemo, useState } from "react";
import { ArrowUpRight, Check, RotateCcw, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { EmptyState } from "@/components/common";
import { DueDate } from "@/components/DueDate";
import { OwnerPicker } from "@/components/OwnerPicker";
import { formatDayTime } from "@/lib/dates";
import { byDue } from "@/lib/todos";
import { cn } from "@/lib/utils";
import type { RecordingMeta, Todo } from "@/lib/api";
import type { Project } from "@/lib/projects";

type NewStatus = "open" | "done" | "deleted";

interface Props {
  todos: Todo[] | null;
  recordings: RecordingMeta[];
  projects: Project[];
  /** Meeting id -> project id. */
  assignments: Record<string, string>;
  onSetStatus: (ids: string[], status: NewStatus) => Promise<void>;
  onOpenMeeting: (todo: Todo) => void;
}

const DID: Record<NewStatus, string> = { open: "restored", done: "marked done", deleted: "deleted" };
const HISTORY_LABEL: Record<Todo["status"], string> = {
  open: "",
  done: "Done",
  deleted: "Deleted",
  replaced: "Left out of the new summary",
};
const UNDO_MS = 10_000;

const count = (n: number) => `${n} to-do${n === 1 ? "" : "s"}`;

/** Selects one to-do, or every to-do of a group. */
function SelectBox({
  ids,
  selected,
  onChange,
  label,
}: {
  ids: string[];
  selected: Set<string>;
  onChange: (ids: string[], on: boolean) => void;
  label: string;
}) {
  const chosen = ids.filter((id) => selected.has(id)).length;
  const all = chosen === ids.length;
  return (
    <input
      type="checkbox"
      aria-label={label}
      checked={all}
      ref={(el) => {
        if (el) el.indeterminate = chosen > 0 && !all;
      }}
      onChange={() => onChange(ids, !all)}
      className="size-4 shrink-0 cursor-pointer accent-brand"
    />
  );
}

function Details({ todo }: { todo: Todo }) {
  return (
    <span className="text-xs text-muted-foreground">
      <OwnerPicker todo={todo} owner={todo.owner} />
      {" · "}
      <DueDate todo={todo} />
    </span>
  );
}

export function TodosScreen({ todos, recordings, projects, assignments, onSetStatus, onOpenMeeting }: Props) {
  const [tab, setTab] = useState<"open" | "history">("open");
  const [byDate, setByDate] = useState(false);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [undo, setUndo] = useState<{ ids: string[]; text: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!undo) return;
    const timer = setTimeout(() => setUndo(null), UNDO_MS);
    return () => clearTimeout(timer);
  }, [undo]);

  const meetings = useMemo(() => new Map(recordings.map((r) => [r.id, r])), [recordings]);
  const open = useMemo(() => todos?.filter((t) => t.status === "open") ?? [], [todos]);
  const history = useMemo(
    () =>
      (todos ?? [])
        .filter((t) => t.status !== "open")
        .sort((a, b) => (b.changed_at ?? "").localeCompare(a.changed_at ?? "")),
    [todos],
  );

  const groups = useMemo(() => {
    const projectOf = (t: Todo) => projects.find((p) => p.id === assignments[t.recording_id])?.id ?? null;
    return [...projects, { id: null, name: "Unassigned" }]
      .map((project) => {
        const items = open.filter((t) => projectOf(t) === project.id);
        const meetingIds = [...new Set(items.map((t) => t.recording_id))];
        return {
          ...project,
          ids: items.map((t) => t.id),
          meetings: meetingIds.map((id) => ({ id, todos: items.filter((t) => t.recording_id === id) })),
        };
      })
      .filter((g) => g.ids.length > 0);
  }, [open, projects, assignments]);

  if (todos === null) return null;

  const shown = tab === "open" ? open : history;
  // Leaves out any that changed elsewhere since they were selected.
  const chosen = shown.filter((t) => selected.has(t.id)).map((t) => t.id);

  const select = (ids: string[], on: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      for (const id of ids) {
        if (on) next.add(id);
        else next.delete(id);
      }
      return next;
    });

  const apply = async (ids: string[], status: NewStatus) => {
    setError(null);
    try {
      await onSetStatus(ids, status);
      select(ids, false);
      setUndo(status === "open" ? null : { ids, text: `${count(ids.length)} ${DID[status]}` });
    } catch (e) {
      setError(`That didn't work. ${e instanceof Error ? e.message : e}`);
    }
  };

  const meetingName = (id: string) => meetings.get(id)?.name ?? "Meeting";
  const projectName = (id: string) => projects.find((p) => p.id === assignments[id])?.name ?? "Unassigned";

  const row = (todo: Todo, from?: string) => (
    <li key={todo.id} className={cn("flex items-center gap-3 px-4 py-2", selected.has(todo.id) && "bg-brand-soft")}>
      <SelectBox ids={[todo.id]} selected={selected} onChange={select} label={`Select: ${todo.task}`} />
      <div className="flex min-w-0 flex-1 flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 text-sm">
        <span className="min-w-0 flex-1 basis-60">
          {todo.task}
          {from && <span className="block text-xs text-muted-foreground">{from}</span>}
        </span>
        <Details todo={todo} />
      </div>
      <div className="flex shrink-0 text-muted-foreground">
        <Button
          variant="ghost"
          size="icon-sm"
          title="Show in meeting"
          aria-label={`Show in meeting: ${todo.task}`}
          onClick={() => onOpenMeeting(todo)}
        >
          <ArrowUpRight />
        </Button>
        <Button
          variant="ghost"
          size="icon-sm"
          title="Mark done"
          aria-label={`Mark done: ${todo.task}`}
          onClick={() => apply([todo.id], "done")}
        >
          <Check />
        </Button>
        <Button
          variant="ghost"
          size="icon-sm"
          title="Delete"
          aria-label={`Delete: ${todo.task}`}
          onClick={() => apply([todo.id], "deleted")}
        >
          <Trash2 />
        </Button>
      </div>
    </li>
  );

  return (
    <div className="flex flex-col gap-3 pb-16">
      <div>
        <h1 className="text-xl font-bold">To-dos</h1>
        <p className="text-sm text-muted-foreground">Collected from the summaries of all your meetings</p>
      </div>

      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}

      <Tabs
        value={tab}
        onValueChange={(v) => {
          setTab(v as "open" | "history");
          setSelected(new Set());
        }}
      >
        <div className="flex min-h-8 flex-wrap items-center gap-x-4 gap-y-2">
          <TabsList>
            <TabsTrigger value="open">Open ({open.length})</TabsTrigger>
            <TabsTrigger value="history">History ({history.length})</TabsTrigger>
          </TabsList>
          {shown.length > 0 && (
            <label className="flex cursor-pointer items-center gap-2 text-sm">
              <SelectBox ids={shown.map((t) => t.id)} selected={selected} onChange={select} label="Select all" />
              Select all
            </label>
          )}
          {tab === "open" && open.length > 0 && (
            <div role="group" aria-label="Order" className="ml-auto flex gap-1">
              {[false, true].map((dated) => (
                <Button
                  key={String(dated)}
                  size="sm"
                  variant={byDate === dated ? "secondary" : "ghost"}
                  aria-pressed={byDate === dated}
                  onClick={() => setByDate(dated)}
                >
                  {dated ? "By due date" : "By meeting"}
                </Button>
              ))}
            </div>
          )}
        </div>

        <TabsContent value="open" className="flex flex-col gap-5 pt-2">
          {groups.length === 0 && (
            <EmptyState
              title="Nothing to do"
              description={
                history.length > 0
                  ? "To-dos you checked off or deleted are in History."
                  : "When a meeting is summarized, its to-dos show up here."
              }
            />
          )}
          {byDate && open.length > 0 && (
            <ul className="divide-y divide-hairline overflow-hidden rounded-2xl bg-card ring-1 ring-foreground/10">
              {[...open].sort(byDue).map((todo) => row(todo, meetingName(todo.recording_id)))}
            </ul>
          )}
          {!byDate && groups.map((group) => (
            <section key={group.id ?? "unassigned"} aria-label={group.name}>
              <div className="mb-2 flex items-center gap-3 px-4">
                <SelectBox ids={group.ids} selected={selected} onChange={select} label={`Select all in ${group.name}`} />
                <h2 className="text-sm font-bold">{group.name}</h2>
                <span className="text-xs text-muted-foreground">{group.ids.length}</span>
              </div>
              <div className="flex flex-col gap-2">
                {group.meetings.map((meeting) => {
                  const recording = meetings.get(meeting.id);
                  return (
                    <div key={meeting.id} className="overflow-hidden rounded-2xl bg-card ring-1 ring-foreground/10">
                      <div className="flex items-center gap-3 border-b border-hairline px-4 py-2 text-xs text-muted-foreground">
                        <SelectBox
                          ids={meeting.todos.map((t) => t.id)}
                          selected={selected}
                          onChange={select}
                          label={`Select all from ${meetingName(meeting.id)}`}
                        />
                        <button
                          onClick={() => onOpenMeeting(meeting.todos[0])}
                          className="min-w-0 truncate font-semibold hover:text-foreground hover:underline"
                        >
                          {meetingName(meeting.id)}
                        </button>
                        {recording && <span className="shrink-0">{formatDayTime(recording.created_at)}</span>}
                      </div>
                      <ul className="divide-y divide-hairline">
                        {meeting.todos.map((todo) => row(todo))}
                      </ul>
                    </div>
                  );
                })}
              </div>
            </section>
          ))}
        </TabsContent>

        <TabsContent value="history" className="pt-2">
          {history.length === 0 ? (
            <EmptyState title="No history yet" description="To-dos you check off or delete are kept here, so you can restore them." />
          ) : (
            <ul className="divide-y divide-hairline overflow-hidden rounded-2xl bg-card ring-1 ring-foreground/10">
              {history.map((todo) => (
                <li
                  key={todo.id}
                  className={cn("flex items-center gap-3 px-4 py-2", selected.has(todo.id) && "bg-brand-soft")}
                >
                  <SelectBox ids={[todo.id]} selected={selected} onChange={select} label={`Select: ${todo.task}`} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5 text-sm">
                      <span className={cn("min-w-0 flex-1 basis-60", todo.status === "done" && "line-through")}>{todo.task}</span>
                      <Details todo={todo} />
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {HISTORY_LABEL[todo.status]}
                      {todo.changed_at && ` ${formatDayTime(todo.changed_at)}`} · {projectName(todo.recording_id)} /{" "}
                      <button onClick={() => onOpenMeeting(todo)} className="hover:text-foreground hover:underline">
                        {meetingName(todo.recording_id)}
                      </button>
                    </p>
                  </div>
                  <Button variant="ghost" size="sm" aria-label={`Restore: ${todo.task}`} onClick={() => apply([todo.id], "open")}>
                    <RotateCcw />
                    Restore
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </TabsContent>
      </Tabs>

      {/* Stays in reach while a long list scrolls. */}
      <div role="status" className="pointer-events-none sticky bottom-0 z-10 flex justify-center">
        {chosen.length > 0 ? (
          <div className="pointer-events-auto flex items-center gap-2 rounded-xl bg-popover p-2 pl-4 text-sm shadow-lg ring-1 ring-foreground/10">
            <span className="mr-2 font-semibold">{chosen.length} selected</span>
            {tab === "open" ? (
              <>
                <Button size="sm" onClick={() => apply(chosen, "done")} className="bg-brand text-brand-foreground hover:bg-brand/90">
                  <Check />
                  Mark done
                </Button>
                <Button size="sm" variant="destructive" onClick={() => apply(chosen, "deleted")}>
                  <Trash2 />
                  Delete
                </Button>
              </>
            ) : (
              <Button size="sm" onClick={() => apply(chosen, "open")} className="bg-brand text-brand-foreground hover:bg-brand/90">
                <RotateCcw />
                Restore
              </Button>
            )}
            <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())}>
              Clear selection
            </Button>
          </div>
        ) : (
          undo && (
            <div className="pointer-events-auto flex items-center gap-2 rounded-xl bg-popover p-2 pl-4 text-sm shadow-lg ring-1 ring-foreground/10">
              <span>{undo.text}</span>
              <Button size="sm" variant="ghost" className="text-brand" onClick={() => apply(undo.ids, "open")}>
                Undo
              </Button>
            </div>
          )
        )}
      </div>
    </div>
  );
}

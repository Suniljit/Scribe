import { useEffect, useRef, useState, type ReactNode } from "react";
import { Pencil, Plus, Quote } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { DueDate } from "@/components/DueDate";
import { OwnerPicker } from "@/components/OwnerPicker";
import { SummarySources, type SourceControls } from "@/components/SummarySources";
import { cn } from "@/lib/utils";
import type { SummarySection, Todo } from "@/lib/api";

type SummaryTodo = SummarySection["todos"][number];

/** What is being edited. `from` is the section when editing began, so a change meanwhile isn't overwritten. */
type Edit = { from: SummarySection } & (
  | { kind: "text"; draft: string }
  // `index` is null for a line being added.
  | { kind: "item"; index: number | null; draft: string }
  | { kind: "todo"; index: number | null; draft: { task: string; owner: string; due: string } }
);

export interface SectionChange {
  section: SummarySection;
  /** For each to-do, its place before the change, or null for a new one. */
  todoOrigins: (number | null)[];
}

interface Props {
  recordingId: string;
  section: SummarySection;
  /** This meeting's to-dos, for what the user did to each. */
  todos: Todo[];
  /** The place of this section's first to-do among all of the summary's. */
  firstPosition: number;
  highlightedTodoId: string | null;
  sources: SourceControls;
  onTick: (id: string, done: boolean) => void;
  /** Rejects with the reason if the change couldn't be saved. */
  onSave: (from: SummarySection, change: SectionChange) => Promise<void>;
}

function Editor({
  saving,
  error,
  canSave,
  onSave,
  onCancel,
  onDelete,
  children,
}: {
  saving: boolean;
  error: string | null;
  canSave: boolean;
  onSave: () => void;
  onCancel: () => void;
  onDelete?: () => void;
  children: ReactNode;
}) {
  return (
    <div
      className="flex flex-col gap-1.5 py-1"
      onKeyDown={(e) => {
        if (e.key === "Escape") onCancel();
        // Not while an input method is still composing a character.
        if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && !(e.target instanceof HTMLButtonElement)) {
          e.preventDefault();
          if (canSave) onSave();
        }
      }}
    >
      {children}
      {error && (
        <p role="alert" className="text-xs text-destructive">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <Button size="xs" onClick={onSave} disabled={saving || !canSave}>
          Save
        </Button>
        <Button size="xs" variant="ghost" onClick={onCancel} disabled={saving}>
          Cancel
        </Button>
        {onDelete && (
          <Button size="xs" variant="ghost" className="ml-auto text-destructive" onClick={onDelete} disabled={saving}>
            Delete
          </Button>
        )}
      </div>
    </div>
  );
}

/** A line of a list or a to-do. Clicking its words shows where they came from. */
function Line({
  recordingId,
  text,
  sources,
  onEdit,
  lead,
  meta,
  struck,
  highlighted,
}: {
  recordingId: string;
  text: string;
  sources: SourceControls;
  onEdit: () => void;
  lead: ReactNode;
  meta?: ReactNode;
  struck?: boolean;
  highlighted?: boolean;
}) {
  const [showSources, setShowSources] = useState(false);
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (highlighted) ref.current?.scrollIntoView({ block: "center" });
  }, [highlighted]);

  return (
    <li
      ref={ref}
      aria-current={highlighted || undefined}
      className={cn("group py-1.5", highlighted && "-mx-2 rounded-lg bg-brand-soft px-2")}
    >
      <div className="flex items-start gap-2">
        {lead}
        <div className="flex min-w-0 flex-1 flex-wrap items-baseline justify-between gap-x-4 gap-y-0.5">
          <button
            type="button"
            aria-expanded={showSources}
            title="Show where this was said"
            onClick={() => setShowSources((v) => !v)}
            className={cn(
              "min-w-0 flex-1 basis-60 rounded text-left outline-none select-text hover:underline hover:decoration-dotted hover:underline-offset-4 focus-visible:ring-2 focus-visible:ring-ring",
              struck && "text-muted-foreground line-through",
            )}
          >
            {text}
          </button>
          {meta}
        </div>
        <div className="flex shrink-0 opacity-0 group-focus-within:opacity-100 group-hover:opacity-100">
          <Button
            variant="ghost"
            size="icon-xs"
            title="Show where this was said"
            aria-label={`Show where this was said: ${text}`}
            onClick={() => setShowSources((v) => !v)}
          >
            <Quote />
          </Button>
          <Button variant="ghost" size="icon-xs" title="Edit" aria-label={`Edit: ${text}`} onClick={onEdit}>
            <Pencil />
          </Button>
        </div>
      </div>
      {showSources && <SummarySources recordingId={recordingId} text={text} {...sources} />}
    </li>
  );
}

export function SummarySectionCard({
  recordingId,
  section,
  todos,
  firstPosition,
  highlightedTodoId,
  sources,
  onTick,
  onSave,
}: Props) {
  const [edit, setEdit] = useState<Edit | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const begin = (next: Edit) => {
    // The save in progress closes the editor when it finishes.
    if (saving) return;
    setError(null);
    setEdit(next);
  };
  const cancel = () => setEdit(null);

  const commit = async (from: SummarySection, change: SectionChange) => {
    if (saving) return;
    setSaving(true);
    setError(null);
    try {
      await onSave(from, change);
      setEdit(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
    setSaving(false);
  };

  const origins = (from: SummarySection) => from.todos.map((_, i): number | null => i);

  /** The edited section with `draft` in place, or removed when it is null. */
  const save = (current: Edit, remove = false) => {
    const { from } = current;
    let next = from;
    let todoOrigins = origins(from);
    if (current.kind === "text") {
      next = { ...from, text: current.draft };
    } else if (current.kind === "item") {
      const items: (string | null)[] = [...from.items];
      if (current.index === null) items.push(current.draft);
      else items[current.index] = remove ? null : current.draft;
      next = { ...from, items: items.filter((item): item is string => item !== null) };
    } else {
      const { task, owner, due } = current.draft;
      const todo: SummaryTodo = { task, owner: owner || null, due: due || null };
      const list = [...from.todos];
      if (current.index === null) {
        list.push(todo);
        todoOrigins.push(null);
      } else if (remove) {
        list.splice(current.index, 1);
        todoOrigins.splice(current.index, 1);
      } else {
        list[current.index] = todo;
      }
      next = { ...from, todos: list };
    }
    // A line emptied out is a line deleted.
    todoOrigins = todoOrigins.filter((_, i) => next.todos[i]?.task.trim());
    next = { ...next, todos: next.todos.filter((t) => t.task.trim()) };
    void commit(from, { section: next, todoOrigins });
  };

  const textEditor = (current: Extract<Edit, { kind: "text" | "item" }>, label: string) => (
    <Editor
      saving={saving}
      error={error}
      canSave={current.kind === "text" || !!current.draft.trim()}
      onSave={() => save(current)}
      onCancel={cancel}
      onDelete={current.kind === "item" && current.index !== null ? () => save(current, true) : undefined}
    >
      <Textarea
        autoFocus
        aria-label={label}
        value={current.draft}
        disabled={saving}
        onChange={(e) => setEdit({ ...current, draft: e.target.value })}
      />
    </Editor>
  );

  const todoEditor = (current: Extract<Edit, { kind: "todo" }>) => {
    const change = (field: "task" | "owner" | "due", value: string) =>
      setEdit({ ...current, draft: { ...current.draft, [field]: value } });
    return (
      <Editor
        saving={saving}
        error={error}
        canSave={!!current.draft.task.trim()}
        onSave={() => save(current)}
        onCancel={cancel}
        onDelete={current.index !== null ? () => save(current, true) : undefined}
      >
        <Textarea
          autoFocus
          aria-label="To-do"
          placeholder="What needs doing"
          value={current.draft.task}
          disabled={saving}
          onChange={(e) => change("task", e.target.value)}
        />
        <div className="flex gap-2">
          <Input aria-label="Owner" placeholder="Owner" value={current.draft.owner} disabled={saving} onChange={(e) => change("owner", e.target.value)} />
          <Input aria-label="Due" placeholder="Due" value={current.draft.due} disabled={saving} onChange={(e) => change("due", e.target.value)} />
        </div>
      </Editor>
    );
  };

  const isTodos = section.kind === "todos";
  const empty = !section.text && section.items.length + section.todos.length === 0;
  if (empty && !section.always_show) return null;

  return (
    <section id={isTodos ? "summary-todos" : undefined} className="rounded-2xl bg-card p-4 ring-1 ring-foreground/10">
      <h2 className="mb-1.5 text-[11px] font-bold uppercase tracking-wide text-muted-foreground">{section.title}</h2>
      <div className="flex flex-col gap-2 text-sm leading-relaxed">
        {empty && !edit && <p className="text-muted-foreground">None recorded.</p>}

        {edit?.kind === "text"
          ? textEditor(edit, section.title)
          : (section.text || section.kind === "text") && (
              <div className="group flex items-start gap-2">
                <p className="min-w-0 flex-1 whitespace-pre-line">{section.text}</p>
                <Button
                  variant="ghost"
                  size="icon-xs"
                  className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
                  title="Edit"
                  aria-label={`Edit ${section.title}`}
                  onClick={() => begin({ kind: "text", from: section, draft: section.text })}
                >
                  <Pencil />
                </Button>
              </div>
            )}

        {/* A pasted summary can have both paragraphs and a list under one heading. */}
        {!isTodos && (section.items.length > 0 || edit?.kind === "item") && (
          <ul className="flex flex-col">
            {section.items.map((item, i) =>
              edit?.kind === "item" && edit.index === i ? (
                <li key={i}>{textEditor(edit, section.title)}</li>
              ) : (
                <Line
                  key={`${i}-${item}`}
                  recordingId={recordingId}
                  text={item}
                  sources={sources}
                  onEdit={() => begin({ kind: "item", from: section, index: i, draft: item })}
                  lead={<span aria-hidden className="mt-[0.6em] size-1 shrink-0 rounded-full bg-muted-foreground" />}
                />
              ),
            )}
            {edit?.kind === "item" && edit.index === null && <li>{textEditor(edit, section.title)}</li>}
          </ul>
        )}

        {isTodos && (section.todos.length > 0 || edit?.kind === "todo") && (
          <ul className="flex flex-col divide-y divide-hairline">
            {section.todos.map((todo, i) => {
              if (edit?.kind === "todo" && edit.index === i) return <li key={i}>{todoEditor(edit)}</li>;
              const state = todos.find((t) => t.position === firstPosition + i);
              const done = state?.status === "done";
              return (
                <Line
                  key={`${i}-${todo.task}`}
                  recordingId={recordingId}
                  text={todo.task}
                  sources={sources}
                  struck={done}
                  highlighted={!!state && state.id === highlightedTodoId}
                  onEdit={() =>
                    begin({
                      kind: "todo",
                      from: section,
                      index: i,
                      draft: { task: todo.task, owner: todo.owner ?? "", due: todo.due ?? "" },
                    })
                  }
                  lead={
                    <input
                      type="checkbox"
                      className="mt-1 size-3.5 shrink-0 accent-brand"
                      aria-label={`Done: ${todo.task}`}
                      checked={done}
                      disabled={!state || state.status === "deleted"}
                      onChange={(e) => state && onTick(state.id, e.target.checked)}
                    />
                  }
                  meta={
                    <span className="text-xs text-muted-foreground">
                      {state ? (
                        <OwnerPicker todo={state} owner={todo.owner} />
                      ) : (
                        <span className={todo.owner ? "font-semibold text-foreground" : "italic"}>{todo.owner ?? "No owner"}</span>
                      )}
                      {state ? (
                        <>
                          {" · "}
                          <DueDate todo={state} />
                        </>
                      ) : (
                        todo.due && ` · ${todo.due}`
                      )}
                      {state?.status === "deleted" && " · Deleted from To-dos"}
                    </span>
                  }
                />
              );
            })}
            {edit?.kind === "todo" && edit.index === null && <li>{todoEditor(edit)}</li>}
          </ul>
        )}

        {section.kind !== "text" && !edit && (
          <Button
            variant="ghost"
            size="xs"
            className="w-fit text-muted-foreground"
            onClick={() =>
              begin(
                isTodos
                  ? { kind: "todo", from: section, index: null, draft: { task: "", owner: "", due: "" } }
                  : { kind: "item", from: section, index: null, draft: "" },
              )
            }
          >
            <Plus />
            {isTodos ? "Add a to-do" : "Add"}
          </Button>
        )}
      </div>
    </section>
  );
}

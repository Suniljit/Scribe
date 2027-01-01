import { useEffect, useState } from "react";
import { DueDate } from "@/components/DueDate";
import { OwnerPicker } from "@/components/OwnerPicker";
import { Button } from "@/components/ui/button";
import type { Todo } from "@/lib/api";
import { byDue } from "@/lib/todos";

const UNDO_MS = 10_000;

interface Props {
  /** Only open ones. */
  todos: Todo[];
  /** How many to show before "Show all". */
  limit: number;
  /** Names the meeting a to-do came from, where that isn't clear without it. */
  meetingName?: (todo: Todo) => string | undefined;
  onSetStatus: (ids: string[], status: "open" | "done") => Promise<void>;
  onOpen: (todo: Todo) => void;
}

/** Open to-dos that can be checked off where they are shown. The To-dos page does
 * the rest. */
export function OpenTodoList({ todos, limit, meetingName, onSetStatus, onOpen }: Props) {
  const [all, setAll] = useState(false);
  const [done, setDone] = useState<Todo | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!done) return;
    const timer = setTimeout(() => setDone(null), UNDO_MS);
    return () => clearTimeout(timer);
  }, [done]);

  const apply = async (todo: Todo, status: "open" | "done") => {
    setError(null);
    try {
      await onSetStatus([todo.id], status);
      setDone(status === "done" ? todo : null);
    } catch (e) {
      setError(`That didn't work. ${e instanceof Error ? e.message : e}`);
    }
  };

  const sorted = [...todos].sort(byDue);
  const shown = all ? sorted : sorted.slice(0, limit);

  return (
    <div>
      {shown.length > 0 && (
        <ul className="divide-y divide-hairline text-sm">
          {shown.map((todo) => (
            <li key={todo.id} className="flex items-start gap-3 py-2">
              <input
                type="checkbox"
                checked={false}
                onChange={() => void apply(todo, "done")}
                aria-label={`Mark done: ${todo.task}`}
                className="mt-0.5 size-4 shrink-0 cursor-pointer accent-brand"
              />
              <div className="min-w-0 flex-1">
                <button onClick={() => onOpen(todo)} className="block w-full text-left hover:underline">
                  {todo.task}
                </button>
                <div className="text-xs text-muted-foreground">
                  <OwnerPicker todo={todo} owner={todo.owner} />
                  {" · "}
                  <DueDate todo={todo} />
                  {meetingName?.(todo) && ` · ${meetingName(todo)}`}
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
      {todos.length > limit && (
        <Button variant="ghost" size="sm" onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show all ${todos.length}`}
        </Button>
      )}
      {done && (
        <p role="status" className="flex items-center gap-2 text-xs text-muted-foreground">
          <span className="min-w-0 truncate">Marked done: {done.task}</span>
          <Button size="sm" variant="ghost" className="text-brand" onClick={() => void apply(done, "open")}>
            Undo
          </Button>
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

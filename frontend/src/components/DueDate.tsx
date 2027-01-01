import { useContext, useState } from "react";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import type { Todo } from "@/lib/api";
import { formatDue, isPast } from "@/lib/dates";
import { OwnerContext } from "@/lib/owners";
import { cn } from "@/lib/utils";

/** When a to-do is due, as a button that changes it. */
export function DueDate({ todo }: { todo: Todo }) {
  const actions = useContext(OwnerContext);
  const [draft, setDraft] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const overdue = todo.status === "open" && !!todo.due_date && isPast(todo.due_date);
  // Words that don't give a date are shown as they were said.
  const text = todo.due_date ? formatDue(todo.due_date).replace(/^(Today|Tomorrow)$/, (word) => word.toLowerCase()) : todo.due;
  const label = (
    <span className={cn(!text && "italic", overdue && "font-semibold text-destructive")}>
      {overdue ? `Overdue: ${text}` : text ? `Due ${text}` : "No date"}
    </span>
  );
  if (!actions) return text ? label : null;

  const save = async (due: string | null) => {
    setSaving(true);
    setError(null);
    try {
      await actions.setDue(todo.id, due);
      setDraft(null);
    } catch (e) {
      setError(`That didn't work. ${e instanceof Error ? e.message : e}`);
    }
    setSaving(false);
  };

  return (
    <>
      <button
        type="button"
        title={todo.due && todo.due !== todo.due_date ? `Said in the meeting: ${todo.due}` : "Change the due date"}
        aria-label={`Due date of ${todo.task}: ${text ?? "none"}`}
        onClick={() => {
          setError(null);
          setDraft(todo.due_date ?? "");
        }}
        className="rounded outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
      >
        {label}
      </button>
      <Dialog open={draft !== null} onOpenChange={(open) => !open && setDraft(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>When is it due?</DialogTitle>
            <DialogDescription>
              {todo.task}
              {todo.due && todo.due !== todo.due_date && ` (said in the meeting: “${todo.due}”)`}
            </DialogDescription>
          </DialogHeader>
          <Input
            type="date"
            autoFocus
            aria-label="Due date"
            value={draft ?? ""}
            disabled={saving}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && draft) void save(draft);
            }}
          />
          {error && (
            <p role="alert" className="text-xs text-destructive">
              {error}
            </p>
          )}
          <DialogFooter>
            {(todo.due || todo.due_date) && (
              <Button variant="ghost" className="mr-auto" onClick={() => void save(null)} disabled={saving}>
                No date
              </Button>
            )}
            <Button variant="ghost" onClick={() => setDraft(null)} disabled={saving}>
              Cancel
            </Button>
            <Button onClick={() => draft && void save(draft)} disabled={saving || !draft}>
              Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

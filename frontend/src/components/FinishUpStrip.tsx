import { useState, type ReactNode } from "react";
import { Check } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import type { SummaryJob, Todo } from "@/lib/api";
import type { Project } from "@/lib/projects";

interface Props {
  /** How many speakers still have a number, or null if lines have no speakers. */
  unnamedCount: number | null;
  projects: Project[];
  currentProjectId: string | null;
  summaryJob: SummaryJob | undefined;
  todos: Todo[];
  busy: boolean;
  onNameSpeakers: () => void;
  onAssign: (projectId: string) => void;
  onShowSummary: () => void;
  onShowTodos: () => void;
  onDone: () => void;
}

function Step({ done, label, children }: { done: boolean; label: string; children?: ReactNode }) {
  return (
    <li className="flex items-center gap-1.5 text-xs">
      <span
        aria-hidden
        className={
          done
            ? "flex size-4 items-center justify-center rounded-full bg-brand text-brand-foreground"
            : "size-4 rounded-full border border-muted-foreground/50"
        }
      >
        {done && <Check className="size-3" />}
      </span>
      <span className={done ? "text-muted-foreground" : undefined}>{label}</span>
      {children}
    </li>
  );
}

/** What is left to do with a meeting that just ended, in one place. */
export function FinishUpStrip({
  unnamedCount,
  projects,
  currentProjectId,
  summaryJob,
  todos,
  busy,
  onNameSpeakers,
  onAssign,
  onShowSummary,
  onShowTodos,
  onDone,
}: Props) {
  const [checked, setChecked] = useState(false);
  const project = projects.find((p) => p.id === currentProjectId);
  // Only those the current summary lists.
  const open = todos.filter((t) => t.status === "open" && t.position !== null).length;

  return (
    <section aria-label="Finish up" className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl bg-brand-soft px-3 py-1.5">
      <h2 className="text-xs font-bold">Finish up</h2>
      <ul className="flex min-w-0 flex-1 flex-wrap items-center gap-x-4 gap-y-1">
        {unnamedCount !== null && (
          <Step
            done={unnamedCount === 0}
            label={unnamedCount === 0 ? "Speakers named" : `${unnamedCount} unnamed speaker${unnamedCount === 1 ? "" : "s"}`}
          >
            {unnamedCount > 0 && (
              <Button variant="outline" size="xs" disabled={busy} onClick={onNameSpeakers}>
                Name speakers
              </Button>
            )}
          </Step>
        )}
        {projects.length > 0 && (
          <Step done={!!project} label={project ? project.name : "No project"}>
            {!project && (
              <DropdownMenu>
                <DropdownMenuTrigger render={<Button variant="outline" size="xs" />}>Pick project</DropdownMenuTrigger>
                <DropdownMenuContent className="w-auto min-w-44">
                  {projects.map((p) => (
                    <DropdownMenuItem key={p.id} onClick={() => onAssign(p.id)}>
                      {p.name}
                    </DropdownMenuItem>
                  ))}
                </DropdownMenuContent>
              </DropdownMenu>
            )}
          </Step>
        )}
        {summaryJob?.status === "running" ? (
          <Step done={false} label="To-dos: writing the summary…" />
        ) : !summaryJob?.has_summary ? (
          <Step done={false} label="To-dos: no summary yet">
            <Button variant="outline" size="xs" onClick={onShowSummary}>
              Open summary
            </Button>
          </Step>
        ) : (
          <Step done={open === 0 || checked} label={open === 0 ? "No open to-dos" : `${open} open to-do${open === 1 ? "" : "s"}`}>
            {open > 0 && (
              <Button
                variant="outline"
                size="xs"
                onClick={() => {
                  setChecked(true);
                  onShowTodos();
                }}
              >
                Check to-dos
              </Button>
            )}
          </Step>
        )}
      </ul>
      <Button size="xs" variant="ghost" title="Close this strip for this meeting" onClick={onDone}>
        Done
      </Button>
    </section>
  );
}

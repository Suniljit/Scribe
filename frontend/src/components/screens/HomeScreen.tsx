import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/common";
import { AttentionList } from "@/components/AttentionList";
import { OpenTodoList } from "@/components/OpenTodoList";
import { MeetingRow, type MeetingRowActions } from "@/components/MeetingRow";
import { formatDayTime, formatDuration } from "@/lib/dates";
import { useAttention, type Attention } from "@/lib/attention";
import type { RecordingListItem, Todo } from "@/lib/api";

const RECENT_COUNT = 5;
const TODO_COUNT = 5;

interface Props extends MeetingRowActions {
  /** Newest first. */
  meetings: RecordingListItem[];
  /** Meeting id to project id. */
  assignments: Record<string, string>;
  meetingCount: (projectId: string) => number;
  unassignedCount: number;
  onOpenProject: (id: string) => void;
  onOpenAll?: () => void;
  onOpenUnassigned: () => void;
  onNewProject: () => void;
  /** Every to-do, of any status. */
  todos: Todo[];
  onSetTodoStatus: (ids: string[], status: "open" | "done") => Promise<void>;
  onOpenTodo: (todo: Todo) => void;
  onOpenTodos: () => void;
  dismissed: string[];
  onDismiss: (keys: string[]) => void;
  onOpenAttention: (item: Attention) => void;
}

export function HomeScreen({
  meetings,
  assignments,
  meetingCount,
  unassignedCount,
  onOpenProject,
  onOpenAll,
  onOpenUnassigned,
  onNewProject,
  todos,
  onSetTodoStatus,
  onOpenTodo,
  onOpenTodos,
  dismissed,
  onDismiss,
  onOpenAttention,
  ...rowActions
}: Props) {
  const { projects, jobs, summaryJobs } = rowActions;
  const attention = useAttention(meetings, jobs, summaryJobs);
  // In the order of their meetings, newest first.
  const openTodos = meetings.flatMap((m) => todos.filter((t) => t.recording_id === m.id && t.status === "open"));
  // Stays while its last one is checked off, so that it can be undone.
  const hasTodos = todos.some((t) => t.status === "open" || t.status === "done");

  const detailsOf = (m: RecordingListItem) => {
    const project = projects.find((p) => p.id === assignments[m.id]);
    return [
      formatDayTime(m.created_at),
      ...(m.duration_seconds === null ? [] : [formatDuration(m.duration_seconds)]),
      ...(project ? [project.name] : []),
    ];
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-bold">Recent meetings</h1>
        {onOpenAll && meetings.length > 0 && (
          <Button variant="outline" size="sm" onClick={onOpenAll}>
            All meetings ({meetings.length})
          </Button>
        )}
      </div>
      {meetings.length === 0 ? (
        <EmptyState title="No meetings yet" description="Use New Recording to capture your first one." />
      ) : (
        <div className="flex flex-col rounded-2xl bg-card ring-1 ring-foreground/10">
          {meetings.slice(0, RECENT_COUNT).map((m) => (
            <MeetingRow key={m.id} meeting={m} details={detailsOf(m)} {...rowActions} />
          ))}
        </div>
      )}

      <AttentionList
        items={attention.filter((item) => !dismissed.includes(item.key))}
        onOpen={onOpenAttention}
        // Also forgets the keys of meetings that are gone, so the list can't grow for good.
        onDismiss={(item) =>
          onDismiss([...dismissed.filter((key) => meetings.some((m) => key.startsWith(`${m.id}:`))), item.key])
        }
      />

      {hasTodos && (
        <section aria-label="Open to-dos" className="flex flex-col gap-2">
          <div className="flex items-center justify-between">
            <h2 className="text-xl font-bold">Open to-dos</h2>
            <Button variant="outline" size="sm" onClick={onOpenTodos}>
              All to-dos ({openTodos.length})
            </Button>
          </div>
          <div className="rounded-2xl bg-card px-4 py-1 ring-1 ring-foreground/10">
            {openTodos.length === 0 && <p className="py-2 text-sm text-muted-foreground">Nothing left to do.</p>}
            <OpenTodoList
              todos={openTodos.slice(0, TODO_COUNT)}
              limit={TODO_COUNT}
              meetingName={(todo) => meetings.find((m) => m.id === todo.recording_id)?.name}
              onSetStatus={onSetTodoStatus}
              onOpen={onOpenTodo}
            />
          </div>
        </section>
      )}

      <div className="mt-2 flex items-center justify-between">
        <h2 className="text-xl font-bold">Projects</h2>
        <Button variant="outline" size="sm" onClick={onNewProject}>
          <Plus className="size-4" />
          New Project
        </Button>
      </div>

      {projects.length === 0 ? (
        <EmptyState
          title="No projects yet"
          description="Use New Project to group related meetings."
        />
      ) : (
        <div className="grid grid-cols-2 gap-3">
          {projects.map((p) => (
            <button
              key={p.id}
              onClick={() => onOpenProject(p.id)}
              className="flex flex-col items-start gap-3 rounded-2xl bg-card p-4 text-left ring-1 ring-foreground/10 transition-shadow hover:shadow-md"
            >
              <div>
                <p className="text-sm font-semibold">{p.name}</p>
                <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">{p.description || "No description"}</p>
              </div>
              <Badge variant="secondary">{meetingCount(p.id)} meetings</Badge>
            </button>
          ))}
        </div>
      )}

      <button
        onClick={onOpenUnassigned}
        className="flex items-center gap-2.5 rounded-2xl bg-card p-4 text-left ring-1 ring-foreground/10 transition-shadow hover:shadow-md"
      >
        <span className="text-sm font-semibold">Unassigned</span>
        <Badge variant="secondary">{unassignedCount}</Badge>
      </button>
    </div>
  );
}

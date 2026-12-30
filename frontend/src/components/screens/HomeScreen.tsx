import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/common";
import { MeetingRow, type MeetingRowActions } from "@/components/MeetingRow";
import { formatDay, formatDuration, formatTimeOfDay } from "@/lib/dates";
import type { RecordingListItem } from "@/lib/api";

const RECENT_COUNT = 5;

interface Props extends MeetingRowActions {
  /** Newest first. */
  meetings: RecordingListItem[];
  /** Meeting id to project id. */
  assignments: Record<string, string>;
  query: string;
  meetingCount: (projectId: string) => number;
  unassignedCount: number;
  onOpenProject: (id: string) => void;
  onOpenUnassigned: () => void;
  onNewProject: () => void;
}

export function HomeScreen({
  meetings,
  assignments,
  query,
  meetingCount,
  unassignedCount,
  onOpenProject,
  onOpenUnassigned,
  onNewProject,
  ...rowActions
}: Props) {
  const { projects } = rowActions;
  const filtered = projects.filter((p) => p.name.toLowerCase().includes(query.toLowerCase()));

  const recent = meetings.filter((m) => m.name.toLowerCase().includes(query.toLowerCase())).slice(0, RECENT_COUNT);

  const detailsOf = (m: RecordingListItem) => {
    const project = projects.find((p) => p.id === assignments[m.id]);
    return [
      `${formatDay(m.created_at)}, ${formatTimeOfDay(m.created_at)}`,
      ...(m.duration_seconds === null ? [] : [formatDuration(m.duration_seconds)]),
      ...(project ? [project.name] : []),
    ];
  };

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-bold">Recent meetings</h1>
      {meetings.length === 0 ? (
        <EmptyState title="No meetings yet" description="Use New Recording to capture your first one." />
      ) : recent.length === 0 ? (
        <p className="text-sm text-muted-foreground">No meetings match “{query}”.</p>
      ) : (
        <div className="flex flex-col rounded-2xl bg-card ring-1 ring-foreground/10">
          {recent.map((m) => (
            <MeetingRow key={m.id} meeting={m} details={detailsOf(m)} {...rowActions} />
          ))}
        </div>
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
      ) : filtered.length === 0 ? (
        <p className="text-sm text-muted-foreground">No projects match “{query}”.</p>
      ) : (
        <div className="grid grid-cols-2 gap-3">
          {filtered.map((p) => (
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

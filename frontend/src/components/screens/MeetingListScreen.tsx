import type { ReactNode } from "react";
import { Mic, MoreHorizontal, Pencil, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { EmptyState } from "@/components/common";
import { MeetingRow, type MeetingRowActions } from "@/components/MeetingRow";
import { formatDay, formatDuration, formatTimeOfDay } from "@/lib/dates";
import type { RecordingListItem } from "@/lib/api";

interface Props extends MeetingRowActions {
  title: string;
  description: string;
  meetings: RecordingListItem[];
  onEditProject?: () => void;
  onDeleteProject?: () => void;
  /** Starts a recording that goes into this project. */
  onRecord?: () => void;
  lastTime?: ReactNode;
  /** Meeting id to project id, to name each meeting's project in a list of all of them. */
  assignments?: Record<string, string>;
}

/** Keeps the order, which is newest first. */
function groupByDay(meetings: RecordingListItem[]) {
  const days: { day: string; meetings: RecordingListItem[] }[] = [];
  for (const meeting of meetings) {
    const day = formatDay(meeting.created_at);
    const last = days.at(-1);
    if (last?.day === day) last.meetings.push(meeting);
    else days.push({ day, meetings: [meeting] });
  }
  return days;
}

export function MeetingListScreen({ title, description, meetings, onEditProject, onDeleteProject, onRecord, lastTime, assignments, ...rowActions }: Props) {
  const projectName = (meetingId: string) => rowActions.projects.find((p) => p.id === assignments?.[meetingId])?.name;
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-1">
            <h1 className="text-xl font-bold">{title}</h1>
            {onDeleteProject && (
              <DropdownMenu>
                <DropdownMenuTrigger
                  render={<Button variant="ghost" size="icon-sm" aria-label="Project options" title="Project options" />}
                >
                  <MoreHorizontal className="size-4" />
                </DropdownMenuTrigger>
                <DropdownMenuContent align="start" className="w-44">
                  <DropdownMenuItem variant="destructive" onClick={onDeleteProject}>
                    <Trash2 /> Delete project
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            )}
          </div>
          <p className="text-sm text-muted-foreground">{description}</p>
        </div>
        <div className="flex shrink-0 gap-2">
          {onRecord && (
            <Button size="sm" onClick={onRecord} className="bg-brand text-brand-foreground hover:bg-brand/90">
              <Mic className="size-3.5" /> Record in this project
            </Button>
          )}
          {onEditProject && (
            <Button variant="outline" size="sm" onClick={onEditProject}>
              <Pencil className="size-3.5" /> Edit
            </Button>
          )}
        </div>
      </div>

      {lastTime}

      {meetings.length === 0 ? (
        <EmptyState title="No meetings here yet" description="Record a meeting or move one in from another list." />
      ) : (
        groupByDay(meetings).map(({ day, meetings }) => (
          <section key={day}>
            <h2 className="mb-1.5 px-1 text-xs font-semibold text-muted-foreground">{day}</h2>
            <div className="flex flex-col rounded-2xl bg-card ring-1 ring-foreground/10">
              {meetings.map((m) => (
                <MeetingRow
                  key={m.id}
                  meeting={m}
                  details={[
                    formatTimeOfDay(m.created_at),
                    ...(m.duration_seconds === null ? [] : [formatDuration(m.duration_seconds)]),
                    ...(projectName(m.id) ? [projectName(m.id)!] : []),
                  ]}
                  {...rowActions}
                />
              ))}
            </div>
          </section>
        ))
      )}
    </div>
  );
}

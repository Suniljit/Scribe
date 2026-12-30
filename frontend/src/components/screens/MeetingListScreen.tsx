import { Pencil } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/common";
import { MeetingRow, type MeetingRowActions } from "@/components/MeetingRow";
import { formatDay, formatDuration, formatTimeOfDay } from "@/lib/dates";
import type { RecordingListItem } from "@/lib/api";

interface Props extends MeetingRowActions {
  title: string;
  description: string;
  meetings: RecordingListItem[];
  query: string;
  onEditProject?: () => void;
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

export function MeetingListScreen({ title, description, meetings, query, onEditProject, ...rowActions }: Props) {
  const filtered = meetings.filter((m) => m.name.toLowerCase().includes(query.toLowerCase()));
  const days = groupByDay(filtered);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold">{title}</h1>
          <p className="text-sm text-muted-foreground">{description}</p>
        </div>
        {onEditProject && (
          <Button variant="outline" size="sm" onClick={onEditProject}>
            <Pencil className="size-3.5" /> Edit
          </Button>
        )}
      </div>

      {meetings.length === 0 ? (
        <EmptyState title="No meetings here yet" description="Record a meeting or move one in from another list." />
      ) : filtered.length === 0 ? (
        <p className="text-sm text-muted-foreground">No meetings match “{query}”.</p>
      ) : (
        days.map(({ day, meetings }) => (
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

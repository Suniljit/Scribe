import { useState } from "react";
import { MoreHorizontal, Pencil, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { StatusChip } from "@/components/common";
import { deriveMeetingState, meetingStatusLabel } from "@/lib/meetingStatus";
import type { RecordingListItem, SummaryJob, TranscriptJob } from "@/lib/api";
import type { Project } from "@/lib/projects";

/** What every row needs, whichever list it is in. */
export interface MeetingRowActions {
  jobs: Record<string, TranscriptJob>;
  summaryJobs: Record<string, SummaryJob>;
  projects: Project[];
  onOpenMeeting: (id: string) => void;
  onRename: (id: string, name: string) => void;
  onDelete: (id: string) => void;
  onAssign: (meetingId: string, projectId: string | null) => void;
}

interface Props extends MeetingRowActions {
  meeting: RecordingListItem;
  /** When, how long and so on. */
  details: string[];
}

export function MeetingRow({
  meeting,
  details,
  jobs,
  summaryJobs,
  projects,
  onOpenMeeting,
  onRename,
  onDelete,
  onAssign,
}: Props) {
  // `from` is the name when editing began: a summary can rename the meeting meanwhile.
  const [edit, setEdit] = useState<{ from: string; draft: string } | null>(null);
  const state = deriveMeetingState(meeting, jobs[meeting.id], summaryJobs[meeting.id]);

  return (
    <div className="group flex items-center gap-3 border-b border-hairline px-4 py-3 last:border-b-0">
      {edit ? (
        <input
          autoFocus
          aria-label="Meeting name"
          value={edit.draft}
          onChange={(e) => setEdit({ ...edit, draft: e.target.value })}
          onBlur={() => {
            const trimmed = edit.draft.trim();
            if (trimmed && trimmed !== edit.from) onRename(meeting.id, trimmed);
            setEdit(null);
          }}
          onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
          className="min-w-0 flex-1 rounded border border-input bg-background px-1.5 py-0.5 text-sm font-semibold outline-none"
        />
      ) : (
        <button className="min-w-0 flex-1 text-left" onClick={() => onOpenMeeting(meeting.id)}>
          <p className="truncate text-sm font-semibold">{meeting.name}</p>
          <p className="truncate text-xs text-muted-foreground">{details.join(" · ")}</p>
          {meeting.overview && <p className="mt-0.5 truncate text-xs">{meeting.overview}</p>}
        </button>
      )}

      <StatusChip state={state} label={meetingStatusLabel(state, jobs[meeting.id])} />

      <DropdownMenu>
        <DropdownMenuTrigger
          render={
            <Button
              variant="ghost"
              size="icon-xs"
              aria-label="Meeting options"
              className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
            />
          }
        >
          <MoreHorizontal className="size-4" />
        </DropdownMenuTrigger>
        <DropdownMenuContent>
          <DropdownMenuItem onClick={() => setEdit({ from: meeting.name, draft: meeting.name })}>
            <Pencil className="size-3.5" /> Rename
          </DropdownMenuItem>
          <DropdownMenuSeparator />
          <DropdownMenuItem onClick={() => onAssign(meeting.id, null)}>Move to Unassigned</DropdownMenuItem>
          {projects.map((p) => (
            <DropdownMenuItem key={p.id} onClick={() => onAssign(meeting.id, p.id)}>
              Move to {p.name}
            </DropdownMenuItem>
          ))}
          <DropdownMenuSeparator />
          <DropdownMenuItem
            variant="destructive"
            disabled={meeting.status === "recording"}
            onClick={() => onDelete(meeting.id)}
          >
            <Trash2 className="size-3.5" /> Delete
          </DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}

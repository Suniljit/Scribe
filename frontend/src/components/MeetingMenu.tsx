import { useState } from "react";
import { Download, FolderInput, MoreHorizontal, Pencil, Scissors, Trash2, VolumeX } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuSub,
  DropdownMenuSubContent,
  DropdownMenuSubTrigger,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { download, summaryExports, transcriptExports, type DownloadOption } from "@/lib/exports";
import type { RecordingMeta } from "@/lib/api";
import type { Project } from "@/lib/projects";

interface Props {
  recording: RecordingMeta;
  projects: Project[];
  currentProjectId: string | null;
  hasTranscript: boolean;
  hasSummary: boolean;
  onRename: () => void;
  onAssign: (projectId: string | null) => void;
  /** Missing while nothing can be cut. */
  onTrim?: () => void;
  onDelete: () => void;
  /** Missing while there is no audio to delete. */
  onDeleteAudio?: () => void;
  /** With an empty string once a new export starts. */
  onExportError: (message: string) => void;
}

/** Everything that can be done with a meeting as a whole. */
export function MeetingMenu({
  recording,
  projects,
  currentProjectId,
  hasTranscript,
  hasSummary,
  onRename,
  onAssign,
  onTrim,
  onDelete,
  onDeleteAudio,
  onExportError,
}: Props) {
  // Renaming moves the cursor to the title, so the closing menu mustn't take it back.
  const [renaming, setRenaming] = useState(false);

  const save = (option: DownloadOption) => {
    onExportError("");
    download(option).catch((e: Error) => onExportError(e.message));
  };
  const exportGroup = (title: string, options: DownloadOption[]) => (
    <DropdownMenuGroup>
      <DropdownMenuLabel>{title}</DropdownMenuLabel>
      {options.map((option) => (
        <DropdownMenuItem key={option.label} onClick={() => save(option)}>
          {option.label}
        </DropdownMenuItem>
      ))}
    </DropdownMenuGroup>
  );

  return (
    <DropdownMenu onOpenChange={(open) => open && setRenaming(false)}>
      <DropdownMenuTrigger render={<Button variant="outline" size="icon-sm" aria-label="Meeting options" title="Meeting options" />}>
        <MoreHorizontal className="size-4" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52" finalFocus={renaming ? false : undefined}>
        <DropdownMenuItem
          onClick={() => {
            setRenaming(true);
            onRename();
          }}
        >
          <Pencil /> Rename
        </DropdownMenuItem>
        <DropdownMenuSub>
          <DropdownMenuSubTrigger>
            <FolderInput /> Move to project
          </DropdownMenuSubTrigger>
          <DropdownMenuSubContent className="w-auto min-w-44">
            <DropdownMenuItem disabled={currentProjectId === null} onClick={() => onAssign(null)}>
              Unassigned
            </DropdownMenuItem>
            {projects.length > 0 && <DropdownMenuSeparator />}
            {projects.map((p) => (
              <DropdownMenuItem key={p.id} disabled={currentProjectId === p.id} onClick={() => onAssign(p.id)}>
                {p.name}
              </DropdownMenuItem>
            ))}
          </DropdownMenuSubContent>
        </DropdownMenuSub>
        <DropdownMenuSub>
          <DropdownMenuSubTrigger disabled={!hasTranscript && !hasSummary}>
            <Download /> Export
          </DropdownMenuSubTrigger>
          <DropdownMenuSubContent className="w-auto min-w-52">
            {hasSummary && exportGroup("Summary", summaryExports(recording.id, recording.name))}
            {hasSummary && hasTranscript && <DropdownMenuSeparator />}
            {hasTranscript && exportGroup("Transcript", transcriptExports(recording.id, recording.name))}
          </DropdownMenuSubContent>
        </DropdownMenuSub>
        <DropdownMenuItem disabled={!onTrim} onClick={onTrim}>
          <Scissors /> Cut start or end…
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        {onDeleteAudio && (
          <DropdownMenuItem variant="destructive" onClick={onDeleteAudio}>
            <VolumeX /> Delete audio
          </DropdownMenuItem>
        )}
        <DropdownMenuItem variant="destructive" disabled={recording.status !== "stopped"} onClick={onDelete}>
          <Trash2 /> Delete meeting
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

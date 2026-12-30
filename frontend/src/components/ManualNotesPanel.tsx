import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useManualNote, type SaveStatus } from "@/lib/manualNotes";

const STATUS_LABEL: Record<SaveStatus, string> = {
  saved: "Saved",
  saving: "Saving…",
  retrying: "Not saved, retrying…",
};

interface Props {
  recordingId: string;
  autoFocus: boolean;
  onClose: () => void;
}

/** Notes the user types themselves, separate from the generated summary. */
export function ManualNotesPanel({ recordingId, autoFocus, onClose }: Props) {
  const { text, status, loadFailed, reload, edit } = useManualNote(recordingId);

  return (
    <aside
      aria-label="My notes"
      className="relative flex w-72 shrink-0 flex-col border-l border-hairline bg-glass backdrop-blur-2xl lg:w-80"
    >
      <div className="flex h-11 shrink-0 items-center gap-2 border-b border-hairline px-3">
        <span className="flex-1 text-sm font-semibold">My notes</span>
        {text !== null && (text !== "" || status !== "saved") && (
          <span role="status" className={status === "retrying" ? "text-xs text-destructive" : "text-xs text-muted-foreground"}>
            {STATUS_LABEL[status]}
          </span>
        )}
        <Button variant="ghost" size="icon-sm" onClick={onClose} title="Hide notes">
          <X className="size-4" />
        </Button>
      </div>

      {text !== null ? (
        <textarea
          autoFocus={autoFocus}
          aria-label="Notes for this meeting"
          value={text}
          onChange={(e) => edit(e.target.value)}
          placeholder="Type your notes here. They save as you go."
          className="min-h-0 flex-1 resize-none bg-transparent p-4 text-sm leading-relaxed outline-none placeholder:text-muted-foreground"
        />
      ) : loadFailed ? (
        <div className="flex flex-col items-start gap-3 p-4">
          <p className="text-sm text-destructive">Couldn't load your notes.</p>
          <Button variant="outline" size="sm" onClick={reload}>
            Try again
          </Button>
        </div>
      ) : (
        <p className="p-4 text-sm text-muted-foreground">Loading…</p>
      )}
    </aside>
  );
}

import { X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useManualNote } from "@/lib/manualNotes";

/** All of the small window that opens over a call (electron/src/note-window.js).
 * It edits the same notes as the meeting's "My notes" panel. */
export function NoteBox({ recordingId }: { recordingId: string }) {
  const { text, status, loadFailed, reload, edit } = useManualNote(recordingId);
  const failed = status === "retrying";

  return (
    <div
      className="flex h-screen w-screen flex-col bg-app-bg text-foreground"
      onKeyDown={(e) => e.key === "Escape" && window.close()}
    >
      {/* The window has no frame of its own, so this is what drags it. */}
      <div className="flex h-9 shrink-0 items-center gap-2 border-b border-hairline pl-3 pr-1.5 select-none [-webkit-app-region:drag]">
        <span className="flex-1 text-sm font-semibold">My notes</span>
        {text !== null && (text !== "" || status !== "saved") && (
          <span role="status" className={failed ? "text-xs text-destructive" : "text-xs text-muted-foreground"}>
            {failed ? "Not saved, retrying…" : status === "saving" ? "Saving…" : "Saved"}
          </span>
        )}
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={() => window.close()}
          title="Close (Escape)"
          className="[-webkit-app-region:no-drag]"
        >
          <X className="size-4" />
        </Button>
      </div>

      {text !== null ? (
        <textarea
          autoFocus
          aria-label="Notes for this meeting"
          value={text}
          onChange={(e) => edit(e.target.value)}
          // Carry on after what is already there.
          onFocus={(e) => e.currentTarget.setSelectionRange(e.currentTarget.value.length, e.currentTarget.value.length)}
          placeholder="Type a note. It saves as you go."
          className="min-h-0 flex-1 resize-none bg-transparent p-3 text-sm leading-relaxed outline-none placeholder:text-muted-foreground"
        />
      ) : loadFailed ? (
        <div className="flex flex-col items-start gap-3 p-3">
          <p className="text-sm text-destructive">Couldn't load your notes.</p>
          <Button variant="outline" size="sm" onClick={reload}>
            Try again
          </Button>
        </div>
      ) : (
        <p className="p-3 text-sm text-muted-foreground">Loading…</p>
      )}
    </div>
  );
}

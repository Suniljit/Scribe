import { X } from "lucide-react";
import { Button } from "@/components/ui/button";

interface Props {
  meetingName: string;
  reason: string;
  /** Missing while that meeting is already open. */
  onOpen?: () => void;
  /** Offered when the fix is in Settings, as with a model that isn't downloaded. */
  onOpenSettings?: () => void;
  onDismiss: () => void;
}

/** Says why a meeting wasn't summarized automatically, on whatever screen the user is on. */
export function SkippedSummaryNotice({ meetingName, reason, onOpen, onOpenSettings, onDismiss }: Props) {
  return (
    <div role="status" className="flex items-center gap-3 border-b border-hairline bg-brand-soft px-4 py-2 text-sm">
      <p className="min-w-0 flex-1">
        <span className="font-semibold">“{meetingName}” wasn't summarized.</span> {reason}
      </p>
      {onOpenSettings && reason.includes("Settings") && (
        <Button size="sm" className="bg-brand text-brand-foreground hover:bg-brand/90" onClick={onOpenSettings}>
          Open Settings
        </Button>
      )}
      {onOpen && (
        <Button variant="outline" size="sm" onClick={onOpen}>
          Open meeting
        </Button>
      )}
      <Button variant="ghost" size="icon-sm" onClick={onDismiss} title="Dismiss">
        <X className="size-4" />
      </Button>
    </div>
  );
}

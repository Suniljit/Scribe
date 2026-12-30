import { X } from "lucide-react";
import { Button } from "@/components/ui/button";

interface Props {
  meetingName: string;
  reason: string;
  onOpen: () => void;
  onDismiss: () => void;
}

/** Says why a meeting wasn't summarized automatically, on whatever screen the user is on. */
export function SkippedSummaryNotice({ meetingName, reason, onOpen, onDismiss }: Props) {
  return (
    <div role="status" className="flex items-center gap-3 border-b border-hairline bg-brand-soft px-4 py-2 text-sm">
      <p className="min-w-0 flex-1">
        <span className="font-semibold">“{meetingName}” wasn't summarized.</span> {reason}
      </p>
      <Button variant="outline" size="sm" onClick={onOpen}>
        Open meeting
      </Button>
      <Button variant="ghost" size="icon-sm" onClick={onDismiss} title="Dismiss">
        <X className="size-4" />
      </Button>
    </div>
  );
}

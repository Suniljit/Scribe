import { ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { nextSpeakerLabel, speakerDotColor } from "@/lib/speakers";

interface Props {
  count: number;
  speakers: string[];
  disabled: boolean;
  onMove: (speaker: string) => void;
  onCancel: () => void;
}

/** Stays at the bottom of the window while lines are being selected. */
export function MoveLinesBar({ count, speakers, disabled, onMove, onCancel }: Props) {
  return (
    <div className="sticky bottom-2 z-10 mt-3 flex flex-wrap items-center gap-3 rounded-xl bg-popover px-3 py-2 shadow-lg ring-1 ring-foreground/10">
      <p className="flex-1 text-sm" role="status">
        {count === 0 ? "Tick the lines to move. Shift-click ticks a run of lines." : `${count} line${count === 1 ? "" : "s"} selected`}
      </p>
      <DropdownMenu>
        <DropdownMenuTrigger render={<Button size="sm" disabled={disabled || count === 0} />}>
          Move to
          <ChevronDown className="size-4" />
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-auto min-w-44">
          {speakers.map((speaker) => (
            <DropdownMenuItem key={speaker} onClick={() => onMove(speaker)}>
              <span className={`size-2 rounded-full ${speakerDotColor(speaker)}`} />
              {speaker}
            </DropdownMenuItem>
          ))}
          {speakers.length > 0 && <DropdownMenuSeparator />}
          <DropdownMenuItem onClick={() => onMove(nextSpeakerLabel(speakers))}>New speaker</DropdownMenuItem>
        </DropdownMenuContent>
      </DropdownMenu>
      <Button size="sm" variant="ghost" onClick={onCancel}>
        Cancel
      </Button>
    </div>
  );
}

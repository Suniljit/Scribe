import { useState } from "react";
import { ChevronDown, Flag, Pause, Pencil, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Textarea } from "@/components/ui/textarea";
import { Highlighted } from "@/components/Highlighted";
import { nextSpeakerLabel, speakerColor, speakerDotColor } from "@/lib/speakers";
import type { TranscriptSegment } from "@/lib/api";
import { formatTime } from "@/lib/utils";

interface Props {
  segment: TranscriptSegment;
  /** Everyone in the transcript, to move the line to one of them. */
  speakers: string[];
  isCurrent: boolean;
  isPlaying: boolean;
  isMarked: boolean;
  /** Words to highlight, and which of this line's matches is the current one. */
  find?: { query: string; active: number | null };
  /** Missing when the recording has no audio. */
  onTogglePlay?: () => void;
  disabled: boolean;
  /** Set while lines are being selected, to move several at once. */
  selection?: { selected: boolean; onSelect: (range: boolean) => void };
  /** Resolves to false if the change couldn't be saved. */
  onEdit: (expected: TranscriptSegment, changes: { text?: string; speaker?: string }) => Promise<boolean>;
}

export function TranscriptLine({ segment, speakers, isCurrent, isPlaying, isMarked, find, onTogglePlay, disabled, selection, onEdit }: Props) {
  // `from` is the line when editing began, so a change meanwhile isn't overwritten.
  const [edit, setEdit] = useState<{ from: TranscriptSegment; draft: string } | null>(null);
  const [saving, setSaving] = useState(false);
  const name = segment.speaker ?? "Unknown speaker";

  const startEditing = () => {
    if (!disabled) setEdit({ from: segment, draft: segment.text.trim() });
  };

  const save = async () => {
    if (!edit || saving || disabled) return;
    const text = edit.draft.trim();
    if (!text) return;
    if (text !== edit.from.text.trim()) {
      setSaving(true);
      const saved = await onEdit(edit.from, { text });
      setSaving(false);
      if (!saved) return;
    }
    setEdit(null);
  };

  return (
    <div
      aria-current={isCurrent || undefined}
      className={`group -mx-2 flex scroll-mt-24 scroll-mb-12 flex-col gap-0.5 rounded-lg px-2 py-1 transition-colors ${isCurrent ? "bg-muted" : ""}`}
    >
      <div className="flex items-center gap-2 text-xs text-muted-foreground">
        {selection && (
          <input
            type="checkbox"
            aria-label={`Select line at ${formatTime(segment.start)}`}
            checked={selection.selected}
            disabled={disabled}
            // Shift-click takes every line since the last one clicked.
            onChange={(e) => selection.onSelect((e.nativeEvent as MouseEvent).shiftKey)}
            className="size-4 shrink-0 cursor-pointer accent-brand"
          />
        )}
        <DropdownMenu>
          <DropdownMenuTrigger
            disabled={disabled}
            aria-label={`${name}. Move this line to another speaker`}
            title="Move this line to another speaker"
            className={`flex items-center gap-0.5 rounded outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring disabled:hover:no-underline ${speakerColor(segment.speaker)}`}
          >
            {name}
            <ChevronDown className="size-3 opacity-50" />
          </DropdownMenuTrigger>
          <DropdownMenuContent className="w-auto min-w-44">
            {speakers
              .filter((speaker) => speaker !== segment.speaker)
              .map((speaker) => (
                <DropdownMenuItem key={speaker} onClick={() => void onEdit(segment, { speaker })}>
                  <span className={`size-2 rounded-full ${speakerDotColor(speaker)}`} />
                  {speaker}
                </DropdownMenuItem>
              ))}
            {speakers.some((speaker) => speaker !== segment.speaker) && <DropdownMenuSeparator />}
            <DropdownMenuItem onClick={() => void onEdit(segment, { speaker: nextSpeakerLabel(speakers) })}>
              New speaker
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        {onTogglePlay ? (
          <Button
            variant="ghost"
            size="xs"
            className="tabular-nums"
            aria-label={`${isPlaying ? "Pause" : "Play"} line at ${formatTime(segment.start)}`}
            onClick={onTogglePlay}
          >
            {isPlaying ? <Pause /> : <Play />}
            {formatTime(segment.start)}
          </Button>
        ) : (
          <span>{formatTime(segment.start)}</span>
        )}
        {isMarked && (
          <span className="flex items-center gap-1 font-semibold text-amber-700 dark:text-amber-400">
            <Flag className="size-3" />
            Marked
          </span>
        )}
        {!edit && (
          <Button
            variant="ghost"
            size="icon-xs"
            className="opacity-0 group-hover:opacity-100 focus-visible:opacity-100"
            aria-label={`Edit words at ${formatTime(segment.start)}`}
            title="Edit words"
            disabled={disabled}
            onClick={startEditing}
          >
            <Pencil />
          </Button>
        )}
      </div>
      {edit ? (
        <div className="flex flex-col gap-1.5">
          <Textarea
            autoFocus
            aria-label="Words of this line"
            value={edit.draft}
            disabled={saving}
            onChange={(e) => setEdit({ ...edit, draft: e.target.value })}
            onKeyDown={(e) => {
              if (e.key === "Escape") setEdit(null);
              // Not while an input method is still composing a character.
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void save();
              }
            }}
          />
          <div className="flex gap-2">
            <Button size="xs" onClick={() => void save()} disabled={saving || disabled || !edit.draft.trim()}>
              Save
            </Button>
            <Button size="xs" variant="ghost" onClick={() => setEdit(null)} disabled={saving}>
              Cancel
            </Button>
          </div>
        </div>
      ) : (
        <p className="text-sm leading-relaxed" onDoubleClick={startEditing}>
          {find ? <Highlighted text={segment.text} {...find} /> : segment.text}
        </p>
      )}
    </div>
  );
}

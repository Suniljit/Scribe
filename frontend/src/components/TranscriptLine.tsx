import { useState, type ReactNode } from "react";
import { ChevronDown, Flag, Pause, Pencil, Play, UserRound } from "lucide-react";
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
  /** The first of a run of lines by one speaker, which carries their name. */
  showSpeaker: boolean;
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

export function TranscriptLine({ segment, speakers, showSpeaker, isCurrent, isPlaying, isMarked, find, onTogglePlay, disabled, selection, onEdit }: Props) {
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

  const speakerMenu = (trigger: ReactNode, className: string) => (
    <DropdownMenu>
      <DropdownMenuTrigger
        disabled={disabled}
        aria-label={`${name}. Move this line to another speaker`}
        title="Move this line to another speaker"
        className={`flex items-center gap-0.5 rounded outline-none focus-visible:ring-2 focus-visible:ring-ring ${className}`}
      >
        {trigger}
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
  );

  return (
    <div
      aria-current={isCurrent || undefined}
      className={`group -mx-2 flex scroll-mt-24 scroll-mb-12 flex-col rounded-lg px-2 py-0.5 transition-colors ${showSpeaker ? "mt-2 first:mt-0" : ""} ${isCurrent ? "bg-muted" : "hover:bg-muted/50"}`}
    >
      {showSpeaker && (
        <div className="flex pl-14 text-xs font-semibold">
          {speakerMenu(
            <>
              {name}
              <ChevronDown className="size-3 opacity-50" />
            </>,
            `hover:underline disabled:hover:no-underline ${speakerColor(segment.speaker)}`,
          )}
        </div>
      )}
      <div className="flex items-start gap-2">
        {selection && (
          <input
            type="checkbox"
            aria-label={`Select line at ${formatTime(segment.start)}`}
            checked={selection.selected}
            disabled={disabled}
            // Shift-click takes every line since the last one clicked.
            onChange={(e) => selection.onSelect((e.nativeEvent as MouseEvent).shiftKey)}
            className="mt-1 size-4 shrink-0 cursor-pointer accent-brand"
          />
        )}
        <div className="flex w-12 shrink-0 flex-col items-end text-xs text-muted-foreground">
          {onTogglePlay ? (
            <button
              type="button"
              className="flex h-6 items-center gap-1 rounded tabular-nums outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
              aria-label={`${isPlaying ? "Pause" : "Play"} line at ${formatTime(segment.start)}`}
              onClick={onTogglePlay}
            >
              {isPlaying ? <Pause className="size-3" /> : <Play className="size-3 opacity-0 group-hover:opacity-100" />}
              {formatTime(segment.start)}
            </button>
          ) : (
            <span className="flex h-6 items-center tabular-nums">{formatTime(segment.start)}</span>
          )}
          {isMarked && (
            <span title="Marked" className="flex items-center text-amber-700 dark:text-amber-400">
              <Flag className="size-3" />
              <span className="sr-only">Marked</span>
            </span>
          )}
        </div>
        <div className="min-w-0 flex-1">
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
            <p className="text-sm leading-6" onDoubleClick={startEditing}>
              {find ? <Highlighted text={segment.text} {...find} /> : segment.text}
            </p>
          )}
        </div>
        {!edit && (
          <div className="flex shrink-0 opacity-0 group-focus-within:opacity-100 group-hover:opacity-100">
            <Button
              variant="ghost"
              size="icon-xs"
              aria-label={`Edit words at ${formatTime(segment.start)}`}
              title="Edit words"
              disabled={disabled}
              onClick={startEditing}
            >
              <Pencil />
            </Button>
            {/* The first line of a run has the menu on the speaker's name. */}
            <span className={showSpeaker ? "invisible" : undefined}>
              {speakerMenu(<UserRound className="size-3" />, "size-6 justify-center hover:bg-muted")}
            </span>
          </div>
        )}
      </div>
    </div>
  );
}

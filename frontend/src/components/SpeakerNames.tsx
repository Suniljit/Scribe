import { speakerDotColor } from "@/lib/speakers";
import type { TranscriptSegment } from "@/lib/api";

interface Props {
  segments: TranscriptSegment[];
  disabled?: boolean;
  /** Saved names that sound like a speaker, by that speaker's label. */
  suggestions?: Record<string, string>;
  onRename: (oldLabel: string, newName: string) => void;
}

/** One editable name per speaker. Renaming applies to all of their lines. */
export function SpeakerNames({ segments, disabled, suggestions = {}, onRename }: Props) {
  const speakers = Array.from(new Set(segments.map((seg) => seg.speaker).filter((s): s is string => !!s)));
  if (speakers.length === 0) return null;

  return (
    <div className="mb-4 flex flex-wrap gap-3 border-b pb-3">
      {speakers.map((speaker) => (
        <div key={speaker} className="flex items-center gap-1.5">
          <span className={`h-2 w-2 shrink-0 rounded-full ${speakerDotColor(speaker)}`} />
          <input
            aria-label={`Name for ${speaker}`}
            className="w-32 rounded border bg-transparent px-1.5 py-0.5 text-xs"
            defaultValue={speaker}
            disabled={disabled}
            onBlur={(e) => {
              const value = e.target.value.trim();
              if (value && value !== speaker) onRename(speaker, value);
              else e.target.value = speaker;
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter") e.currentTarget.blur();
            }}
          />
          {suggestions[speaker] && (
            <button
              type="button"
              className="rounded-full bg-muted px-2 py-0.5 text-xs hover:bg-hairline disabled:opacity-50"
              title={`Sounds like ${suggestions[speaker]}. Click to use this name.`}
              disabled={disabled}
              onClick={() => onRename(speaker, suggestions[speaker])}
            >
              {suggestions[speaker]}?
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

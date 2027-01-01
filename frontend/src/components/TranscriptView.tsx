import { useEffect, useRef, useState } from "react";
import { ListChecks, Search } from "lucide-react";
import type { Clip } from "@/components/AudioPlayer";
import { Button } from "@/components/ui/button";
import { FindBar } from "@/components/FindBar";
import { MoveLinesBar } from "@/components/MoveLinesBar";
import { SpeakerNames } from "@/components/SpeakerNames";
import { TranscriptLine } from "@/components/TranscriptLine";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useLineSelection } from "@/lib/lineSelection";
import { countWholeWords, findMatches, type LineMatch } from "@/lib/transcriptFind";
import type { RecordingMeta, TranscriptJob, TranscriptResult, TranscriptSegment } from "@/lib/api";

/** The line at the player's position. `jumped` is true if the user moved there. */
export interface CurrentLine {
  index: number;
  jumped: boolean;
}

interface Props {
  recording: RecordingMeta;
  job: TranscriptJob | null;
  result: TranscriptResult | null;
  onTranscribe: () => void;
  onRenameSpeaker: (oldLabel: string, newName: string) => void;
  speakerSuggestions: Record<string, string>;
  onEditLine: (index: number, expected: TranscriptSegment, changes: { text?: string; speaker?: string }) => Promise<boolean>;
  /** Resolves to false if the lines couldn't be moved. */
  onMoveLines: (lines: { index: number; expected: TranscriptSegment }[], speaker: string) => Promise<boolean>;
  onReplaceWords: (find: string, replace: string, remember: boolean) => Promise<boolean>;
  currentLine: CurrentLine | null;
  marks: number[];
  playingClip: Clip | null;
  onPlayClip: (clip: Clip) => void;
  onPauseClip: () => void;
  /** Command + F was pressed: open the find box, or go back to it. */
  findRequested: boolean;
  onFindOpened: () => void;
}

export function TranscriptView({
  recording,
  job,
  result,
  onTranscribe,
  onRenameSpeaker,
  speakerSuggestions,
  onEditLine,
  onMoveLines,
  onReplaceWords,
  currentLine,
  marks,
  playingClip,
  onPlayClip,
  onPauseClip,
  findRequested,
  onFindOpened,
}: Props) {
  const linesRef = useRef<HTMLDivElement>(null);
  const previousLineRef = useRef<Element | null>(null);
  // Null while the find box is closed.
  const [query, setQuery] = useState<string | null>(null);
  const [active, setActive] = useState(0);
  const findRef = useRef<HTMLInputElement>(null);
  const selection = useLineSelection(result?.segments ?? []);
  const matches: LineMatch[] = findMatches(result?.segments ?? [], query ?? "");
  // Corrections can leave fewer matches than there were.
  const current = matches.length > 0 ? Math.min(active, matches.length - 1) : 0;
  const match = matches[current];

  useEffect(() => {
    if (!findRequested || !result) return;
    if (query === null) setQuery("");
    else {
      findRef.current?.focus();
      findRef.current?.select();
      onFindOpened();
    }
  }, [findRequested, result, query, onFindOpened]);

  const step = (by: number) => {
    if (matches.length === 0) return;
    setActive((current + by + matches.length) % matches.length);
    // With a single match, nothing changes, so scroll to it here.
    if (matches.length === 1) scrollToMatch();
  };

  // A block body: newer browsers return a promise here, which an effect mustn't.
  const scrollToMatch = () => {
    linesRef.current?.querySelector("[data-find-active]")?.scrollIntoView({ block: "center" });
  };

  // Only when the user moves, not when the transcript changes under them.
  useEffect(scrollToMatch, [query, current]);

  // Keep the current line on screen, unless the user has scrolled away to read
  // something else while the recording plays.
  useEffect(() => {
    const line = currentLine ? (linesRef.current?.children[currentLine.index] ?? null) : null;
    const previous = previousLineRef.current?.getBoundingClientRect();
    previousLineRef.current = line;
    if (!line) return;
    if (currentLine?.jumped) line.scrollIntoView({ block: "center" });
    else if (previous && previous.bottom > 0 && previous.top < window.innerHeight)
      line.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [currentLine]);

  // The line being said at each mark: the last to start before it.
  const markedLines = new Set(marks.map((at) => result?.segments.findLastIndex((seg) => seg.start <= at)));

  const isBusy = job?.status === "queued" || job?.status === "running";

  if (recording.status === "recording") {
    return <p className="text-sm text-muted-foreground">Stop the recording before transcribing.</p>;
  }

  if (!result) {
    if (!recording.audio_path) {
      return <p className="text-sm text-muted-foreground">There is no audio to transcribe.</p>;
    }
    return (
      <div className="flex flex-col items-start gap-3">
        <Button onClick={onTranscribe} disabled={isBusy}>
          {isBusy ? job?.progress || "Transcribing…" : "Transcribe"}
        </Button>
        {job?.status === "failed" && <p className="text-sm text-destructive">{job.error}</p>}
      </div>
    );
  }

  const speakers = Array.from(new Set(result.segments.map((seg) => seg.speaker).filter((s): s is string => !!s)));
  const retranscribe = () => {
    if (result.edited && !window.confirm("Transcribe again? Your corrections to this transcript will be lost.")) return;
    onTranscribe();
  };

  return (
    <>
    {query !== null && (
      <FindBar
        ref={findRef}
        query={query}
        count={matches.length}
        current={current}
        belowPlayer={!!recording.audio_path}
        onChange={(value) => {
          setQuery(value);
          setActive(0);
        }}
        onStep={step}
        onClose={() => setQuery(null)}
        onOpened={onFindOpened}
        replaceable={isBusy ? 0 : countWholeWords(result.segments, query)}
        onReplace={(replacement, remember) => onReplaceWords(query.trim(), replacement, remember)}
      />
    )}
    <ScrollArea className="h-full pr-4">
      {job?.error && <p className="mb-3 text-sm text-destructive">{job.error}</p>}
      <SpeakerNames
        segments={result.segments}
        disabled={isBusy}
        suggestions={speakerSuggestions}
        onRename={onRenameSpeaker}
      />
      <div className="flex flex-col gap-2 px-2">
        <div className="-mx-2 mb-1 flex gap-2">
          <Button variant="outline" size="sm" title="Find in transcript (Command + F)" onClick={() => setQuery((q) => q ?? "")}>
            <Search className="size-4" />
            Find
          </Button>
          <Button variant="outline" size="sm" aria-pressed={selection.active} onClick={selection.toggle} disabled={isBusy}>
            <ListChecks className="size-4" />
            Select lines
          </Button>
          {recording.audio_path && (
            <Button variant="outline" size="sm" onClick={retranscribe} disabled={isBusy}>
              {isBusy ? job?.progress || "Transcribing…" : "Retranscribe"}
            </Button>
          )}
        </div>
        <div ref={linesRef} className="flex flex-col">
          {result.segments.map((seg, i) => {
            const isPlaying = playingClip?.start === seg.start && playingClip.end === seg.end;
            return (
              <TranscriptLine
                key={`${recording.id}-${i}`}
                segment={seg}
                speakers={speakers}
                showSpeaker={i === 0 || result.segments[i - 1].speaker !== seg.speaker}
                isCurrent={playingClip ? isPlaying : currentLine?.index === i}
                isPlaying={isPlaying}
                isMarked={markedLines.has(i)}
                find={query ? { query, active: match?.line === i ? match.index : null } : undefined}
                onTogglePlay={
                  recording.audio_path
                    ? () => (isPlaying ? onPauseClip() : onPlayClip({ start: seg.start, end: seg.end }))
                    : undefined
                }
                disabled={isBusy}
                selection={
                  selection.active
                    ? { selected: selection.selected.has(i), onSelect: (range) => selection.select(i, range) }
                    : undefined
                }
                onEdit={(expected, changes) => onEditLine(i, expected, changes)}
              />
            );
          })}
        </div>
      </div>
    </ScrollArea>
    {selection.active && (
      <MoveLinesBar
        count={selection.selected.size}
        speakers={speakers}
        disabled={isBusy}
        onMove={async (speaker) => {
          const lines = [...selection.selected].map(([index, expected]) => ({ index, expected }));
          if (await onMoveLines(lines, speaker)) selection.stop();
        }}
        onCancel={selection.stop}
      />
    )}
    </>
  );
}

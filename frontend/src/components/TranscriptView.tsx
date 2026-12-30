import { useEffect, useRef } from "react";
import { Flag, Pause, Play } from "lucide-react";
import type { Clip } from "@/components/AudioPlayer";
import { Button } from "@/components/ui/button";
import { DownloadMenu } from "@/components/DownloadMenu";
import { SpeakerNames } from "@/components/SpeakerNames";
import { ScrollArea } from "@/components/ui/scroll-area";
import { api } from "@/lib/api";
import { speakerColor } from "@/lib/speakers";
import { formatTime } from "@/lib/utils";
import type { RecordingMeta, TranscriptJob, TranscriptResult } from "@/lib/api";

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
  currentLine: CurrentLine | null;
  marks: number[];
  playingClip: Clip | null;
  onPlayClip: (clip: Clip) => void;
  onPauseClip: () => void;
}

export function TranscriptView({
  recording,
  job,
  result,
  onTranscribe,
  onRenameSpeaker,
  speakerSuggestions,
  currentLine,
  marks,
  playingClip,
  onPlayClip,
  onPauseClip,
}: Props) {
  const linesRef = useRef<HTMLDivElement>(null);
  const previousLineRef = useRef<Element | null>(null);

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
    return (
      <div className="flex flex-col items-start gap-3">
        <Button onClick={onTranscribe} disabled={isBusy}>
          {isBusy ? job?.progress || "Transcribing…" : "Transcribe"}
        </Button>
        {job?.status === "failed" && <p className="text-sm text-destructive">{job.error}</p>}
      </div>
    );
  }

  return (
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
          <DownloadMenu
            size="sm"
            options={[
              { label: "Plain text (.txt)", hint: "Every word, with times", recommended: true, filename: `${recording.name} - transcript.txt`, load: () => api.exportTranscript(recording.id, "txt") },
              { label: "Clean text for AI (.txt)", hint: "Shorter, to paste into ChatGPT or similar", filename: `${recording.name} - clean transcript.txt`, load: () => api.exportTranscript(recording.id, "clean") },
              { label: "Word (.docx)", hint: "For sharing and editing", filename: `${recording.name} - transcript.docx`, load: () => api.exportTranscript(recording.id, "docx") },
              { label: "Subtitles (.srt)", hint: "For most video players and editors", filename: `${recording.name}.srt`, load: () => api.exportTranscript(recording.id, "srt") },
              { label: "Web subtitles (.vtt)", hint: "For video on web pages", filename: `${recording.name}.vtt`, load: () => api.exportTranscript(recording.id, "vtt") },
            ]}
          />
          <Button variant="outline" size="sm" onClick={onTranscribe} disabled={isBusy}>
            {isBusy ? job?.progress || "Transcribing…" : "Retranscribe"}
          </Button>
        </div>
        <div ref={linesRef} className="flex flex-col gap-2">
          {result.segments.map((seg, i) => {
            const isPlaying = playingClip?.start === seg.start && playingClip.end === seg.end;
            const isCurrent = playingClip ? isPlaying : currentLine?.index === i;
            return (
              <div
                key={i}
                aria-current={isCurrent || undefined}
                className={`-mx-2 flex scroll-mt-24 scroll-mb-12 flex-col gap-0.5 rounded-lg px-2 py-1 transition-colors ${isCurrent ? "bg-muted" : ""}`}
              >
                <div className="flex items-center gap-2 text-xs text-muted-foreground">
                  <span className={speakerColor(seg.speaker)}>{seg.speaker ?? "Unknown speaker"}</span>
                  {recording.audio_path ? (
                    <Button
                      variant="ghost"
                      size="xs"
                      className="tabular-nums"
                      aria-label={`${isPlaying ? "Pause" : "Play"} line at ${formatTime(seg.start)}`}
                      onClick={() => (isPlaying ? onPauseClip() : onPlayClip({ start: seg.start, end: seg.end }))}
                    >
                      {isPlaying ? <Pause /> : <Play />}
                      {formatTime(seg.start)}
                    </Button>
                  ) : (
                    <span>{formatTime(seg.start)}</span>
                  )}
                  {markedLines.has(i) && (
                    <span className="flex items-center gap-1 font-semibold text-amber-700 dark:text-amber-400">
                      <Flag className="size-3" />
                      Marked
                    </span>
                  )}
                </div>
                <p className="text-sm leading-relaxed">{seg.text}</p>
              </div>
            );
          })}
        </div>
      </div>
    </ScrollArea>
  );
}

import { useEffect, useState } from "react";
import { Pause, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Spinner } from "@/components/common";
import type { Clip } from "@/components/AudioPlayer";
import { api, type SourceLine } from "@/lib/api";
import { speakerColor } from "@/lib/speakers";
import { formatTime } from "@/lib/utils";

export interface SourceControls {
  playingClip: Clip | null;
  /** Missing when the meeting has no audio. */
  onPlayClip?: (clip: Clip) => void;
  onPauseClip: () => void;
  onShowLine: (index: number) => void;
}

/** The passages of the transcript closest to one line of the summary. */
export function SummarySources({
  recordingId,
  text,
  playingClip,
  onPlayClip,
  onPauseClip,
  onShowLine,
}: SourceControls & { recordingId: string; text: string }) {
  const [passages, setPassages] = useState<SourceLine[][] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .getSummarySources(recordingId, text)
      .then((found) => !cancelled && setPassages(found))
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
    };
  }, [recordingId, text]);

  return (
    <div className="mt-1.5 flex flex-col gap-2 rounded-lg bg-muted p-2.5 text-xs">
      {failed ? (
        <p className="text-muted-foreground">Couldn't look in the transcript.</p>
      ) : !passages ? (
        <Spinner />
      ) : passages.length === 0 ? (
        <p className="text-muted-foreground">No lines of the transcript match this closely enough.</p>
      ) : (
        <>
          <p className="font-semibold text-muted-foreground">Closest lines in the transcript</p>
          {passages.map((lines) => {
            const clip = { start: lines[0].start, end: lines[lines.length - 1].end };
            const playing = playingClip?.start === clip.start && playingClip.end === clip.end;
            return (
              <div key={lines[0].line} className="flex flex-col gap-1 border-l-2 border-brand pl-2.5">
                {lines.map((l) => (
                  <p key={l.line} className="leading-relaxed">
                    <span className={`font-semibold ${speakerColor(l.speaker)}`}>{l.speaker ?? "Unknown speaker"}</span>{" "}
                    <span className="tabular-nums text-muted-foreground">{formatTime(l.start)}</span> {l.text}
                  </p>
                ))}
                <div className="flex gap-1">
                  {onPlayClip && (
                    <Button variant="outline" size="xs" onClick={() => (playing ? onPauseClip() : onPlayClip(clip))}>
                      {playing ? <Pause /> : <Play />}
                      {playing ? "Pause" : "Play"}
                    </Button>
                  )}
                  <Button variant="ghost" size="xs" onClick={() => onShowLine(lines[0].line)}>
                    Show in transcript
                  </Button>
                </div>
              </div>
            );
          })}
        </>
      )}
    </div>
  );
}

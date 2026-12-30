import { useEffect, useRef } from "react";
import { CatchUp } from "@/components/CatchUp";
import { SpeakerNames } from "@/components/SpeakerNames";
import { Spinner } from "@/components/common";
import { speakerColor } from "@/lib/speakers";
import { formatTime } from "@/lib/utils";
import type { LiveTranscript } from "@/lib/api";

interface Props {
  recordingId: string;
  live: LiveTranscript | null;
  paused: boolean;
  onRenameSpeaker: (oldLabel: string, newName: string) => void;
}

export function LiveTranscriptView({ recordingId, live, paused, onRenameSpeaker }: Props) {
  const scrollRef = useRef<HTMLDivElement>(null);
  const followRef = useRef(true);
  const count = live?.segments.length ?? 0;

  useEffect(() => {
    const el = scrollRef.current;
    if (el && followRef.current) el.scrollTop = el.scrollHeight;
  }, [live]);

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-2.5">
        {live?.status !== "failed" && !paused && <Spinner />}
        <span className="text-sm font-semibold">Live transcript</span>
        <span className="text-xs text-muted-foreground">
          {live?.status === "failed"
            ? "Stopped"
            : paused
              ? "Paused"
              : live?.status === "listening"
              ? "Listening…"
              : "Loading the transcription model…"}
        </span>
      </div>
      {live?.status === "failed" && (
        <p className="text-sm text-destructive">
          Live transcription stopped, but the recording hasn't. The meeting will be transcribed when you stop
          it. ({live.error})
        </p>
      )}
      {count > 0 && <CatchUp key={recordingId} recordingId={recordingId} />}
      {live && <SpeakerNames segments={live.segments} onRename={onRenameSpeaker} />}
      {count > 0 ? (
        <div
          ref={scrollRef}
          onScroll={(e) => {
            // Stop following new text while the user has scrolled up to read.
            const el = e.currentTarget;
            followRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
          }}
          className="flex max-h-[60vh] flex-col gap-3 overflow-y-auto pr-2"
        >
          {live?.segments.map((seg, i) => (
            <div key={i} className="flex gap-3">
              <span className="w-10 shrink-0 pt-0.5 text-xs tabular-nums text-muted-foreground">
                {formatTime(seg.start)}
              </span>
              <div className="min-w-0">
                {seg.speaker && seg.speaker !== live.segments[i - 1]?.speaker && (
                  <p className={`text-xs ${speakerColor(seg.speaker)}`}>{seg.speaker}</p>
                )}
                <p className="text-sm leading-relaxed">{seg.text}</p>
              </div>
            </div>
          ))}
        </div>
      ) : (
        live?.status === "listening" &&
        !paused && (
          <p className="text-sm text-muted-foreground">Text appears here a few seconds after someone speaks.</p>
        )
      )}
      <p className="text-xs text-muted-foreground">
        {live?.labels_speakers
          ? "Speaker labels are a first guess. They are checked again when you stop, and names you type are kept."
          : "Speakers are identified when you stop the recording."}
      </p>
    </div>
  );
}

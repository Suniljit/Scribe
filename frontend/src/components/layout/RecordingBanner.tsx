import { useEffect, useRef, useState, type Ref } from "react";
import { Flag, Pause, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { formatTime } from "@/lib/utils";
import type { LevelMeter, TrackLevels } from "@/lib/capture";

const REFRESH_MS = 100;
// How far a bar may drop per refresh, so it falls smoothly between words.
const FALL_PER_REFRESH = 0.08;
// The quietest level shown, in dBFS.
const FLOOR_DB = -60;
const NO_SOUND_YET_MS = 10_000;
// People listen for long stretches, so only mention silence after a while.
const GONE_QUIET_MS = 60_000;

function barLength(peak: number): number {
  if (peak === 0) return 0;
  return Math.min(1, Math.max(0, 1 - (20 * Math.log10(peak)) / FLOOR_DB));
}

function silenceNote(meter: LevelMeter, now: number): string | null {
  if (meter.lastSoundAt === null) return now - meter.startedAt >= NO_SOUND_YET_MS ? "No sound yet" : null;
  const quietMs = now - meter.lastSoundAt;
  return quietMs >= GONE_QUIET_MS ? `No sound for ${Math.floor(quietMs / 60_000)} min` : null;
}

function Level({ label, hint, note, barRef }: { label: string; hint: string; note: string | null; barRef: Ref<HTMLSpanElement> }) {
  return (
    <span className="flex items-center gap-1.5 text-xs" title={note ? hint : undefined}>
      <span className="text-muted-foreground">{label}</span>
      <span className="h-1.5 w-16 overflow-hidden rounded-full bg-foreground/10">
        <span
          ref={barRef}
          style={{ transform: "scaleX(0)" }}
          className="block h-full origin-left rounded-full bg-emerald-500"
        />
      </span>
      {note && <span className="font-medium text-amber-700 dark:text-amber-400">{note}</span>}
    </span>
  );
}

export function RecordingBanner({
  startedAt,
  pausedAt,
  levels,
  marks,
  onMark,
  onTogglePause,
  onStop,
  quietMinutes,
  onKeepRecording,
}: {
  /** Moved later by the length of each pause, so time since then is time recorded. */
  startedAt: number;
  /** `null` unless paused. */
  pausedAt: number | null;
  /** `null` when the backend captures the audio itself, so there are no levels to show. */
  levels: TrackLevels | null;
  marks: number[];
  onMark: () => void;
  onTogglePause: () => void;
  onStop: () => void;
  /** Set once the recording has been silent long enough to ask about it. */
  quietMinutes: number | null;
  onKeepRecording: () => void;
}) {
  const [now, setNow] = useState(startedAt);
  const micBar = useRef<HTMLSpanElement>(null);
  const callBar = useRef<HTMLSpanElement>(null);

  const paused = pausedAt !== null;

  useEffect(() => {
    if (paused) return;
    const lengths = { mic: 0, speaker: 0 };
    const refresh = () => {
      if (document.hidden) return;
      // Whole seconds, so React only renders once a second. The bars move
      // outside React.
      setNow(startedAt + Math.floor((Date.now() - startedAt) / 1000) * 1000);
      for (const [track, bar] of [["mic", micBar], ["speaker", callBar]] as const) {
        const meter = levels?.[track];
        if (!meter || !bar.current) continue;
        const length = Math.max(barLength(meter.takePeak()), lengths[track] - FALL_PER_REFRESH, 0);
        if (length !== lengths[track]) bar.current.style.transform = `scaleX(${length})`;
        lengths[track] = length;
      }
    };
    refresh();
    const interval = setInterval(refresh, REFRESH_MS);
    return () => clearInterval(interval);
  }, [startedAt, paused, levels]);

  return (
    <>
    <div className="flex shrink-0 items-center gap-2.5 border-b border-hairline bg-destructive/10 px-4 py-2 text-sm">
      <span className={`size-2 shrink-0 rounded-full ${paused ? "bg-muted-foreground" : "bg-destructive"}`} />
      <span className="shrink-0 font-semibold tabular-nums">
        {paused ? "Paused" : "Recording"} · {formatTime(((pausedAt ?? now) - startedAt) / 1000)}
      </span>
      {paused && <span className="ml-3 text-xs text-muted-foreground">Nothing is recorded until you resume</span>}
      {levels && !paused && (
        <div className="ml-3 flex flex-wrap items-center gap-x-5 gap-y-1">
          <Level
            label="You"
            hint="If you have been speaking, check the microphone chosen in your Mac's sound settings."
            note={silenceNote(levels.mic, now)}
            barRef={micBar}
          />
          {levels.speaker ? (
            <Level
              label="Call"
              hint="If others have been speaking, check that Scribe may record system audio in your Mac's privacy settings."
              note={silenceNote(levels.speaker, now)}
              barRef={callBar}
            />
          ) : (
            <span className="text-xs font-medium text-amber-700 dark:text-amber-400">Call is not being recorded</span>
          )}
        </div>
      )}
      {marks.length > 0 && (
        <span role="status" className="ml-auto whitespace-nowrap text-xs tabular-nums text-muted-foreground">
          {marks.length} marked
        </span>
      )}
      <Button size="sm" variant="outline" className={marks.length > 0 ? "" : "ml-auto"} onClick={onMark}>
        <Flag />
        Mark moment
      </Button>
      <Button size="sm" variant="outline" onClick={onTogglePause}>
        {paused ? <Play /> : <Pause />}
        {paused ? "Resume" : "Pause"}
      </Button>
      <Button size="sm" variant="destructive" onClick={onStop}>
        Stop
      </Button>
    </div>
    {quietMinutes !== null && (
      <div role="status" className="flex shrink-0 items-center gap-2.5 border-b border-hairline bg-amber-500/15 px-4 py-2 text-sm">
        <span className="font-semibold">Still recording?</span>
        <span className="mr-auto text-muted-foreground">No sound for {quietMinutes} minutes.</span>
        <Button size="sm" variant="outline" onClick={onKeepRecording}>
          Keep recording
        </Button>
        <Button size="sm" variant="destructive" onClick={onStop}>
          Stop
        </Button>
      </div>
    )}
    </>
  );
}

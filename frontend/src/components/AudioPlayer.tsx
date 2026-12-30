import { useEffect, useImperativeHandle, useRef, useState, type Ref } from "react";
import { Pause, Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { formatTime } from "@/lib/utils";

const SKIP_SECONDS = 10;

/** A stretch of the recording, in seconds. */
export interface Clip {
  start: number;
  end: number;
}

export interface AudioPlayerHandle {
  playClip: (clip: Clip) => void;
  /** Plays on from a time, in seconds. */
  playFrom: (time: number) => void;
  pause: () => void;
}

interface Props {
  src: string;
  ref?: Ref<AudioPlayerHandle>;
  /** Where playback starts, in seconds. */
  startAt?: number;
  /** Called with the clip that starts playing, and with null once it's no longer playing as a clip. */
  onClipChange?: (clip: Clip | null) => void;
  /** Called as playback moves on, and when the user jumps to another time. */
  onTimeChange?: (time: number, jumped: boolean) => void;
  onDelete?: () => void;
}

export function AudioPlayer({ src, ref, startAt = 0, onClipChange, onTimeChange, onDelete }: Props) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const clipTimerRef = useRef<number | undefined>(undefined);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);

  useEffect(() => {
    setIsPlaying(false);
    setCurrentTime(0);
    setDuration(0);
  }, [src]);

  useEffect(() => () => window.clearTimeout(clipTimerRef.current), [src]);

  // Otherwise onLoadedMetadata does this.
  useEffect(() => {
    const audio = audioRef.current;
    if (audio && startAt && audio.readyState >= HTMLMediaElement.HAVE_METADATA) audio.currentTime = startAt;
  }, [startAt]);

  const endClip = () => {
    window.clearTimeout(clipTimerRef.current);
    onClipChange?.(null);
  };

  // timeupdate only fires about four times a second, which would let the next
  // line's first word through. Checks again in case playback stalled.
  const pauseAt = (end: number) => {
    window.clearTimeout(clipTimerRef.current);
    const audio = audioRef.current;
    if (!audio) return;
    const remaining = end - audio.currentTime;
    if (remaining <= 0) {
      audio.pause();
      // Lines can touch, so stay just inside this one.
      audio.currentTime = end - 0.05;
    } else clipTimerRef.current = window.setTimeout(() => pauseAt(end), Math.max(remaining * 1000, 10));
  };

  useImperativeHandle(ref, () => ({
    playClip: (clip) => {
      const audio = audioRef.current;
      if (!audio) return;
      audio.currentTime = clip.start;
      onClipChange?.(clip);
      pauseAt(clip.end);
      // Rejects if the audio can't load, or if it's paused before it starts.
      audio.play().catch(() => audio.paused && endClip());
    },
    playFrom: (time) => {
      seek(time);
      // Rejects if the audio can't load, or if it's paused before it starts.
      audioRef.current?.play().catch(() => {});
    },
    pause: () => audioRef.current?.pause(),
  }));

  const togglePlay = () => {
    const audio = audioRef.current;
    if (!audio) return;
    if (audio.paused) {
      audio.play();
    } else {
      audio.pause();
    }
  };

  const seek = (target: number) => {
    const audio = audioRef.current;
    if (!audio) return;
    const time = Math.min(Math.max(target, 0), duration);
    endClip();
    audio.currentTime = time;
    setCurrentTime(time);
    onTimeChange?.(time, true);
  };

  return (
    <div className="sticky -top-6 z-10 mb-3 flex items-center gap-2 rounded-lg border bg-card p-2 shadow-sm">
      <audio
        ref={audioRef}
        src={src}
        onPlay={() => setIsPlaying(true)}
        onPause={() => {
          setIsPlaying(false);
          endClip();
        }}
        onEnded={() => setIsPlaying(false)}
        onLoadedMetadata={(e) => {
          setDuration(e.currentTarget.duration);
          if (startAt) e.currentTarget.currentTime = startAt;
        }}
        onTimeUpdate={(e) => {
          setCurrentTime(e.currentTarget.currentTime);
          onTimeChange?.(e.currentTarget.currentTime, false);
        }}
      />
      <Button
        size="icon"
        variant="ghost"
        title={`Back ${SKIP_SECONDS} seconds`}
        aria-label={`Back ${SKIP_SECONDS} seconds`}
        onClick={() => seek(currentTime - SKIP_SECONDS)}
      >
        <span className="text-xs tabular-nums">−{SKIP_SECONDS}s</span>
      </Button>
      <Button size="icon" variant="secondary" aria-label={isPlaying ? "Pause" : "Play"} onClick={togglePlay}>
        {isPlaying ? <Pause /> : <Play />}
      </Button>
      <Button
        size="icon"
        variant="ghost"
        title={`Forward ${SKIP_SECONDS} seconds`}
        aria-label={`Forward ${SKIP_SECONDS} seconds`}
        onClick={() => seek(currentTime + SKIP_SECONDS)}
      >
        <span className="text-xs tabular-nums">+{SKIP_SECONDS}s</span>
      </Button>
      <input
        type="range"
        min={0}
        max={duration || 0}
        step="any"
        aria-label="Position in recording"
        aria-valuetext={formatTime(currentTime)}
        value={currentTime}
        onChange={(e) => seek(Number(e.target.value))}
        className="h-6 min-w-0 flex-1 cursor-pointer accent-brand"
      />
      <span className="shrink-0 text-right text-xs tabular-nums text-muted-foreground">
        {formatTime(currentTime)} / {formatTime(duration)}
      </span>
      {onDelete && (
        <Button
          size="sm"
          variant="ghost"
          className="shrink-0 text-muted-foreground"
          onClick={() => {
            audioRef.current?.pause();
            onDelete();
          }}
        >
          Delete audio
        </Button>
      )}
    </div>
  );
}

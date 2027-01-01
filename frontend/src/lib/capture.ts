import { API_BASE } from "./api";

// Native, driver-free system-audio capture replacing BlackHole (ADR 0007):
// both modes call getDisplayMedia with audio.
// - Electron: electron/src/main.js answers with system audio, no picker
// - Plain browser: the user picks what to share (Chrome/Edge only - other
//   browsers return a stream with no audio track, handled as a fallback to
//   mic-only recording by the caller).
export type CaptureMode = "electron-loopback" | "browser-displaymedia" | "coreaudio-manual";

const BROWSER_SAMPLE_RATE = 48000;
// How much later the mic arrives under echoCancellation "all". Chromium holds it
// back 170 ms so the system-audio reference arrives before its echo
// (added_delay_ms in media/base/media_switches.cc); the rest is processing.
// Not exposed to the page: measured once, against an unprocessed mic, on
// Electron 39 with MacBook Pro built-in audio.
const SYSTEM_AEC_MIC_DELAY_MS = 275;
const WORKLET_URL = "/worklet-processor.js";

export type Permission = "microphone" | "systemAudio";

/** `available` is false outside the installed app, which has nothing to open. */
export interface OpenAtLogin {
  available: boolean;
  enabled: boolean;
}

declare global {
  interface Window {
    scribeNative?: {
      isElectron: boolean;
      setRecordingState: (state: {
        callPrompt: boolean;
        markShortcut: string;
        noteShortcut: string;
        recordingId: string | null;
        recordingStartedAt: number | null;
        recordingPausedAt: number | null;
      }) => void;
      recordingFailed: () => void;
      getOpenAtLogin: () => Promise<OpenAtLogin | null>;
      setOpenAtLogin: (on: boolean) => Promise<OpenAtLogin>;
      summaryReady: (id: string, name: string) => void;
      /** Shows the "Still recording?" reminder, or closes it with `null`. */
      setQuietReminder: (minutes: number | null) => void;
      /** `null` when the moment couldn't be saved. */
      momentMarked: (at: number | null) => void;
      openPrivacySettings: (permission: Permission) => void;
    };
  }
}

export function detectCaptureMode(): CaptureMode {
  if (window.scribeNative?.isElectron) return "electron-loopback";
  if (navigator.mediaDevices && "getDisplayMedia" in navigator.mediaDevices) {
    return "browser-displaymedia";
  }
  return "coreaudio-manual";
}

function stripVideoTracks(stream: MediaStream): void {
  stream.getVideoTracks().forEach((t) => {
    t.stop();
    stream.removeTrack(t);
  });
}

export async function getSystemAudioStream(): Promise<MediaStream> {
  const stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
  stripVideoTracks(stream);
  return stream;
}

// Peaks below this (about -50 dBFS) count as silence.
const SILENCE_PEAK = 0.003;
// For the "Still recording?" reminder, which one click or cough mustn't put off:
// it takes sound above about -40 dBFS in this many seconds of the last so many.
const ACTIVE_PEAK = 0.01;
const ACTIVE_SECONDS = 3;
const ACTIVE_WINDOW_SECONDS = 30;

/** How loud one track is, measured on the chunks already being sent to the
 * backend, so it costs no extra audio processing. */
export class LevelMeter {
  startedAt = Date.now();
  /** When the track last carried sound, or `null` if it never has. */
  lastSoundAt: number | null = null;
  /** When the track last carried more than a stray noise, or when it started. */
  lastActiveAt = this.startedAt;
  private loudSeconds: number[] = [];
  private peak = 0;

  push(samples: Float32Array): void {
    let peak = 0;
    for (const sample of samples) peak = Math.max(peak, Math.abs(sample));
    this.peak = Math.max(this.peak, peak);
    if (peak > SILENCE_PEAK) this.lastSoundAt = Date.now();
    if (peak > ACTIVE_PEAK) this.noteLoud(Date.now());
  }

  private noteLoud(now: number): void {
    const second = Math.floor(now / 1000);
    if (this.loudSeconds.at(-1) === second) return;
    this.loudSeconds = this.loudSeconds.filter((s) => second - s < ACTIVE_WINDOW_SECONDS);
    this.loudSeconds.push(second);
    if (this.loudSeconds.length >= ACTIVE_SECONDS) this.lastActiveAt = now;
  }

  /** Counts silence from now, so that time paused isn't reported as silence. */
  restart(): void {
    this.startedAt = Date.now();
    this.lastActiveAt = this.startedAt;
    this.loudSeconds = [];
    if (this.lastSoundAt !== null) this.lastSoundAt = this.startedAt;
  }

  /** The loudest sample (0 to 1) since the last call. */
  takePeak(): number {
    const peak = this.peak;
    this.peak = 0;
    return peak;
  }
}

/** Streams one MediaStream's audio, chunked via an AudioWorklet, to the
 * backend's /api/recordings/{id}/stream WebSocket for a single track. */
class TrackStreamer {
  readonly meter = new LevelMeter();
  private audioCtx: AudioContext | null = null;
  private ws: WebSocket | null = null;
  private mediaStream: MediaStream | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private worklet: AudioWorkletNode | null = null;
  private stopped = false;
  /** Called if the socket closes before stop(). */
  onLost: (() => void) | null = null;

  async start(recordingId: string, track: "mic" | "speaker", mediaStream: MediaStream): Promise<void> {
    this.mediaStream = mediaStream;

    const wsBase = API_BASE.replace(/^http/, "ws");
    this.ws = new WebSocket(`${wsBase}/api/recordings/${recordingId}/stream?track=${track}`);
    this.ws.binaryType = "arraybuffer";
    await new Promise<void>((resolve, reject) => {
      this.ws!.onopen = () => resolve();
      this.ws!.onerror = () => reject(new Error(`Failed to open ${track} stream socket`));
    });
    this.ws.onclose = () => {
      if (!this.stopped) this.onLost?.();
    };

    this.audioCtx = new AudioContext({ sampleRate: BROWSER_SAMPLE_RATE });
    await this.audioCtx.audioWorklet.addModule(WORKLET_URL);
    this.worklet = new AudioWorkletNode(this.audioCtx, "chunker-processor");
    this.worklet.port.onmessage = (event: MessageEvent<Float32Array>) => {
      this.meter.push(event.data);
      if (this.ws?.readyState === WebSocket.OPEN) {
        this.ws.send(event.data.buffer as ArrayBuffer);
      }
    };
    this.connectSource();
  }

  /** Swaps the input mid-recording, keeping the same socket and track file. */
  replaceStream(mediaStream: MediaStream): void {
    if (this.stopped) {
      mediaStream.getTracks().forEach((t) => t.stop());
      return;
    }
    this.mediaStream = mediaStream;
    // Before start() has built the worklet, it connects this stream itself.
    if (this.worklet) this.connectSource();
  }

  private connectSource(): void {
    this.source?.disconnect();
    this.source = this.audioCtx!.createMediaStreamSource(this.mediaStream!);
    this.source.connect(this.worklet!);
  }

  /** Stops capture and waits for the socket to close, so the backend has
   * finished writing all previously-sent chunks before the caller issues
   * the recording's HTTP stop request. */
  stop(): Promise<void> {
    this.stopped = true;
    this.mediaStream?.getTracks().forEach((t) => t.stop());
    this.audioCtx?.close();

    return new Promise((resolve) => {
      if (!this.ws || this.ws.readyState === WebSocket.CLOSED) {
        resolve();
        return;
      }
      this.ws.onclose = () => resolve();
      this.ws.close();
      setTimeout(resolve, 1000);
    });
  }
}

/** Starts mic capture with system-wide echo cancellation, so a call playing
 * through the speakers from another app (Zoom, Teams) is removed from the mic.
 * Plain `true` only cancels audio Chromium itself plays. Needs Chromium 141+
 * on macOS 14.2+; as a non-exact constraint, it is ignored elsewhere.
 *
 * Chromium ends the mic track outright, without rejecting getUserMedia, if it
 * can't read system audio (e.g. the macOS permission is missing). That would
 * silently lose the user's side of the meeting, so reopen the mic without it. */
async function startMic(recordingId: string): Promise<{ streamer: TrackStreamer; systemAec: () => boolean }> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: "all" } });
  const streamer = new TrackStreamer();
  const track = stream.getAudioTracks()[0];
  let systemAec = track.getSettings().echoCancellation === "all";

  if (systemAec) {
    track.addEventListener("ended", async () => {
      systemAec = false;
      console.warn("[capture] system-wide echo cancellation failed; continuing without it");
      try {
        streamer.replaceStream(await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true } }));
      } catch (err) {
        console.error("[capture] could not reopen the mic", err);
      }
    });
  }

  await streamer.start(recordingId, "mic", stream);
  return { streamer, systemAec: () => systemAec };
}

export interface TrackLevels {
  mic: LevelMeter;
  /** `null` when only the microphone is being recorded. */
  speaker: LevelMeter | null;
}

export interface BrowserCapture {
  hasSpeaker: boolean;
  /** How much later (ms) the speaker track's capture pipeline became ready
   * relative to the mic track's — e.g. a screen-share permission prompt can
   * delay speaker capture by seconds — plus the mic delay added by system-wide
   * echo cancellation. `0` when there's no speaker track.
   * The caller should report this to the backend (see api.setTrackStartOffset)
   * so the two tracks' timelines can be aligned before transcription. */
  speakerStartOffsetMs: number;
  levels: TrackLevels;
  stop: () => Promise<void>;
}

/** Starts mic + (best-effort) speaker capture for native capture modes and
 * streams both to the given recording's backend ingestion endpoint. Mic
 * capture is mandatory; if speaker capture fails or comes back with no
 * audio track (e.g. Safari/Firefox under browser-displaymedia), recording
 * proceeds mic-only.
 *
 * `onLost` is called if the backend goes away, after which nothing more is
 * recorded. The caller should still call `stop` to release the mic. */
export async function startBrowserCapture(recordingId: string, onLost: () => void): Promise<BrowserCapture> {
  const t0 = performance.now();

  const { streamer: micStreamer, systemAec } = await startMic(recordingId);
  micStreamer.onLost = onLost;
  const micReadyAt = performance.now() - t0;

  let speakerStreamer: TrackStreamer | null = null;
  let hasSpeaker = false;
  let speakerStartOffsetMs = 0;
  try {
    const speakerStream = await getSystemAudioStream();
    if (speakerStream.getAudioTracks().length > 0) {
      speakerStreamer = new TrackStreamer();
      await speakerStreamer.start(recordingId, "speaker", speakerStream);
      const speakerReadyAt = performance.now() - t0;
      // A delayed mic lags the speaker track, so shift the speaker track by the same amount.
      speakerStartOffsetMs = speakerReadyAt - micReadyAt + (systemAec() ? SYSTEM_AEC_MIC_DELAY_MS : 0);
      hasSpeaker = true;
    } else {
      speakerStream.getTracks().forEach((t) => t.stop());
    }
  } catch {
    hasSpeaker = false;
  }

  return {
    hasSpeaker,
    speakerStartOffsetMs,
    levels: { mic: micStreamer.meter, speaker: hasSpeaker ? speakerStreamer!.meter : null },
    stop: async () => {
      await Promise.all([micStreamer.stop(), speakerStreamer?.stop() ?? Promise.resolve()]);
    },
  };
}

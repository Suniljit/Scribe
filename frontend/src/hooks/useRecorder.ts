import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { AudioDevice, LiveTranscript, RecordingListItem, RecordingMeta } from "@/lib/api";
import { detectCaptureMode, startBrowserCapture } from "@/lib/capture";
import type { BrowserCapture, TrackLevels } from "@/lib/capture";
import type { Settings } from "@/lib/settings";

interface Options {
  settings: Settings;
  setError: (error: string | null) => void;
  assignMeeting: (meetingId: string, projectId: string) => void;
  /** Called once if there are no meetings at all when the page loads. Must not change. */
  onNoMeetings: () => void;
  /** A recording was asked for, and then one with this ID began. */
  onStarting: () => void;
  onStarted: (id: string) => void;
  onStopped: (stopped: RecordingMeta, live: LiveTranscript | null) => Promise<void>;
}

/** The list of meetings, and the recording in progress: starting, pausing, marking and stopping it. */
export function useRecorder({ settings, setError, assignMeeting, onNoMeetings, onStarting, onStarted, onStopped }: Options) {
  const [captureMode] = useState(() => detectCaptureMode());
  const [devices, setDevices] = useState<AudioDevice[]>([]);
  const [micIndex, setMicIndex] = useState<number | null>(null);
  const [speakerIndex, setSpeakerIndex] = useState<number | null>(null);
  const [speakerCaptureNote, setSpeakerCaptureNote] = useState<string | null>(null);
  const browserCaptureRef = useRef<BrowserCapture | null>(null);

  const [recordings, setRecordings] = useState<RecordingListItem[]>([]);
  const [activeRecordingId, setActiveRecordingId] = useState<string | null>(null);
  // Moved later by each pause, so the time since then is the time recorded.
  const [recordingStartedAt, setRecordingStartedAt] = useState<number | null>(null);
  const [recordingPausedAt, setRecordingPausedAt] = useState<number | null>(null);
  const [levels, setLevels] = useState<TrackLevels | null>(null);
  const stoppingRef = useRef(false);
  const startingRef = useRef(false);
  // Recordings this page can no longer send audio to. The backend finishes them.
  const lostRecordingsRef = useRef(new Set<string>());
  const [newRecordingOpen, setNewRecordingOpen] = useState(false);

  const refreshRecordings = useCallback(async () => {
    const list = await api.listRecordings();
    setRecordings(list);
    // Without a capture of its own, the page follows the backend: a recording may
    // have been running since before a reload, or have been finished without it.
    if (!browserCaptureRef.current) {
      const running = list.find((r) => r.status === "recording" && !lostRecordingsRef.current.has(r.id));
      setActiveRecordingId(running?.id ?? null);
      setRecordingStartedAt(running ? Date.parse(running.created_at) + running.paused_seconds * 1000 : null);
      setRecordingPausedAt(running?.paused_at ? Date.parse(running.paused_at) : null);
    }
    return list;
  }, []);

  const unsettled = activeRecordingId !== null || recordings.some((r) => r.status !== "stopped");
  useEffect(() => {
    if (!unsettled) return;
    const interval = setInterval(() => void refreshRecordings().catch(() => {}), 3000);
    return () => clearInterval(interval);
  }, [unsettled, refreshRecordings]);

  // Reloading would end the capture. A browser asks first; the app just doesn't reload.
  useEffect(() => {
    if (activeRecordingId === null) return;
    const onBeforeUnload = (event: BeforeUnloadEvent) => {
      if (browserCaptureRef.current) event.preventDefault();
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [activeRecordingId]);

  useEffect(() => {
    if (captureMode === "coreaudio-manual") {
      api
        .listDevices()
        .then((list) => {
          setDevices(list);
          const mic = settings.defaultMicIndex !== null ? list.find((d) => d.index === settings.defaultMicIndex) : undefined;
          const speaker =
            settings.defaultSpeakerIndex !== null ? list.find((d) => d.index === settings.defaultSpeakerIndex) : undefined;
          setMicIndex(mic ? mic.index : (list.find((d) => !d.is_likely_loopback)?.index ?? null));
          setSpeakerIndex(speaker ? speaker.index : (list.find((d) => d.is_likely_loopback)?.index ?? null));
        })
        .catch((e) => setError(String(e)));
    }
    refreshRecordings()
      .then((list) => {
        if (list.length === 0) onNoMeetings();
      })
      .catch((e) => setError(String(e)));
  }, [captureMode, refreshRecordings, onNoMeetings, setError]);

  const startNewRecording = async (projectId: string | null) => {
    setError(null);
    onStarting();
    setSpeakerCaptureNote(null);

    if (captureMode === "coreaudio-manual") {
      if (micIndex === null) return;
      try {
        const meta = await api.startRecording(micIndex, speakerIndex, settings.liveTranscription);
        if (projectId) assignMeeting(meta.id, projectId);
        setActiveRecordingId(meta.id);
        onStarted(meta.id);
        setRecordingStartedAt(Date.now());
        await refreshRecordings();
      } catch (e) {
        setError(String(e));
      }
      return;
    }

    try {
      const meta = await api.startBrowserRecording(settings.liveTranscription);
      try {
        const capture = await startBrowserCapture(meta.id, () => handleCaptureLost(meta.id));
        if (lostRecordingsRef.current.has(meta.id)) {
          await capture.stop();
          return;
        }
        browserCaptureRef.current = capture;
        setLevels(capture.levels);
        if (!capture.hasSpeaker) {
          setSpeakerCaptureNote(
            captureMode === "browser-displaymedia"
              ? "System audio capture isn't available in this browser — recording microphone only."
              : "System audio capture wasn't granted — recording microphone only.",
          );
        } else {
          api.setTrackStartOffset(meta.id, capture.speakerStartOffsetMs).catch(() => {});
        }
      } catch (captureError) {
        await api.stopRecording(meta.id).catch(() => {});
        await refreshRecordings();
        throw captureError;
      }
      if (projectId) assignMeeting(meta.id, projectId);
      setActiveRecordingId(meta.id);
      onStarted(meta.id);
      setRecordingStartedAt(Date.now());
      await refreshRecordings();
    } catch (e) {
      setError(String(e));
      window.scribeNative?.recordingFailed();
    }
  };

  // A second click, or the menu bar, can ask while the first is still starting.
  const handleStart = async (projectId: string | null = null) => {
    if (startingRef.current) return;
    startingRef.current = true;
    try {
      await startNewRecording(projectId);
    } finally {
      startingRef.current = false;
    }
  };

  // The app captures the call's audio by itself, so there is nothing to choose.
  const handleNewRecording = () => {
    if (captureMode === "electron-loopback") void handleStart();
    else setNewRecordingOpen(true);
  };

  const handleCaptureLost = (id: string) => {
    lostRecordingsRef.current.add(id);
    void browserCaptureRef.current?.stop();
    browserCaptureRef.current = null;
    setActiveRecordingId(null);
    setRecordingStartedAt(null);
    setRecordingPausedAt(null);
    setLevels(null);
    setError("Recording stopped because Scribe's background process went away. The audio so far is safe and will be restored shortly.");
    refreshRecordings().catch(() => {});
  };

  const handleStop = async () => {
    // The end of a call and the Stop button can both ask at about the same time.
    if (!activeRecordingId || stoppingRef.current) return;
    stoppingRef.current = true;
    try {
      if (browserCaptureRef.current) {
        await browserCaptureRef.current.stop();
        browserCaptureRef.current = null;
      }
      const live = await api.getLiveTranscript(activeRecordingId).catch(() => null);
      const stopped = await api.stopRecording(activeRecordingId);
      await onStopped(stopped, live);
    } catch (e) {
      setError(String(e));
    } finally {
      stoppingRef.current = false;
      setActiveRecordingId(null);
      setRecordingStartedAt(null);
      setRecordingPausedAt(null);
      setLevels(null);
      await refreshRecordings();
    }
  };

  const handleTogglePause = async () => {
    const id = activeRecordingId;
    if (!id || stoppingRef.current) return;
    const resuming = recordingPausedAt !== null;
    try {
      const meta = await (resuming ? api.resumeRecording(id) : api.pauseRecording(id));
      if (resuming) {
        levels?.mic.restart();
        levels?.speaker?.restart();
        setRecordingStartedAt((startedAt) => startedAt && startedAt + Date.now() - recordingPausedAt);
        setRecordingPausedAt(null);
      } else {
        setRecordingPausedAt(Date.now());
      }
      setRecordings((list) => list.map((r) => (r.id === id ? { ...r, ...meta } : r)));
    } catch (e) {
      setError(`Couldn't ${resuming ? "resume" : "pause"} the recording. ${e}`);
    }
  };

  const handleMark = async () => {
    const id = activeRecordingId;
    if (!id) return;
    try {
      const { at, marks } = await api.addMark(id);
      setRecordings((list) => list.map((r) => (r.id === id ? { ...r, marks } : r)));
      window.scribeNative?.momentMarked(at);
    } catch (e) {
      setError(`Couldn't mark that moment. ${e}`);
      window.scribeNative?.momentMarked(null);
    }
  };

  return {
    captureMode, devices, micIndex, setMicIndex, speakerIndex, setSpeakerIndex, speakerCaptureNote,
    recordings, refreshRecordings,
    activeRecordingId, recordingStartedAt, recordingPausedAt, levels,
    newRecordingOpen, setNewRecordingOpen,
    handleStart, handleNewRecording, handleStop, handleTogglePause, handleMark,
  };
}

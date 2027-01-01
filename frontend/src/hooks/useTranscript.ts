import { useEffect, useState, type RefObject } from "react";
import { api } from "@/lib/api";
import type { LiveTranscript, RecordingListItem, RecordingMeta, TranscriptJob, TranscriptResult, TranscriptSegment } from "@/lib/api";

interface Options {
  selectedMeetingId: string | null;
  selectedMeetingIdRef: RefObject<string | null>;
  selectedRecording: RecordingListItem | null;
  activeRecordingId: string | null;
  setError: (error: string | null) => void;
  setTab: (tab: "summary" | "transcript") => void;
  refreshTodos: () => Promise<unknown>;
}

/** The open meeting's transcript, live or finished, and the changes made to it. */
export function useTranscript({
  selectedMeetingId,
  selectedMeetingIdRef,
  selectedRecording,
  activeRecordingId,
  setError,
  setTab,
  refreshTodos,
}: Options) {
  const [job, setJob] = useState<TranscriptJob | null>(null);
  const [transcript, setTranscript] = useState<TranscriptResult | null>(null);
  const [liveTranscript, setLiveTranscript] = useState<LiveTranscript | null>(null);

  useEffect(() => {
    setJob(null);
    setTranscript(null);
    if (!selectedMeetingId) return;
    api
      .getTranscriptStatus(selectedMeetingId)
      .then(setJob)
      .catch(() => {});
    api
      .getTranscript(selectedMeetingId)
      .then(setTranscript)
      .catch(() => {});
  }, [selectedMeetingId]);

  // A restored recording may start transcribing by itself while its meeting is open.
  const wasInterrupted = selectedRecording?.interrupted ?? false;
  useEffect(() => {
    if (!selectedMeetingId || !wasInterrupted) return;
    api
      .getTranscriptStatus(selectedMeetingId)
      .then(setJob)
      .catch(() => {});
  }, [selectedMeetingId, wasInterrupted]);

  useEffect(() => {
    if (!job || (job.status !== "running" && job.status !== "queued")) return;
    const interval = setInterval(async () => {
      if (!selectedMeetingId) return;
      const status = await api.getTranscriptStatus(selectedMeetingId);
      setJob(status);
      if (status.status === "done") {
        const result = await api.getTranscript(selectedMeetingId);
        setTranscript(result);
      }
    }, 2000);
    return () => clearInterval(interval);
  }, [job, selectedMeetingId]);

  const liveRecordingId =
    selectedRecording?.live_transcription && selectedRecording.id === activeRecordingId ? activeRecordingId : null;

  useEffect(() => {
    setLiveTranscript(null);
    if (!liveRecordingId) return;
    let cancelled = false;
    const refresh = () =>
      api
        .getLiveTranscript(liveRecordingId)
        .then((live) => {
          if (!cancelled) setLiveTranscript(live);
        })
        .catch(() => {});
    refresh();
    const interval = setInterval(refresh, 1500);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [liveRecordingId]);

  const showStopped = async (stopped: RecordingMeta, live: LiveTranscript | null) => {
    if (!stopped.live_transcription) return;
    const status = await api.getTranscriptStatus(stopped.id);
    if (selectedMeetingIdRef.current !== stopped.id) return;
    // Keep the live text on screen while the backend finishes the transcript.
    if (live?.segments.length) {
      setTranscript({ recording_id: stopped.id, language: null, segments: live.segments });
    }
    setJob(status);
    setTab("transcript");
  };

  const handleTranscribe = async () => {
    if (!selectedMeetingId) return;
    try {
      const j = await api.startTranscription(selectedMeetingId);
      setJob(j);
    } catch (e) {
      setError(String(e));
    }
  };
  const handleRenameSpeaker = async (oldLabel: string, newName: string) => {
    if (!selectedMeetingId) return;
    try {
      if (selectedMeetingId === liveRecordingId) {
        setLiveTranscript(await api.renameLiveSpeaker(selectedMeetingId, oldLabel, newName));
        return;
      }
      const result = await api.renameSpeaker(selectedMeetingId, oldLabel, newName);
      setTranscript(result);
      await refreshTodos();
    } catch (e) {
      setError(String(e));
    }
  };

  const handleEditLine = async (index: number, expected: TranscriptSegment, changes: { text?: string; speaker?: string }) => {
    const meetingId = selectedMeetingId;
    if (!meetingId) return false;
    setError(null);
    try {
      const result = await api.editLine(meetingId, index, expected, changes);
      if (selectedMeetingIdRef.current === meetingId) setTranscript(result);
      void refreshTodos();
      return true;
    } catch (e) {
      setError(String(e));
      return false;
    }
  };

  const handleMoveLines = async (lines: { index: number; expected: TranscriptSegment }[], speaker: string) => {
    const meetingId = selectedMeetingId;
    if (!meetingId) return false;
    setError(null);
    try {
      const result = await api.moveLines(meetingId, lines, speaker);
      if (selectedMeetingIdRef.current === meetingId) setTranscript(result);
      void refreshTodos();
      return true;
    } catch (e) {
      setError(String(e));
      return false;
    }
  };

  /** `remember` also adds the new words to the vocabulary. */
  const handleReplaceWords = async (find: string, replace: string, remember: boolean) => {
    const meetingId = selectedMeetingId;
    if (!meetingId) return false;
    setError(null);
    try {
      const result = await api.replaceWords(meetingId, find, replace);
      if (selectedMeetingIdRef.current === meetingId) setTranscript(result);
      if (remember) {
        const { terms } = await api.getVocabulary();
        await api.saveVocabulary([...terms, replace]);
      }
      return true;
    } catch (e) {
      setError(String(e));
      return false;
    }
  };

  const handleNameSpeakers = async (names: Record<string, string>) => {
    if (!selectedMeetingId) return;
    let result: TranscriptResult | null = null;
    try {
      for (const [label, name] of Object.entries(names)) {
        result = await api.renameSpeaker(selectedMeetingId, label, name);
      }
    } finally {
      // Also after a failure, to show the names saved before it.
      if (result) {
        setTranscript(result);
        void refreshTodos();
      }
    }
  };

  return {
    job, transcript, setTranscript, liveTranscript, showStopped,
    handleTranscribe, handleRenameSpeaker, handleEditLine, handleMoveLines, handleReplaceWords, handleNameSpeakers,
  };
}

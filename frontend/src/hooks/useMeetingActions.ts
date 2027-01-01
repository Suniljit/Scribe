import { useState, type RefObject } from "react";
import { api } from "@/lib/api";
import type { RecordingListItem, Todo, TranscriptResult, TrimPlan } from "@/lib/api";
import { discardManualNote } from "@/lib/manualNotes";

interface Options {
  recordings: RecordingListItem[];
  refreshRecordings: () => Promise<unknown>;
  todos: Todo[] | null;
  refreshTodos: () => Promise<unknown>;
  startSummary: (meetingId: string, templateId: string) => Promise<unknown>;
  refreshSummaryJobs: () => Promise<unknown>;
  transcript: TranscriptResult | null;
  setTranscript: (transcript: TranscriptResult) => void;
  selectedMeetingId: string | null;
  selectedMeetingIdRef: RefObject<string | null>;
  openMeeting: (id: string) => void;
  goToList: () => void;
  setTab: (tab: "summary" | "transcript") => void;
  /** A meeting was made from a file, and will be summarized once transcribed. */
  onImported: (id: string) => void;
  setError: (error: string | null) => void;
}

/** What can be done to a meeting as a whole, including importing a new one. */
export function useMeetingActions({
  recordings,
  refreshRecordings,
  todos,
  refreshTodos,
  startSummary,
  refreshSummaryJobs,
  transcript,
  setTranscript,
  selectedMeetingId,
  selectedMeetingIdRef,
  openMeeting,
  goToList,
  setTab,
  onImported,
  setError,
}: Options) {
  const [importingName, setImportingName] = useState<string | null>(null);

  const handleImport = async (file: File) => {
    setError(null);
    setImportingName(file.name);
    try {
      const meta = await api.importFile(file);
      await refreshRecordings();
      openMeeting(meta.id);
      setTab("transcript");
      onImported(meta.id);
    } catch (e) {
      setError(`Couldn't import ${file.name}. ${e instanceof Error ? e.message : e}`);
    } finally {
      setImportingName(null);
    }
  };

  const handleDeleteMark = async (id: string, at: number) => {
    try {
      await api.deleteMark(id, at);
      await refreshRecordings();
    } catch (e) {
      setError(String(e));
    }
  };

  const handleDelete = async (id: string) => {
    const recording = recordings.find((r) => r.id === id);
    const openTodos = todos?.filter((t) => t.recording_id === id && t.status === "open").length ?? 0;
    const alsoLost = openTodos > 0 ? ` Its ${openTodos} open to-do${openTodos === 1 ? "" : "s"} will be deleted too.` : "";
    if (!window.confirm(`Delete "${recording?.name ?? id}"?${alsoLost} This cannot be undone.`)) return;
    setError(null);
    try {
      await api.deleteRecording(id);
      discardManualNote(id);
      if (id === selectedMeetingId) goToList();
      await Promise.all([refreshRecordings(), refreshTodos()]);
    } catch (e) {
      setError(String(e));
    }
  };

  const handleDeleteAudio = async (id: string) => {
    const recording = recordings.find((r) => r.id === id);
    const what = transcript
      ? "The transcript, summary and notes are kept, but you can't play or transcribe this meeting again."
      : "It hasn't been transcribed, so nothing that was said will be left.";
    if (!window.confirm(`Delete the audio of "${recording?.name ?? id}"? ${what} This cannot be undone.`)) return;
    setError(null);
    try {
      await api.deleteAudio(id);
      await refreshRecordings();
    } catch (e) {
      setError(String(e));
    }
  };

  const handleTrim = async (id: string, plan: TrimPlan) => {
    await api.trim(id, plan);
    // All loaded before the meeting is shown again, so nothing that was cut lingers.
    const [result] = await Promise.all([api.getTranscript(id), refreshSummaryJobs(), refreshTodos()]);
    if (selectedMeetingIdRef.current === id) setTranscript(result);
    await refreshRecordings();
  };

  const handleCloseFinishUp = async (id: string) => {
    try {
      await api.closeFinishUp(id);
      await refreshRecordings();
    } catch (e) {
      setError(String(e));
    }
  };

  const handleRename = async (id: string, name: string) => {
    try {
      await api.renameRecording(id, name);
      await refreshRecordings();
    } catch (e) {
      setError(String(e));
    }
  };

  const handleGenerate = async (templateId: string) => {
    if (!selectedMeetingId) return;
    setError(null);
    try {
      await startSummary(selectedMeetingId, templateId);
    } catch (e) {
      setError(String(e));
    }
  };


  return {
    importingName, handleImport, handleDelete, handleDeleteAudio, handleDeleteMark,
    handleTrim, handleCloseFinishUp, handleRename, handleGenerate,
  };
}
